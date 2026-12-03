"""Regression coverage for course-bound evidence and executable learning exercises."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.core.database import Base
from backend.app.models import Course, CourseResource, ResourceChunk
from backend.app.services.learning_service import LearningService
from backend.app.services.practice_runner import run_practice


def test_evidence_is_course_scoped_and_requires_a_relevant_passage():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for course_id in (1, 2):
            db.add(Course(id=course_id, name=f"课程 {course_id}"))
            item = CourseResource(course_id=course_id, title="Term", content="样例全文", resource_type="document")
            db.add(item)
            db.flush()
            db.add(
                ResourceChunk(
                    resource_id=item.id,
                    course_id=course_id,
                    chunk_index=1,
                    content="背景说明" * 80 + "梯度下降按负梯度方向更新参数",
                )
            )
        db.commit()
        service = LearningService()
        result = service._retrieve_tutor_evidence(db, "什么是梯度下降？", course_id=2)
        assert len(result) == 1
        assert result[0]["course_id"] == 2
        assert "梯度下降" in result[0]["snippet"]
        assert service._retrieve_tutor_evidence(db, "星期五有彩虹吗？", course_id=2) == []
    engine.dispose()


def test_tutor_matches_chinese_phrases_in_new_subjects_and_respects_selected_source():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Course(id=1, name="节奏听辨"))
        music = CourseResource(course_id=1, title="观察记录", content="钟琴示范采用三短一长的分组", resource_type="document")
        db.add(music)
        db.flush()
        db.add(ResourceChunk(course_id=1, resource_id=music.id, content=music.content, chunk_index=1))
        db.commit()
        service = LearningService()
        free = service.tutor_evidence(db, "钟琴示范采用了什么分组？", [], 1)
        assert free and free[0]["resource_id"] == music.id
        pinned = service.tutor_evidence(db, "请总结这份资料", [], 1, music.id)
        assert pinned[0]["snippet"] == music.content
        assert service.tutor_evidence(db, "请总结这份资料", [], 2, music.id) == []
        music.status = "archived"
        db.commit()
        assert service.tutor_evidence(db, "钟琴", [], 1, music.id) == []
    engine.dispose()


def test_python_practice_uses_variable_values_and_reports_rejected_statements():
    result = run_practice("python", "x = [2, 5]\nvalue = x[1] * 3\nprint(value, x[0])")
    assert result == {"success": True, "output": "15 2", "error": ""}
    for unsupported in ("while True: pass", "print(1/0)", "print(unknown)", "import math", "y = 'a' * 50000"):
        result = run_practice("python", unsupported)
        assert result["success"] is False and result["error"]
    assert not run_practice("java", "print(1)")["success"]


def test_javascript_practice_resolves_names_and_reports_unsupported_code():
    assert run_practice("javascript", "const value = [2, 5];\nconsole.log(value);")["output"] == "[2, 5]"
    assert not run_practice("javascript", "console.log(noSuchVariable);")["success"]


def test_sql_practice_supports_read_only_bounded_queries():
    assert run_practice("sql", "WITH v(n) AS (VALUES (2),(4)) SELECT avg(n) FROM v")["output"] == "3.0"
    assert not run_practice("sql", "CREATE TABLE my_table(x)")["success"]
    assert not run_practice("sql", "SELECT randomblob(100000)")["success"]
