"""Offline paths follow the selected course and only open materials within it."""

import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite://")

from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models import Course, CourseResource, KnowledgePoint, ResourceCenter, User
from backend.app.services.course_catalog import seed_bundled_courses


@pytest.fixture
def learner():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions.begin() as db:
        catalog = seed_bundled_courses(db)
        user = User(username="reader", email="reader@example.test")
        db.add(user)
        db.flush()
        headers = {"Authorization": "Bearer " + create_access_token(user)}

    def session():
        with sessions() as db:
            yield db

    with patch.dict(app.dependency_overrides, {get_db: session}), TestClient(app) as client:
        yield client, headers, sessions, catalog
    engine.dispose()


def test_reading_path_links_to_course_tasks_instead_of_similar_public_titles(learner):
    client, headers, sessions, catalog = learner
    reading = catalog["critical-reading"]["course_id"]
    other = catalog["ai-foundations"]["course_id"]
    with sessions.begin() as db:
        db.add(
            CourseResource(
                course_id=other,
                title="论证的隐含前提",
                resource_type="lecture",
                content="另一门课程资料",
                status="published",
            )
        )
        db.add(ResourceCenter(title="主张与证据", resource_type="document", status="published"))

    with patch("backend.app.api.path.get_settings") as settings:
        settings.return_value.use_ml_service = False
        result = client.post(
            "/api/ml/learning-path/generate",
            headers=headers,
            json={
                "profile": {"course": "批判性阅读", "goal": "辨认论证的隐含前提"},
            },
        )
    result.raise_for_status()
    path = result.json()
    assert path["course_id"] == reading
    assert len(path["nodes"]) == 3
    first = path["nodes"][0]
    assert "重点复习论证的隐含前提" in first["objective"]
    assert "阅览室" in first["description"]
    assert "代码" not in str(path)
    items = client.get("/path/resources", headers=headers, params={"nodeId": first["id"]}).json()["items"]
    assert {item["type"] for item in items} == {"lecture", "lab"}
    assert items[0]["title"] == first["title"]
    for item in items:
        assert item["course_id"] == reading
        assert item["url"] == f"/resources?course={reading}&open={item['id']}"
        document = client.get(item["detail_url"])
        document.raise_for_status()
        assert document.json()["course_id"] == reading


def test_failed_ml_and_unknown_courses_keep_a_usable_local_path(learner):
    client, headers, sessions, _ = learner
    with sessions.begin() as db:
        imported = Course(name="园艺")
        db.add(imported)
        db.flush()
        db.add(KnowledgePoint(course_id=imported.id, name="枝条扦插", description="选择并准备合适的插穗"))

    with (
        patch("backend.app.api.path.get_settings") as settings,
        patch("backend.app.api.path.learning_service.ml_adapter.plan_path", return_value=None) as remote,
    ):
        settings.return_value.use_ml_service = True

        def generate(course):
            result = client.post("/path/generate", headers=headers, json={"profile": {"course": course}})
            result.raise_for_status()
            return result.json()

        statistics = generate("统计学基础")
        assert "窗口" in statistics["nodes"][1]["description"]
        assert generate("园艺")["nodes"][0]["title"] == "枝条扦插"
        unknown = generate("写生")
        assert remote.call_count == 2
    assert unknown["course_id"] is None
    assert "写生应用任务" in [node["title"] for node in unknown["nodes"]]
    assert "代码" not in str(unknown)
    resources = client.get("/path/resources", headers=headers, params={"nodeId": unknown["nodes"][0]["id"]})
    assert resources.json()["items"] == []
