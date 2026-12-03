"""Regression coverage for private learner records and evidence-backed dashboards."""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite://")
os.environ.setdefault("USE_ML_SERVICE", "false")

from backend.app.api.ml import AnswerItem, _save_answers
from backend.app.core.database import Base, ensure_ml_profile_answer_columns, get_db
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models import Course, KnowledgePoint, MLProfileAnswer, Question, StudentAnswer, StudentProfile, User


class LearnerRecordsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = create_engine("sqlite:///" + (Path(self.tmp.name) / "learner.db").as_posix())
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(self.engine)

        def get_test_db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        with self.Session.begin() as db:
            learners = [User(id=i, username=f"user{i}", email=f"student{i}@example.com") for i in (1, 2)]
            db.add_all(learners)
            db.flush()
            self.owner, self.other = [{"Authorization": "Bearer " + create_access_token(user)} for user in learners]

    def test_guest_preview_and_retry_do_not_overwrite_any_account(self):
        payload = {"userId": 1, "session_id": "draft", "question_id": "goal", "answer": "guest goal"}
        self.client.post("/api/ml/profile/answer", json=payload).raise_for_status()
        preview = self.client.post("/api/ml/profile/generate", json={**payload, "answers": [payload]}).json()
        self.assertFalse(preview["saved"])
        self.assertIsNone(preview["userId"])
        self.assertIsNone(preview["dashboard"]["goal"]["progress"])
        self.assertEqual(preview["dashboard"]["knowledge"], [])
        with self.Session() as db:
            self.assertEqual(db.query(StudentProfile).count(), 0)
            self.assertEqual(db.query(MLProfileAnswer).count(), 0)
        answer = self.client.post("/api/ml/profile/answer", json=payload, headers=self.owner)
        answer.raise_for_status()
        self.client.post(
            "/api/ml/profile/answer", json={**payload, "answer": "new goal"}, headers=self.owner
        ).raise_for_status()
        result = self.client.post("/api/ml/profile/generate", json={"session_id": "draft"}, headers=self.owner)
        result.raise_for_status()
        self.assertEqual(result.json()["profile"]["goal"], "new goal")
        self.assertEqual(self.client.get("/api/ml/profile/current?userId=1", headers=self.other).status_code, 403)
        self.assertFalse(self.client.get("/api/ml/profile/current?userId=1").json()["profile"]["goal"])
        self.assertEqual(self.client.get("/profile/get?userId=1", headers=self.other).status_code, 403)
        self.assertEqual(self.client.post("/profile/update", json={"userId": 1, "profile": {}}).status_code, 401)
        with self.Session() as db:
            self.assertEqual(db.query(MLProfileAnswer).count(), 1)

    def test_concurrent_submissions_have_one_answer_per_account(self):
        def submit(i):
            with self.Session.begin() as db:
                _save_answers(db, "shared", i % 2 + 1, [AnswerItem(question_id="goal", answer=str(i))])

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(submit, range(12)))
        with self.Session() as db:
            self.assertEqual(db.query(MLProfileAnswer).count(), 2)

    def test_migration_keeps_latest_answer_for_each_account(self):
        with self.engine.begin() as connection:
            connection.execute(text("DROP INDEX uq_ml_profile_answer"))
            for owner, answer in [(1, "first"), (1, "corrected"), (2, "other")]:
                connection.execute(
                    text(
                        "INSERT INTO ml_profile_answer (user_id, session_id, question_id, answer, created_at) "
                        "VALUES (:owner, 'history', 'goal', :answer, CURRENT_TIMESTAMP)"
                    ),
                    {"owner": owner, "answer": answer},
                )
        with patch("backend.app.core.database.engine", self.engine):
            ensure_ml_profile_answer_columns()
            ensure_ml_profile_answer_columns()
        with self.Session() as db:
            self.assertEqual(
                [x.answer for x in db.query(MLProfileAnswer).order_by(MLProfileAnswer.id)], ["corrected", "other"]
            )

    def test_upgrade_preserves_every_row_with_an_incomplete_legacy_key(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE ml_profile_answer (id INTEGER PRIMARY KEY, user_id INTEGER, "
                    "session_id VARCHAR(64), question_id VARCHAR(128), answer TEXT)"
                )
            )
            for key in [
                (None, "history", "goal"),
                (1, None, "goal"),
                (1, "history", None),
                (1, None, None),
                (1, "history", "goal"),
            ]:
                for answer in ("first", "latest"):
                    conn.execute(
                        text(
                            "INSERT INTO ml_profile_answer(user_id,session_id,question_id,answer) VALUES(:u,:s,:q,:a)"
                        ),
                        dict(zip(("u", "s", "q", "a"), [*key, answer], strict=True)),
                    )
        with patch("backend.app.core.database.engine", engine):
            ensure_ml_profile_answer_columns()
            ensure_ml_profile_answer_columns()
        with engine.connect() as conn:
            self.assertEqual(
                conn.execute(text("SELECT id FROM ml_profile_answer ORDER BY id")).scalars().all(),
                [1, 2, 3, 4, 5, 6, 7, 8, 10],
            )

    def test_upgrade_adds_missing_key_columns_without_collapsing_historical_answers(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE ml_profile_answer (id INTEGER PRIMARY KEY, user_id INTEGER, answer TEXT)"))
            conn.execute(text("INSERT INTO ml_profile_answer VALUES (1, 7, 'first'), (2, 7, 'another question')"))
        with patch("backend.app.core.database.engine", engine):
            ensure_ml_profile_answer_columns()
        with engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT count(*) FROM ml_profile_answer")).scalar_one(), 2)

    def test_path_progress_and_practice_evidence_are_private(self):
        response = self.client.post(
            "/api/ml/learning-path/generate", headers=self.owner, json={"profile": {"goal": "Learn"}}
        )
        response.raise_for_status()
        path = response.json()
        path_id = path["pathId"]
        node_id = path["nodes"][0]["nodeId"]
        for url in [
            f"/path/detail?pathId={path_id}",
            f"/path/progress?pathId={path_id}",
            f"/path/resources?nodeId={node_id}",
            "/path/list?userId=1",
            "/path/recommend?userId=1",
        ]:
            self.assertEqual(self.client.get(url).status_code, 401)
            self.assertEqual(self.client.get(url, headers=self.other).status_code, 403)
        change = {"pathId": path_id, "nodeId": node_id, "completed": True}
        self.assertEqual(self.client.post("/path/progress/update", json=change, headers=self.other).status_code, 403)
        self.assertEqual(
            self.client.post("/path/feedback", json={"pathId": path_id, "rating": 5}, headers=self.other).status_code,
            403,
        )
        updated = self.client.post("/path/progress/update", json=change, headers=self.owner)
        updated.raise_for_status()
        with self.Session.begin() as db:
            db.add(Course(id=1, name="AI"))
            db.add(KnowledgePoint(id=1, course_id=1, name="CNN"))
            db.add(Question(id=1, course_id=1, knowledge_point_id=1, stem="Question"))
            db.add_all(
                StudentAnswer(user_id=user, question_id=1, correct=value)
                for user, value in [(1, True), (1, False), (2, True)]
            )
        measured = self.client.get("/api/ml/profile/current", headers=self.owner).json()["dashboard"]
        self.assertEqual(measured["knowledge"], [{"name": "CNN", "value": 50, "attempts": 2}])
        self.assertEqual(measured["goal"]["progress"], updated.json()["progress"])
        self.assertEqual(sum(day["value"] for day in measured["engagement"]), 2)
        self.assertEqual(self.client.get("/path/list", headers=self.other).json()["items"], [])
