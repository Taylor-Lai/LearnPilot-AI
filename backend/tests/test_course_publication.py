"""Exercise the public and private course lifecycles through the HTTP entry points."""

import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite://")
os.environ.setdefault("USE_ML_SERVICE", "false")
os.environ.setdefault("LEARNPILOT_LLM_MODE", "template")

from backend.app.core.database import Base, get_db
from backend.app.main import app
from backend.app.models import Course, CoursePublication, CourseResource, KnowledgePoint, Question, StudentAnswer
from backend.app.services.publication_projection import ReleaseProjection
from backend.app.services.publication_visibility import current_points, current_questions

AUTHOR = "/api/author/courses"
CATALOG = "/api/catalog/courses"


@pytest.fixture()
def api(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'courses.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, autoflush=False)

    def db_override():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = db_override
    try:
        with TestClient(app) as client:
            yield client, sessions
    finally:
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def register(client, name):
    response = client.post(
        "/api/auth/register", json={"username": name, "email": f"{name}@example.com", "password": "my-long-password"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def new_course(client, author):
    return checked(client.post(AUTHOR, headers=author, json={"title": "音乐识谱", "subject": "音乐"}), 201)


def lesson(material=None):
    return {
        "id": "intro",
        "title": "五线谱",
        "body": "高音谱号标记音符位置。",
        "points": [{"id": "treble", "name": "高音谱号", "description": "高音谱号确定基准音。"}],
        "materials": [material] if material else [],
        "questions": [
            {
                "id": "q1",
                "point_id": "treble",
                "stem": "高音谱号标记什么？",
                "options": ["音高", "歌词"],
                "answer": 0,
                "explanation": "谱号决定音高基准。",
            }
        ],
    }


def test_publish_study_edit_restore_and_download(api):
    client, sessions = api
    author = register(client, "composer")
    student = register(client, "learner")
    course = new_course(client, author)
    url = f"{AUTHOR}/{course['id']}"
    public_url = f"{CATALOG}/{course['slug']}"
    assert course["course_id"] is None
    assert course["has_unpublished_changes"]
    assert client.get(public_url).status_code == 404
    assert checked(client.get(CATALOG)) == {"items": []}
    assert checked(client.get(AUTHOR, headers=student)) == {"items": []}
    assert client.get(url, headers=student).status_code == 404
    assert client.get(url).status_code == 401
    assert client.post(url + "/publish", headers=author, json={"revision": 1}).status_code == 422
    with sessions() as db:
        assert db.query(Course).count() == 0
    raw = "小节线分隔音乐的节拍。".encode()
    material = checked(
        client.post("/api/author/materials/parse", headers=author, files={"file": ("rhythm.txt", raw, "text/plain")})
    )
    chapter = lesson(material)
    draft = {**course["draft"], "chapters": [chapter]}
    saved = checked(client.put(url, headers=author, json={"revision": 1, "draft": draft}))
    draft = saved["draft"]
    download = f"{public_url}/materials/{material['id']}/download"
    assert client.get(download).status_code == 404
    assert client.put(url, headers=student, json={"revision": saved["revision"], "draft": draft}).status_code == 404
    first = checked(client.post(url + "/publish", headers=author, json={"revision": saved["revision"]}))
    assert first["current_version"] == 1 and first["versions"][0]["restored_from"] is None
    assert not first["has_unpublished_changes"]
    assert client.post(url + "/publish", headers=author, json={"revision": saved["revision"]}).status_code == 409
    assert client.post(url + "/publish", headers=author, json={"revision": first["revision"]}).status_code == 409
    assert client.get(url + "/versions/1", headers=student).status_code == 404
    public = checked(client.get(public_url))
    course_id = public["course_id"]
    assert public["chapters"][0]["materials"][0]["download_url"] == download
    assert client.get(download).content == raw
    assert "questions" not in public["chapters"][0]
    summary = checked(client.get(CATALOG))["items"][0]
    assert summary["chapters"][0]["points"] == [{"anchor": "treble", "name": "高音谱号"}]
    assert "body" not in summary["chapters"][0]
    quiz_url = f"/api/v1/courses/{course_id}/assessment/questions"
    question = checked(client.get(quiz_url, headers=student))[0]
    assert "answer" not in question and [opt["text"] for opt in question["options"]] == ["音高", "歌词"]
    checked(
        client.post(
            "/api/v1/evaluations/submit",
            headers=student,
            json={"course_id": course_id, "answers": [{"question_id": question["id"], "answer": "A"}]},
        )
    )
    updated_draft = deepcopy(draft)
    updated_draft["title"] = "音乐进阶"
    edited = updated_draft["chapters"][0]
    edited["materials"] = []
    edited["points"][0]["description"] = "使用高音谱号练习听写。"
    edited["questions"][0].update(stem="歌词描述什么？", answer=1)
    updated = checked(client.put(url, headers=author, json={"revision": first["revision"], "draft": updated_draft}))
    assert updated["has_unpublished_changes"]
    assert checked(client.get(public_url)) == public
    second = checked(client.post(url + "/publish", headers=author, json={"revision": updated["revision"]}))
    assert second["course_id"] == course_id and second["current_version"] == 2
    assert checked(client.get(CATALOG))["items"][0]["course"]["name"] == updated_draft["title"]
    assert client.get(download).status_code == 404
    new_question = checked(client.get(quiz_url, headers=student))[0]
    assert new_question["id"] != question["id"] and new_question["stem"] == "歌词描述什么？"
    stale_submission = client.post(
        "/api/v1/evaluations/submit",
        headers=student,
        json={
            "course_id": course_id,
            "answers": [{"question_id": question["id"], "answer": "A"}],
        },
    )
    assert stale_submission.status_code == 409
    assert checked(client.get(url + "/versions/1", headers=author))["draft"] == draft
    with sessions() as db:
        assert db.get(Question, question["id"]).answer == "A"
        assert db.scalar(select(StudentAnswer).where(StudentAnswer.question_id == question["id"])).correct
        assert list(db.scalars(select(Question.id).where(current_questions()))) == [new_question["id"]]
        assert list(db.scalars(select(KnowledgePoint.id).where(current_points()))) == [
            new_question["knowledge_point_id"]
        ]
        assert db.get(CourseResource, public["chapters"][0]["materials"][0]["resource_id"]).status == "archived"
    versions = checked(
        client.post(url + "/rollback", headers=author, json={"revision": second["revision"], "version": 1})
    )
    assert versions["course_id"] == course_id and versions["draft"] == draft
    assert [v["number"] for v in versions["versions"]] == [3, 2, 1]
    assert versions["versions"][0]["restored_from"] == 1
    assert checked(client.get(public_url)) == {**public, "version": 3}
    assert checked(client.get(quiz_url, headers=student))[0]["id"] == question["id"]
    assert client.get(download).content == raw


def test_multiselect_judgment_and_reference_submission(api):
    client, _ = api
    author, student = register(client, "author"), register(client, "reader")
    course = new_course(client, author)
    url = f"{AUTHOR}/{course['id']}"
    chapter = lesson()
    chapter["questions"] = [
        {
            "id": "notes",
            "point_id": "treble",
            "kind": "multiple_choice",
            "stem": "老师给出两种材料：\nA. 听写\nB. 视唱\n从下面选项中选择音名。",
            "options": ["C", "rest", "G"],
            "correct_indices": [2, 0],
        },
        {"id": "tf", "point_id": "treble", "kind": "true_false", "stem": "G 是音名。", "answer": 0},
    ]
    reflective = {
        **lesson(),
        "id": "effect",
        "title": "音高与谱表",
        "points": [{"id": "pitch", "name": "谱表"}],
        "questions": [
            {
                "id": "review",
                "point_id": "pitch",
                "kind": "short_answer",
                "stem": "谱号有什么作用？",
                "reference": "指出音高基准",
            }
        ],
    }
    draft = {**course["draft"], "chapters": [chapter, reflective]}
    revision = checked(client.put(url, headers=author, json={"revision": course["revision"], "draft": draft}))[
        "revision"
    ]
    published = checked(client.post(url + "/publish", headers=author, json={"revision": revision}))
    public_url = f"{CATALOG}/{published['slug']}"
    public = checked(client.get(public_url))
    assert public["graded_question_count"] == 2 and public["reference_question_count"] == 1
    assert "指出音高基准" not in str(public)
    quiz_url = f"/api/v1/courses/{published['course_id']}/assessment/questions"
    graded = checked(client.get(quiz_url, headers=student))
    multiselect = next(q for q in graded if q["question_type"] == "multiple_choice")
    assert multiselect["stem"] == chapter["questions"][0]["stem"]
    assert [o["text"] for o in multiselect["options"]] == ["C", "rest", "G"]
    assert checked(client.get(quiz_url + "?chapter=effect", headers=student)) == []
    assert checked(client.get(quiz_url + "?mode=reference&chapter=intro", headers=student)) == []
    assert client.get(quiz_url + "?chapter=unknown", headers=student).status_code == 404
    ids = {q["question_type"]: q["id"] for q in graded}
    check = checked(
        client.post(
            "/api/v1/evaluations/submit",
            headers=student,
            json={
                "course_id": published["course_id"],
                "answers": [
                    {"question_id": ids["multiple_choice"], "answer": "C,A"},
                    {"question_id": ids["true_false"], "answer": "正确"},
                ],
            },
        )
    )
    assert not check["wrong_items"]
    reference = checked(client.get(quiz_url + "?mode=reference&chapter=effect", headers=student))
    assert len(reference) == 1 and reference[0]["question_type"] == "short_answer"
    result = checked(
        client.post(
            "/api/v1/evaluations/submit",
            headers=student,
            json={
                "course_id": published["course_id"],
                "answers": [{"question_id": reference[0]["id"], "answer": "决定音符的音高"}],
            },
        )
    )
    assert result["mastery_score"] is None and result["reference_items"][0]["correct_answer"] == "指出音高基准"


def test_failed_projection_and_concurrent_publication_are_atomic(api, monkeypatch):
    client, sessions = api
    user = register(client, "publisher")
    course = new_course(client, user)
    url = f"{AUTHOR}/{course['id']}"
    saved = checked(
        client.put(url, headers=user, json={"revision": 1, "draft": {**course["draft"], "chapters": [lesson()]}})
    )
    revision = {"revision": saved["revision"]}

    def fail_after_project(projector, chapters):
        real_project(projector, chapters)
        raise RuntimeError("模拟事务中途失败")

    real_project = ReleaseProjection.project
    with monkeypatch.context() as m:
        m.setattr(ReleaseProjection, "project", fail_after_project)
        with TestClient(app, raise_server_exceptions=False) as failing_client:
            assert failing_client.post(url + "/publish", headers=user, json=revision).status_code == 500
    with sessions() as db:
        for model in (Course, CoursePublication, CourseResource, KnowledgePoint, Question):
            assert db.query(model).count() == 0
    assert checked(client.get(url, headers=user))["revision"] == revision["revision"]
    with ThreadPoolExecutor(max_workers=2) as pool:

        def publish(_):
            return client.post(url + "/publish", headers=user, json=revision).status_code

        assert sorted(pool.map(publish, range(2))) == [200, 409]
    with sessions() as db:
        assert db.query(Course).count() == db.query(CoursePublication).count() == db.query(Question).count() == 1
