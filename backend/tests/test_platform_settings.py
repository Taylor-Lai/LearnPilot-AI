import os
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite://")
os.environ.setdefault("USE_ML_SERVICE", "false")

from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models import PlatformSetting, User


class PlatformSettingsTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(engine)

        def session():
            with self.Session() as db:
                yield db

        app.dependency_overrides[get_db] = session
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        with self.Session.begin() as db:
            admin = User(username="admin", is_admin=True)
            learner = User(username="learner")
            db.add_all([admin, learner])
            db.flush()
            self.admin = {"Authorization": "Bearer " + create_access_token(admin)}
            self.learner = {"Authorization": "Bearer " + create_access_token(learner)}

    def test_public_allowlist_legacy_values_validation_and_partial_updates(self):
        with self.Session.begin() as db:
            db.add(
                PlatformSetting(
                    id=1,
                    settings_json={
                        "siteName": "既有品牌",
                        "notice": "旧公告",
                        "systemPrompt": "private",
                        "llmProvider": "outdated",
                        "allowRegister": "bad value",
                    },
                )
            )
        public = self.client.get("/api/platform/settings").json()
        self.assertTrue(public["allowRegister"])
        self.assertEqual(public["siteName"], "既有品牌")
        self.assertNotIn("systemPrompt", public)
        self.assertNotIn("llmProvider", public)
        self.assertNotIn("deployment", public)
        self.assertEqual(
            self.client.put("/admin/settings", headers=self.learner, json={"notice": "change"}).status_code, 403
        )
        for payload in ({"siteName": " "}, {"aiTutorEnabled": "false"}, {"llmProvider": "other"}):
            self.assertEqual(self.client.put("/admin/settings", headers=self.admin, json=payload).status_code, 422)
        self.client.put("/admin/settings", headers=self.admin, json={"notice": "新公告"}).raise_for_status()
        self.client.put("/admin/settings", headers=self.admin, json={"aiTutorEnabled": False}).raise_for_status()
        current = self.client.get("/api/platform/settings").json()
        self.assertEqual(current["notice"], "新公告")
        self.assertEqual(current["siteName"], "既有品牌")
        self.assertFalse(current["aiTutorEnabled"])
        self.assertIn("deployment", self.client.get("/admin/settings", headers=self.admin).json())

    def test_toggles_gate_actions_and_keep_existing_records_readable(self):
        self.client.put(
            "/admin/settings",
            headers=self.admin,
            json={
                "allowRegister": False,
                "profileBuilderEnabled": False,
                "learningPathEnabled": False,
                "aiTutorEnabled": False,
                "multiAgentEnabled": False,
                "resourceRecommendEnabled": False,
            },
        ).raise_for_status()
        requests = [
            (
                "post",
                "/api/auth/register",
                {"username": "blocked", "password": "secretpassword", "email": "blocked@example.com"},
            ),
            ("post", "/api/v1/auth/register", {"username": "blocked", "password": "secretpassword"}),
            ("post", "/api/ml/profile/generate", {"answers": [{"question_id": "goal", "answer": "goal"}]}),
            ("post", "/profile-builder/start", {}),
            ("post", "/api/ml/learning-path/generate", {"profile": {"goal": "learn"}}),
            ("post", "/api/v1/tutor/ask", {"question": "hello"}),
            ("post", "/producer/task", {"topic": "test"}),
            ("post", "/producer/task/old/retry", {}),
            ("get", "/path/resources?nodeId=1", None),
            ("post", "/api/v1/learning/start", {"requirement": "please help me learn"}),
        ]
        for method, url, payload in requests:
            with self.subTest(url=url):
                response = self.client.request(method, url, json=payload, headers=self.learner)
                self.assertEqual(response.status_code, 403, response.text)
                self.assertIn("暂停", response.json()["detail"])
        for url in ("/api/ml/profile/current", "/path/list", "/producer/tasks"):
            self.client.get(url, headers=self.learner).raise_for_status()
        self.client.put("/admin/settings", headers=self.admin, json={"allowRegister": True}).raise_for_status()
        self.client.post("/api/auth/register", json=requests[0][2]).raise_for_status()
