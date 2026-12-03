from __future__ import annotations

import os
import unittest
from collections import Counter
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite://")

from backend.app.core.database import Base
from backend.app.models import Course, CourseResource, KnowledgePoint, Question, ResourceCenter, StudentAnswer, User
from backend.app.services.assessment import split_question_options
from backend.app.services.course_catalog import (
    ai_prerequisites,
    bundled_catalogs,
    load_ai_course_catalog,
    seed_ai_course,
    seed_bundled_courses,
    seed_course,
)


class ArtificialIntelligenceCourseCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_catalog_has_complete_course_structure(self) -> None:
        catalog = load_ai_course_catalog()
        points = [point for chapter in catalog["chapters"] for point in chapter["knowledge_points"]]
        questions = [item for chapter in catalog["chapters"] for item in chapter["questions"]]

        self.assertEqual(len(catalog["chapters"]), 8)
        self.assertEqual(len(points), 32)
        objective_coverage = Counter(
            item["knowledge_point"] for item in questions if item["type"] == "single_choice"
        )
        for point in points:
            self.assertGreaterEqual(objective_coverage[point["name"]], 2, point["name"])
        self.assertEqual(catalog["course"]["total_hours"], 64)
        self.assertEqual(catalog["content_provenance"]["license"], "MIT")
        self.assertGreaterEqual(len(catalog["content_provenance"]["references"]), 3)
        self.assertIn("反向传播", ai_prerequisites()["CNN"])
        self.assertIn("Transformer", ai_prerequisites()["大模型与RAG"])

    def test_seed_is_idempotent_and_writes_learning_materials(self) -> None:
        expected_questions = sum(len(chapter["questions"]) for chapter in load_ai_course_catalog()["chapters"])
        with self.Session() as session:
            first = seed_ai_course(session)
            session.commit()
            second = seed_ai_course(session)
            session.commit()

            course = session.query(Course).filter(Course.name == "人工智能").one()
            self.assertEqual(first["knowledge_points"], 32)
            self.assertEqual(second["resources_written"], 0)
            self.assertEqual(
                session.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).count(),
                32,
            )
            self.assertEqual(
                session.query(CourseResource).filter(CourseResource.course_id == course.id).count(),
                16,
            )
            self.assertEqual(first["questions_created"], expected_questions)
            self.assertEqual(second["questions_created"], 0)
            self.assertEqual(session.query(Question).filter(Question.course_id == course.id).count(), expected_questions)
            choice = session.query(Question).filter_by(course_id=course.id, question_type="single_choice").first()
            _, options = split_question_options(choice.stem)
            self.assertEqual(len(options), 4)
            self.assertIn(choice.answer, [option["value"] for option in options])
            self.assertEqual(session.query(ResourceCenter).count(), 8)
            lecture = session.query(CourseResource).filter(CourseResource.resource_type == "lecture").first()
            self.assertEqual(lecture.resource_metadata["content_author"], "LearnPilot AI 课程组")
            self.assertEqual(lecture.resource_metadata["content_license"], "MIT")

    def test_seed_reuses_pending_course_in_existing_transaction(self) -> None:
        with self.Session() as session:
            session.add(Course(id=1, name="人工智能", description="旧演示课程"))
            result = seed_ai_course(session)
            session.commit()

            self.assertEqual(result["course_id"], 1)
            self.assertEqual(session.query(Course).filter(Course.name == "人工智能").count(), 1)
            self.assertEqual(
                session.query(KnowledgePoint).filter(KnowledgePoint.course_id == 1).count(),
                32,
            )

    def test_upgrade_keeps_previous_question_ids_and_recorded_answers(self) -> None:
        old_catalog = load_ai_course_catalog()
        new_count = sum(len(chapter["questions"]) for chapter in old_catalog["chapters"])
        for chapter in old_catalog["chapters"]:
            chapter["questions"] = [item for item in chapter["questions"] if item["type"] != "single_choice"]
        with self.Session() as session:
            with patch("backend.app.services.course_catalog.load_ai_course_catalog", return_value=old_catalog):
                self.assertEqual(seed_ai_course(session)["questions_created"], 16)
            earlier = {item.stem: item.id for item in session.query(Question)}
            question_id = next(iter(earlier.values()))
            user = User(username="learner", email="upgrade@example.test", password_hash="test")
            session.add(user)
            session.flush()
            session.add(StudentAnswer(user_id=user.id, question_id=question_id, answer="历史作答", correct=True))
            session.commit()

            self.assertEqual(seed_ai_course(session)["questions_created"], new_count - len(earlier))
            session.commit()
            self.assertEqual(
                {item.stem: item.id for item in session.query(Question).filter(Question.id.in_(earlier.values()))},
                earlier,
            )
            saved = session.query(StudentAnswer).one()
            self.assertEqual((saved.question_id, saved.answer, saved.correct), (question_id, "历史作答", True))

    def test_bundled_courses_have_scoped_materials_and_retry_questions(self) -> None:
        with self.Session() as db:
            runs = seed_bundled_courses(db)
            db.commit()
            self.assertTrue({"ai-foundations", "statistics-foundations", "critical-reading"}.issubset(runs))
            for catalog in bundled_catalogs():
                course_id = runs[catalog["slug"]]["course_id"]
                points = db.query(KnowledgePoint).filter_by(course_id=course_id).all()
                objective = db.query(Question).filter_by(course_id=course_id, question_type="single_choice").all()
                counts = Counter(q.knowledge_point_id for q in objective)
                self.assertTrue(all(counts[point.id] >= 2 for point in points), catalog["slug"])
                for resource in db.query(CourseResource).filter_by(course_id=course_id):
                    self.assertEqual(resource.resource_metadata["catalog_slug"], catalog["slug"])

            # Course owners can use the same chapter title without moving another course's materials.
            extra = next(item for item in bundled_catalogs() if item["slug"] == "critical-reading")
            old_id = runs[extra["slug"]]["course_id"]
            original = {r.id for r in db.query(CourseResource).filter_by(course_id=old_id)}
            extra["slug"] = "reading-seminar"
            extra["course"]["name"] = "阅读讨论课"
            new_id = seed_course(db, extra)["course_id"]
            db.commit()
            self.assertEqual({r.id for r in db.query(CourseResource).filter_by(course_id=old_id)}, original)
            self.assertEqual(db.query(CourseResource).filter_by(course_id=new_id).count(), len(original))


if __name__ == "__main__":
    unittest.main()
