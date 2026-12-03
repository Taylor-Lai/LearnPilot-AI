from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite://")
os.environ.setdefault("USE_ML_SERVICE", "false")
os.environ.setdefault("LEARNPILOT_LLM_MODE", "template")
os.environ["PRODUCER_ASYNC_ENABLED"] = "false"

from backend.app.api.producer import _execute_producer_task
from backend.app.core.database import Base, get_db
from backend.app.core.security import hash_password
from backend.app.main import app
from backend.app.models import Course, KnowledgePoint, LearningPath, Question, User
from backend.app.services.video_renderer import RenderedVideo


class ProductionApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine)

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)
        with self.Session() as db:
            db.add(Course(id=1, name="人工智能", description="AI"))
            db.add(KnowledgePoint(id=1, course_id=1, name="CNN", description="Conv", difficulty="hard"))
            db.add(
                Question(
                    id=1,
                    course_id=1,
                    knowledge_point_id=1,
                    question_type="single_choice",
                    stem="卷积核的主要作用是什么？\nA. 提取局部特征\nB. 存储标签",
                    answer="A",
                    explanation="卷积核通过局部感受野提取空间特征。",
                    difficulty=0.4,
                    source="test",
                )
            )
            db.add(
                User(
                    username="teacher1",
                    email="teacher1@example.com",
                    password_hash=hash_password("secret123"),
                    role="teacher",
                    is_admin=False,
                    status="active",
                )
            )
            db.commit()

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()

    def test_auth_import_and_question_flow(self) -> None:
        teacher = self.client.post("/api/v1/auth/login", json={"username": "teacher1", "password": "secret123"})
        self.assertEqual(teacher.status_code, 200)
        token = teacher.json()["access_token"]
        self.assertEqual(teacher.headers["x-content-type-options"], "nosniff")
        self.assertEqual(teacher.headers["x-frame-options"], "DENY")
        self.assertIn("x-request-id", teacher.headers)

        imported = self.client.post(
            "/api/v1/courses/1/resources/import",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "filename": "cnn.md",
                "source_type": "markdown",
                "content": "# CNN 入门\nCNN 包含卷积、池化和特征图。",
            },
        )
        self.assertEqual(imported.status_code, 200)
        self.assertEqual(imported.json()["status"], "completed")

        resources = self.client.get("/api/v1/courses/1/resources")
        self.assertEqual(resources.status_code, 200)
        self.assertEqual(resources.json()[0]["title"], "CNN 入门")

        questions = self.client.post(
            "/api/v1/courses/1/resources/import",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "filename": "questions.json",
                "source_type": "question_json",
                "content": '{"questions":[{"stem":"CNN 中池化有什么作用？","answer":"降采样","difficulty":0.4}]}',
            },
        )
        self.assertEqual(questions.status_code, 200)
        listed = self.client.get("/api/v1/courses/1/questions", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(listed.status_code, 200)
        self.assertIn("CNN 中池化有什么作用？", [item["stem"] for item in listed.json()])

    def test_student_cannot_import_resources(self) -> None:
        student = self.client.post(
            "/api/v1/auth/register",
            json={"username": "student1", "password": "secret123", "role": "student"},
        )
        token = student.json()["access_token"]
        response = self.client.post(
            "/api/v1/courses/1/resources/import",
            headers={"Authorization": f"Bearer {token}"},
            json={"filename": "x.md", "source_type": "markdown", "content": "# x"},
        )
        self.assertEqual(response.status_code, 403)

    def test_public_registration_cannot_self_assign_privileged_roles(self) -> None:
        compat = self.client.post(
            "/api/auth/register",
            json={"username": "admin", "email": "not-admin@example.com", "password": "secret123"},
        )
        self.assertEqual(compat.status_code, 200)
        self.assertFalse(compat.json()["user"]["is_admin"])
        self.assertEqual(compat.json()["user"]["role"], "USER")

        versioned = self.client.post(
            "/api/v1/auth/register",
            json={"username": "attacker", "password": "secret123", "role": "admin"},
        )
        self.assertEqual(versioned.status_code, 200)
        self.assertEqual(versioned.json()["user"]["role"], "student")

    def test_frontend_producer_flow_and_task_authorization(self) -> None:
        owner = self.client.post(
            "/api/auth/register",
            json={"username": "owner", "email": "owner@example.com", "password": "secret123"},
        ).json()
        owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}

        with patch("backend.app.api.producer._enqueue_producer_task", return_value=False):
            created = self.client.post(
                "/producer/task",
                headers=owner_headers,
                json={"topic": "卷积神经网络", "requirement": "面向初学者", "types": ["lecture", "exercise", "video"]},
            )
        self.assertEqual(created.status_code, 200)
        task_id = created.json()["task_id"]

        listed = self.client.get("/producer/tasks", headers=owner_headers)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["items"][0]["task_id"], task_id)

        result = self.client.get(f"/producer/result/{task_id}", headers=owner_headers)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["status"], "completed")
        self.assertIn("lecture", result.json()["result"])
        self.assertTrue(result.json()["result"]["generation_fallback"])
        animation = result.json()["result"]["videos"][0]
        self.assertTrue(animation["generated"])
        self.assertEqual(animation["media_status"], "preview")
        self.assertFalse(animation["mp4_available"])
        self.assertIn("卷积神经网络", animation["animation_html"])
        self.assertIn("<style>", animation["animation_html"])
        self.assertNotIn("<script", animation["animation_html"])

        tutor = self.client.post(
            "/api/v1/tutor/ask",
            headers=owner_headers,
            json={"question": "卷积神经网络为什么能提取局部特征？", "course_id": 1},
        )
        self.assertEqual(tutor.status_code, 200)
        self.assertTrue(tutor.json()["grounded"])
        self.assertTrue(tutor.json()["evidence"])
        self.assertEqual(len(tutor.json()["visual_aid"]["nodes"]), 4)

        for file_format, signature, content_type in (
            ("docx", b"PK", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            ("pptx", b"PK", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
            ("pdf", b"%PDF", "application/pdf"),
        ):
            exported = self.client.get(
                f"/producer/export/{task_id}?format={file_format}",
                headers=owner_headers,
            )
            self.assertEqual(exported.status_code, 200)
            self.assertEqual(exported.headers["content-type"], content_type)
            self.assertTrue(exported.content.startswith(signature))
            self.assertIn("attachment", exported.headers["content-disposition"])

        stranger = self.client.post(
            "/api/auth/register",
            json={"username": "stranger", "email": "stranger@example.com", "password": "secret123"},
        ).json()
        stranger_headers = {"Authorization": f"Bearer {stranger['access_token']}"}
        self.assertEqual(self.client.get(f"/producer/result/{task_id}").status_code, 401)
        self.assertEqual(self.client.get(f"/producer/result/{task_id}", headers=stranger_headers).status_code, 403)
        self.assertEqual(
            self.client.get(f"/producer/export/{task_id}?format=docx", headers=stranger_headers).status_code,
            403,
        )

    def test_producer_renders_and_streams_authenticated_mp4(self) -> None:
        owner = self.client.post(
            "/api/auth/register",
            json={"username": "video-owner", "email": "video@example.com", "password": "secret123"},
        ).json()
        headers = {"Authorization": f"Bearer {owner['access_token']}"}
        with tempfile.TemporaryDirectory() as temporary:
            output_dir = Path(temporary)
            video_path = output_dir / "placeholder.mp4"
            video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42test-video")
            settings = SimpleNamespace(video_render_enabled=True, video_output_path=output_dir)
            rendered = RenderedVideo(video_path, 42.0, "iFlytek online TTS", "x4_xiaoyan")
            with (
                patch("backend.app.api.producer._enqueue_producer_task", return_value=False),
                patch("backend.app.api.producer.get_settings", return_value=settings),
                patch("backend.app.api.producer.video_render_service.render", return_value=rendered),
            ):
                created = self.client.post(
                    "/producer/task",
                    headers=headers,
                    json={"topic": "卷积神经网络", "requirement": "生成配音视频", "types": ["video"]},
                )
                self.assertEqual(created.status_code, 200)
                task_id = created.json()["task_id"]
                (output_dir / f"{task_id}.mp4").write_bytes(video_path.read_bytes())
                result = self.client.get(f"/producer/result/{task_id}", headers=headers).json()["result"]
                self.assertTrue(result["videos"][0]["mp4_available"])
                self.assertEqual(result["videos"][0]["media_status"], "ready")

                streamed = self.client.get(f"/producer/video/{task_id}", headers=headers)
                self.assertEqual(streamed.status_code, 200)
                self.assertEqual(streamed.headers["content-type"], "video/mp4")
                self.assertIn(b"ftypmp42", streamed.content)

    def test_producer_queues_when_worker_backend_is_available(self) -> None:
        from backend.app.api.producer import _producer_job_id

        self.assertEqual(_producer_job_id("abc123"), "producer-abc123")
        self.assertNotIn(":", _producer_job_id("abc123"))

        account = self.client.post(
            "/api/auth/register",
            json={"username": "queued", "email": "queued@example.com", "password": "secret123"},
        ).json()
        headers = {"Authorization": f"Bearer {account['access_token']}"}
        with patch("backend.app.api.producer._enqueue_producer_task", return_value=True):
            created = self.client.post(
                "/producer/task",
                headers=headers,
                json={"topic": "Transformer", "types": ["lecture", "exercise"]},
            )
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["execution_mode"], "async")
        self.assertEqual(created.json()["status"], "pending")
        task_id = created.json()["task_id"]

        stranger = self.client.post(
            "/api/auth/register",
            json={"username": "queue_stranger", "email": "queue-stranger@example.com", "password": "secret123"},
        ).json()
        stranger_headers = {"Authorization": f"Bearer {stranger['access_token']}"}
        self.assertEqual(
            self.client.post(f"/producer/task/{task_id}/cancel", headers=stranger_headers).status_code,
            403,
        )

        with patch("backend.app.api.producer._cancel_queued_job"):
            cancelled = self.client.post(f"/producer/task/{task_id}/cancel", headers=headers)
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], "cancelled")
        self.assertEqual(cancelled.json()["progress"], 0)

        with patch("backend.app.api.producer._enqueue_producer_task", return_value=True):
            retried = self.client.post(f"/producer/task/{task_id}/retry", headers=headers)
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(retried.json()["status"], "pending")
        self.assertEqual(retried.json()["execution_mode"], "async")

        with self.Session() as db:
            _execute_producer_task(db, task_id)

        completed = self.client.get(f"/producer/task/{task_id}", headers=headers)
        self.assertEqual(completed.json()["status"], "completed")
        self.assertEqual(completed.json()["progress"], 100)
        output = self.client.get(f"/producer/result/{task_id}", headers=headers).json()["result"]
        self.assertEqual(output["requested_types"], ["lecture", "exercise"])
        self.assertEqual([row["type"] for row in output["delivery_checks"] if row["passed"]], ["lecture", "exercise"])
        self.assertTrue(output["lecture"]["content"])
        self.assertTrue(output["exercises"])
        for omitted in ("videos", "mind_map", "reading", "datasets", "roadmap", "code_examples"):
            self.assertNotIn(omitted, output)

        from io import BytesIO

        from docx import Document
        from pptx import Presentation

        document = self.client.get(f"/producer/export/{task_id}?format=docx", headers=headers)
        document_text = [p.text for p in Document(BytesIO(document.content)).paragraphs]
        slides = self.client.get(f"/producer/export/{task_id}?format=pptx", headers=headers)
        slide_titles = [s.shapes.title.text for s in Presentation(BytesIO(slides.content)).slides]
        for headings in (document_text, slide_titles):
            self.assertIn("课程讲义", headings)
            self.assertIn("练习与答案", headings)
            for omitted in ("知识结构", "代码练习", "视频与分镜", "数据集", "拓展阅读", "学习路线"):
                self.assertNotIn(omitted, headings)
        self.assertEqual(self.client.post(f"/producer/task/{task_id}/cancel", headers=headers).status_code, 409)
        self.assertEqual(self.client.post(f"/producer/task/{task_id}/retry", headers=headers).status_code, 409)

    def test_admin_task_console_is_protected(self) -> None:
        with self.Session() as db:
            admin = User(
                username="system_admin",
                email="system-admin@example.com",
                password_hash=hash_password("secret123"),
                role="admin",
                is_admin=True,
                status="active",
            )
            db.add(admin)
            db.commit()

        student = self.client.post(
            "/api/auth/register",
            json={"username": "student2", "email": "student2@example.com", "password": "secret123"},
        ).json()
        admin = self.client.post(
            "/api/auth/login", json={"email": "system-admin@example.com", "password": "secret123"}
        ).json()

        self.assertEqual(
            self.client.get(
                "/admin/producer/tasks", headers={"Authorization": f"Bearer {student['access_token']}"}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/admin/users/page").status_code, 401)
        self.assertEqual(
            self.client.get(
                "/admin/statistics", headers={"Authorization": f"Bearer {student['access_token']}"}
            ).status_code,
            403,
        )
        response = self.client.get(
            "/admin/producer/tasks", headers={"Authorization": f"Bearer {admin['access_token']}"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("items", response.json())

        statistics = self.client.get("/admin/statistics", headers={"Authorization": f"Bearer {admin['access_token']}"})
        self.assertEqual(statistics.status_code, 200)
        payload = statistics.json()
        self.assertIn("overview", payload)
        self.assertIn("trends", payload)
        self.assertIn("distributions", payload)
        self.assertGreaterEqual(payload["overview"]["userCount"], 2)
        self.assertEqual(len(payload["trends"]["dates"]), 7)

    def test_assessment_is_graded_by_backend_and_history_is_private(self) -> None:
        account = self.client.post(
            "/api/auth/register",
            json={"username": "learner", "email": "learner@example.com", "password": "secret123"},
        ).json()
        headers = {"Authorization": f"Bearer {account['access_token']}"}

        questions = self.client.get("/api/v1/courses/1/assessment/questions", headers=headers)
        self.assertEqual(questions.status_code, 200)
        self.assertNotIn("answer", questions.json()[0])

        submitted = self.client.post(
            "/api/v1/evaluations/submit",
            headers=headers,
            json={
                "course_id": 1,
                "answers": [{"question_id": 1, "answer": "A", "elapsed_seconds": 12}],
                "study_minutes": 5,
            },
        )
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(submitted.json()["correct_count"], 1)
        self.assertEqual(submitted.json()["score"], 100.0)
        self.assertEqual(submitted.json()["adaptation"]["strategy"], "advancement")
        self.assertEqual(submitted.json()["adaptation"]["trigger"], "evaluation_submitted")
        self.assertIn("CNN", submitted.json()["adaptation"]["after_mastery"])
        self.assertEqual(submitted.json()["adaptation"]["before_mastery"]["CNN"], 0.5)
        self.assertGreater(submitted.json()["adaptation"]["mastery_delta"]["CNN"], 0)
        evaluation_id = submitted.json()["evaluation_id"]

        history = self.client.get("/api/v1/evaluations/history", headers=headers)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["items"][0]["evaluation_id"], evaluation_id)
        self.assertEqual(
            self.client.get(f"/api/v1/evaluations/{evaluation_id}", headers=headers).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/v1/evaluations/history").status_code, 401)

    def test_studio_course_scope_survives_retry_and_filters_sources(self) -> None:
        from backend.app.models import CourseResource

        account = self.client.post(
            "/api/auth/register",
            json={
                "username": "scopedstudio",
                "email": "scopedstudio@example.com",
                "password": "secret123",
            },
        ).json()
        headers = {"Authorization": "Bearer " + account["access_token"]}
        with self.Session() as db:
            db.add(Course(id=2, name="逻辑学"))
            db.add_all(
                [
                    CourseResource(
                        id=10,
                        course_id=2,
                        title="论证工作页",
                        content="从前提推出结论。",
                        resource_type="document",
                        status="published",
                        resource_metadata={"knowledge_points": ["演绎推理"]},
                    ),
                    CourseResource(
                        id=11,
                        course_id=1,
                        title="演绎推理",
                        content="其他课程的材料",
                        resource_type="document",
                        status="published",
                    ),
                    CourseResource(
                        id=12,
                        course_id=2,
                        title="演绎推理",
                        content="未发布的材料",
                        resource_type="document",
                        status="draft",
                    ),
                ]
            )
            db.commit()

        request = {"course_id": 2, "topic": "演绎推理", "types": ["lecture", "reading", "dataset", "video"]}
        with patch("backend.app.api.producer._enqueue_producer_task", return_value=True):
            created = self.client.post("/producer/task", headers=headers, json=request)
        self.assertEqual(created.status_code, 200, created.text)
        task = created.json()["task_id"]
        with patch("backend.app.api.producer._cancel_queued_job"):
            self.assertEqual(self.client.post(f"/producer/task/{task}/cancel", headers=headers).status_code, 200)
        with (
            patch("backend.app.api.producer._matching_resources", side_effect=AssertionError("public read")),
            patch("backend.app.api.producer._enqueue_producer_task", return_value=False),
            patch("backend.app.api.producer.MLServiceClient.generate", return_value={}) as generate,
        ):
            self.assertEqual(self.client.post(f"/producer/task/{task}/retry", headers=headers).status_code, 200)
            sent = generate.call_args.args[0]
            self.assertEqual(sent["course_context"]["course_id"], 2)
            self.assertEqual(sent["course_context"]["course_name"], "逻辑学")
            self.assertEqual([row["resource_id"] for row in sent["resources"]], ["course_resource:10"])
            result = self.client.get(f"/producer/result/{task}", headers=headers).json()["result"]
            self.assertEqual((result["course_id"], result["course_name"]), (2, "逻辑学"))
            self.assertEqual([row["id"] for row in result["reused_resources"]], [10])
            self.assertEqual(result["reused_resources"][0]["reader_url"], "/resources?course=2&open=10")
            self.assertIn("从前提推出结论", result["lecture"]["content"])
            self.assertEqual(result["datasets"], [])
            self.assertTrue(all(item["generated"] for item in result["videos"]))
            self.assertEqual(self.client.get("/producer/tasks", headers=headers).json()["items"][0]["course_id"], 2)
            self.assertEqual(self.client.get(f"/producer/task/{task}", headers=headers).json()["course_id"], 2)
            unmatched = self.client.post("/producer/task", headers=headers, json={**request, "topic": "潮汐锁定"})
            self.assertEqual(unmatched.status_code, 200)
            self.assertEqual(generate.call_args.args[0]["resources"], [])
            self.assertEqual(
                self.client.post("/producer/task", headers=headers, json={**request, "course_id": 99999}).status_code,
                404,
            )

    def test_open_responses_are_private_reference_practice_and_never_infer_mastery(self) -> None:
        from backend.app.models import EvaluationResult, FeedbackEvent, StudentAnswer, StudentProfile

        def register(name):
            auth = self.client.post(
                "/api/auth/register", json={"username": name, "email": name + "@example.com", "password": "secret123"}
            ).json()
            return {"Authorization": "Bearer " + auth["access_token"]}, auth["user"]["id"]

        headers, owner_id = register("peastraining")
        other, _ = register("otherlearner")
        with self.Session() as db:
            db.add(
                Question(
                    id=4,
                    course_id=1,
                    knowledge_point_id=1,
                    question_type="short_answer",
                    stem="用 PEAS 描述校园配送机器人。",
                    answer="应分别说明绩效指标、环境、执行器和传感器。",
                    explanation="举例说明这四个要素。",
                )
            )
            db.commit()
        url = "/api/v1/courses/1/assessment/questions"
        self.assertEqual([q["id"] for q in self.client.get(url, headers=headers).json()], [1])
        references = self.client.get(url + "?mode=reference", headers=headers).json()
        self.assertEqual([q["id"] for q in references], [4])
        self.assertNotIn("answer", references[0])
        for text in ["绩效指标", "准时率和安全性、校园路网与行人、驱动轮与货箱、摄像头和距离传感器"]:
            response = self.client.post(
                "/api/v1/evaluations/submit",
                headers=headers,
                json={"course_id": 1, "answers": [{"question_id": 4, "answer": text}]},
            )
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertIsNone(result["evaluation_id"])
            self.assertIsNone(result["score"])
            self.assertIsNone(result["mastery_score"])
            self.assertIsNone(result["adaptation"])
            self.assertEqual(result["wrong_items"], [])
            self.assertEqual(result["reference_items"][0]["user_answer"], text)
        with self.Session() as db:
            self.assertEqual(db.query(StudentAnswer).filter_by(user_id=owner_id, correct=None, score=None).count(), 2)
            for model in [StudentProfile, FeedbackEvent, EvaluationResult]:
                self.assertEqual(db.query(model).filter_by(user_id=owner_id).count(), 0)
        claimed = self.client.post(
            "/api/v1/evaluations/submit", headers=headers, json={"course_id": 1, "correct_count": 10, "total_count": 10}
        )
        self.assertEqual(claimed.status_code, 422)
        history_url = "/api/v1/evaluations/history"
        self.assertEqual(len(self.client.get(history_url, headers=headers).json()["reference_items"]), 2)
        self.assertEqual(self.client.get(history_url, headers=other).json()["reference_items"], [])
        result = self.client.post(
            "/api/v1/evaluations/submit",
            headers=headers,
            json={
                "course_id": 1,
                "answers": [{"question_id": 4, "answer": "绩效指标"}, {"question_id": 1, "answer": "A"}],
            },
        ).json()
        self.assertEqual((result["total_count"], result["correct_count"], result["score"]), (1, 1, 100))
        self.assertEqual(result["wrong_items"], [])
        detail = self.client.get(f"/api/v1/evaluations/{result['evaluation_id']}", headers=headers).json()
        self.assertEqual(detail["reference_items"], result["reference_items"])
        self.assertEqual(self.client.get(url + "?retry_question_id=4", headers=headers).status_code, 404)

    def test_failed_assessment_reduces_neutral_mastery(self) -> None:
        account = self.client.post(
            "/api/auth/register",
            json={"username": "remedial_learner", "email": "remedial@example.com", "password": "secret123"},
        ).json()
        headers = {"Authorization": f"Bearer {account['access_token']}"}

        submitted = self.client.post(
            "/api/v1/evaluations/submit",
            headers=headers,
            json={
                "course_id": 1,
                "answers": [{"question_id": 1, "answer": "unrelated answer", "elapsed_seconds": 8}],
                "study_minutes": 3,
            },
        )

        self.assertEqual(submitted.status_code, 200)
        adaptation = submitted.json()["adaptation"]
        self.assertEqual(adaptation["strategy"], "remediation")
        self.assertEqual(adaptation["before_mastery"]["CNN"], 0.5)
        self.assertLess(adaptation["after_mastery"]["CNN"], 0.5)
        self.assertLess(adaptation["mastery_delta"]["CNN"], 0)
        self.assertIn("CNN", adaptation["weak_points"])

    def test_targeted_practice_and_path_application(self) -> None:
        from backend.app.models import CourseResource, LearningPathNode, StudentAnswer

        def register(name):
            result = self.client.post("/api/auth/register", json={
                "username": name, "email": name + "@example.com", "password": "secret123"
            }).json()
            return {"Authorization": "Bearer " + result["access_token"]}, result["user"]["id"]

        owner, user_id = register("practice_owner")
        visitor, _ = register("practice_visitor")
        with self.Session() as db:
            db.add_all([
                Course(id=2, name="统计学"),
                KnowledgePoint(id=2, course_id=1, name="概率"),
                Question(id=2, course_id=1, knowledge_point_id=2, question_type="true_false",
                         stem="概率属于零至一的闭区间吗？", answer="正确", difficulty=0.3),
                CourseResource(id=20, course_id=1, knowledge_point_id=1, title="卷积讲义", content="局部窗口",
                               resource_type="lecture", source_type="catalog", version="v1"),
                LearningPath(id=22, user_id=user_id, course_id=1, title="机器学习", goal="掌握方法"),
                LearningPathNode(id=8, path_id=22, step_order=1, title="入门", objective="回顾", status="completed"),
                LearningPathNode(id=9, path_id=22, step_order=2, title="概率", objective="概率练习"),
                LearningPathNode(id=10, path_id=22, step_order=3, title="CNN", objective="卷积练习"),
            ])
            db.commit()
        questions = "/api/v1/courses/1/assessment/questions"
        changes = {"title": "本周复习", "goal": "完成概率和 CNN 的练习"}
        self.assertEqual(self.client.patch("/path/22", headers=visitor, json=changes).status_code, 403)
        self.assertEqual(self.client.patch("/path/22", headers=owner, json=changes).json()["title"], "本周复习")
        self.assertEqual(self.client.get("/path/detail?pathId=22", headers=owner).json()["goal"], changes["goal"])
        self.assertEqual(self.client.get(questions + "?path_id=22", headers=visitor).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/courses/2/assessment/questions?path_id=22", headers=owner).status_code, 422)
        submission = {"path_id": 22, "course_id": 1, "answers": [
            {"question_id": 1, "answer": "未知", "elapsed_seconds": 12},
            {"question_id": 2, "answer": "true", "elapsed_seconds": 4},
        ]}
        self.assertEqual(self.client.post("/api/v1/evaluations/submit", json=submission, headers=visitor).status_code, 404)
        submitted = self.client.post("/api/v1/evaluations/submit", json=submission, headers=owner)
        self.assertEqual(submitted.status_code, 200, submitted.text)
        result = submitted.json()
        self.assertEqual(result["correct_count"], 1)
        scores = result["adaptation"]["after_mastery"]
        self.assertLess(scores["CNN"], scores["概率"])
        self.assertEqual(result["wrong_items"][0]["knowledge_point"], "CNN")
        resources = result["adaptation"]["recommended_resources"]
        self.assertEqual(self.client.get(resources[0]["url"], headers=owner).json()["content"], "局部窗口")
        retry = self.client.get(questions + "?retry_question_id=1", headers=owner).json()
        self.assertEqual([item["knowledge_point"] for item in retry], ["CNN"])
        with self.Session() as db:
            db.add(Question(id=3, course_id=1, knowledge_point_id=1, question_type="true_false",
                            stem="卷积权重在空间位置间共享。", answer="正确", difficulty=0.6))
            db.commit()
        retry = self.client.get(questions + "?retry_question_id=1&limit=1", headers=owner).json()
        self.assertEqual([item["id"] for item in retry], [3])
        self.assertEqual(self.client.get(questions + "?retry_question_id=1", headers=visitor).status_code, 404)
        url = f"/api/v1/evaluations/{result['evaluation_id']}/apply"
        self.assertEqual(self.client.post(url, headers=visitor).status_code, 404)
        self.assertTrue(self.client.post(url, headers=owner).json()["applied"])
        self.assertTrue(self.client.post(url, headers=owner).json()["applied"])
        with self.Session() as db:
            nodes = db.query(LearningPathNode).filter_by(path_id=22).order_by(LearningPathNode.step_order).all()
            self.assertEqual([node.id for node in nodes], [8, 10, 9])
            self.assertEqual(nodes[0].status, "completed")
            self.assertEqual(db.query(StudentAnswer).filter_by(user_id=user_id, question_id=1).one().elapsed_seconds, 12)

    def test_imported_multiple_choice_options_survive_grading(self) -> None:
        import json

        teacher = self.client.post("/api/auth/login", json={"email": "teacher1@example.com", "password": "secret123"})
        headers = {"Authorization": "Bearer " + teacher.json()["access_token"]}
        question = {"type": "multiple_choice", "stem": "请选择两个监督学习任务",
                    "options": ["分类", "聚类", "回归"], "answer": ["分类", "回归"]}
        imported = self.client.post("/api/v1/courses/1/resources/import", headers=headers, json={
            "filename": "练习.json", "source_type": "question_json", "content": json.dumps({"questions": [question]})
        })
        self.assertEqual(imported.status_code, 200, imported.text)
        questions = self.client.get("/api/v1/courses/1/assessment/questions", headers=headers).json()
        item = next(q for q in questions if q["question_type"] == "multiple_choice")
        self.assertEqual(item["stem"], question["stem"])
        self.assertNotIn("answer", item)
        self.assertEqual([o["text"] for o in item["options"]], question["options"])
        graded = self.client.post("/api/v1/evaluations/submit", headers=headers, json={"course_id": 1, "answers": [
            {"question_id": item["id"], "answer": "C,A"}
        ]})
        self.assertEqual(graded.json()["correct_count"], 1)

    def test_feedback_and_platform_settings_are_persisted(self) -> None:
        created = self.client.post(
            "/api/feedback",
            json={"content": "生成的讲义缺少示例代码", "contact": "student@example.com", "type": "功能建议"},
        )
        self.assertEqual(created.status_code, 200)
        feedback_id = created.json()["feedback"]["id"]

        with self.Session() as db:
            db.add(
                User(
                    username="feedback_admin",
                    email="feedback-admin@example.com",
                    password_hash=hash_password("secret123"),
                    role="admin",
                    is_admin=True,
                    status="active",
                )
            )
            db.commit()
        admin = self.client.post(
            "/api/auth/login", json={"email": "feedback-admin@example.com", "password": "secret123"}
        ).json()
        headers = {"Authorization": f"Bearer {admin['access_token']}"}

        listed = self.client.get("/admin/feedback", headers=headers)
        self.assertEqual(listed.json()["items"][0]["id"], feedback_id)
        resolved = self.client.put(f"/admin/feedback/{feedback_id}/status", headers=headers, json={"status": "已解决"})
        self.assertEqual(resolved.json()["status"], "已解决")

        saved = self.client.put("/admin/settings", headers=headers, json={"siteName": "汇知灵创"})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(self.client.get("/admin/settings", headers=headers).json()["siteName"], "汇知灵创")

    def test_learning_path_delete_requires_owner_and_removes_it_from_history(self) -> None:
        owner = self.client.post(
            "/api/auth/register",
            json={"username": "path_owner", "email": "path-owner@example.com", "password": "secret123"},
        ).json()
        stranger = self.client.post(
            "/api/auth/register",
            json={"username": "path_stranger", "email": "path-stranger@example.com", "password": "secret123"},
        ).json()
        owner_id = owner["user"]["id"]
        with self.Session() as db:
            path = LearningPath(
                user_id=owner_id,
                course_id=1,
                title="待删除路径",
                goal="验证删除链路",
                status="active",
                progress=0,
            )
            db.add(path)
            db.commit()
            db.refresh(path)
            path_id = path.id

        stranger_headers = {"Authorization": f"Bearer {stranger['access_token']}"}
        self.assertEqual(
            self.client.delete(f"/path/delete?pathId={path_id}", headers=stranger_headers).status_code,
            403,
        )

        owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
        deleted = self.client.delete(f"/path/delete?pathId={path_id}", headers=owner_headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(deleted.json()["success"])

        history = self.client.get(f"/path/list?userId={owner_id}", headers=owner_headers)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["items"], [])
        self.assertEqual(self.client.delete(f"/path/delete?pathId={path_id}", headers=owner_headers).status_code, 404)


if __name__ == "__main__":
    unittest.main()
