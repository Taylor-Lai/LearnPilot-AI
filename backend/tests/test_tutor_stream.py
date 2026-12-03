import asyncio
import json
import os
import unittest
from contextlib import aclosing
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite://")

from backend.app.adapters.llm_adapter import LLMAdapter, Provider
from backend.app.api.core_routes import stream_tutor
from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models import ChatMessage, Course, CourseResource, PlatformSetting, ResourceChunk, User
from backend.app.schemas.dto import TutorAskRequest
from backend.app.services import tutor_history
from backend.app.services.learning_service import learning_service


class TutorStreamTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(engine)

        def get_session():
            with self.Session() as db:
                yield db

        app.dependency_overrides[get_db] = get_session
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        with self.Session.begin() as db:
            user = User(id=1, username="learner")
            db.add_all([user, Course(id=1, name="AI")])
            db.flush()
            self.headers = {"Authorization": "Bearer " + create_access_token(user)}
        self.url = "/api/v1/tutor/ask/stream"
        self.payload = {"course_id": 1, "question": "解释卷积"}
        self.adapter = learning_service.tutor_agent.llm

    def test_saved_duplicate_citation_is_relocated_within_its_actual_chunk(self):
        chunk_text = "# 乐章\n🎵重奏。"
        quote = "🎵重奏。"
        text = chunk_text + "\n\n# 间奏\n换位。\n\n" + chunk_text
        with self.Session.begin() as db:
            source = CourseResource(course_id=1, source_type="authored_course", resource_type="document",
                                    title="谱例", content=text)
            db.add(source)
            db.flush()
            chunk = ResourceChunk(course_id=1, resource_id=source.id, chunk_index=3, content=chunk_text)
            db.add(chunk)
            db.flush()
            evidence = {"citation_id": 1, "resource_id": source.id, "course_id": 1, "chunk_id": chunk.id,
                        "source_kind": "course", "title": source.title, "snippet": quote,
                        "quote_start": text.index(quote), "quote_end": text.index(quote) + len(quote)}
            source_id = source.id
        with self.Session() as db:
            result = tutor_history.save(db, 1, 1, "最后一章写了什么？", {
                "answer": "重奏。[1]", "hints": [], "next_action": "", "grounded": True, "evidence": [evidence],
            }, None, "")
        url = f"/api/v1/tutor/turns/{result['turn_id']}/citations/1"
        saved = self.client.get(url, headers=self.headers).json()
        assert saved["quote_start"] == text.rindex(quote) and text[saved["quote_start"]:saved["quote_end"]] == quote
        with self.Session.begin() as db:
            db.get(CourseResource, source_id).source_type = "unknown_legacy"
        saved = self.client.get(url, headers=self.headers).json()
        assert saved["snippet"] == quote and not saved["archived"] and "quote_start" not in saved

    def test_archived_citation_is_only_the_learners_saved_excerpt(self):
        with self.Session.begin() as db:
            other = User(username="another-learner")
            source = CourseResource(course_id=1, title="排演说明", resource_type="document", content="台上停三拍。其余幕后记录。")
            db.add_all([other, source])
            db.flush()
            wrong_headers = {"Authorization": "Bearer " + create_access_token(other)}
            source_id = source.id
        with self.Session() as db:
            item = {"citation_id": 1, "course_id": 1, "resource_id": source_id, "source_kind": "course",
                    "title": "排演说明", "location": "片段 1", "snippet": "台上停三拍。"}
            result = tutor_history.save(db, 1, 1, "停几拍？",
                {"answer": "三拍。[1]", "hints": [], "next_action": "", "grounded": True, "evidence": [item]}, None, "")
        url = f"/api/v1/tutor/turns/{result['turn_id']}/citations/1"
        assert self.client.get(url, headers=self.headers).json()["archived"] is False
        with self.Session.begin() as db:
            db.get(CourseResource, source_id).status = "archived"
        saved = self.client.get(url, headers=self.headers)
        assert saved.json()["archived"] and saved.json()["snippet"] == "台上停三拍。"
        assert "其余幕后记录" not in saved.text and "no-store" in saved.headers["Cache-Control"]
        assert self.client.get(url, headers=wrong_headers).status_code == 404
        assert self.client.get(url).status_code == 401
        assert self.client.delete("/api/v1/tutor/history?course_id=1", headers=self.headers).is_success
        assert self.client.get(url, headers=self.headers).status_code == 404

    def test_template_stream_reports_progress_without_an_online_call(self):
        with (
            patch.object(self.adapter.settings, "learnpilot_llm_mode", "template"),
            patch.object(httpx, "AsyncClient") as online,
        ):
            response = self.client.post(self.url, headers=self.headers, json=self.payload)
            online.assert_not_called()
        response.raise_for_status()
        events = list(map(json.loads, response.iter_lines()))
        self.assertEqual([event.get("stage") for event in events], ["retrieving", "retrieved", "local", None])
        self.assertEqual(events[-1]["type"], "done")
        self.assertTrue(events[-1]["result"]["generation_meta"]["fallback_used"])
        with self.Session() as db:
            self.assertEqual(db.query(ChatMessage).count(), 2)

    def test_preflight_and_provider_failure(self):
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 401)
        for field, expected in [("course_id", 404), ("user_id", 403)]:
            self.assertEqual(
                self.client.post(self.url, headers=self.headers, json={**self.payload, field: 77}).status_code, expected
            )

        async def fails(*args):
            yield {"type": "delta", "text": "未完成。"}
            raise ValueError("interrupted")

        with patch.object(learning_service.tutor_agent, "stream", fails):
            response = self.client.post(self.url, headers=self.headers, json=self.payload)
        events = list(map(json.loads, response.iter_lines()))
        self.assertEqual(events[-1]["type"], "error")
        with self.Session.begin() as db:
            self.assertEqual(db.query(ChatMessage).count(), 0)
            db.add(PlatformSetting(id=1, settings_json={"aiTutorEnabled": False}))
        self.assertEqual(self.client.post(self.url, headers=self.headers, json=self.payload).status_code, 403)

    def test_stream_and_sync_reject_identity_before_retrieval_or_course_disclosure(self):
        endpoints = ["/api/v1/tutor/ask", self.url]
        forged = {**self.payload, "user_id": 77, "course_id": 77}
        with patch.object(learning_service, "tutor_evidence") as retrieve:
            for endpoint in endpoints:
                response = self.client.post(endpoint, headers=self.headers, json=forged)
                self.assertEqual(response.status_code, 403)
                self.assertTrue(response.headers["content-type"].startswith("application/json"))
            with self.Session.begin() as db:
                db.add(PlatformSetting(id=1, settings_json={"aiTutorEnabled": False}))
            for endpoint in endpoints:
                for headers in ({}, {"Authorization": "Bearer invalid"}):
                    response = self.client.post(endpoint, headers=headers, json=self.payload)
                    self.assertEqual(response.status_code, 401)
                    self.assertTrue(response.headers["content-type"].startswith("application/json"))
            retrieve.assert_not_called()

    def test_close_before_final_does_not_save_a_half_turn(self):
        closed = []

        async def partial(*args):
            try:
                yield {"type": "delta", "text": "第一段。"}
                raise AssertionError("should never resume after cancellation")
            finally:
                closed.append(True)

        async def read_until_delta():
            with self.Session() as db:
                response = stream_tutor(TutorAskRequest(**self.payload), AsyncMock(), db, db.get(User, 1))
            async with aclosing(response.body_iterator) as body:
                async for raw in body:
                    if json.loads(raw)["type"] == "delta":
                        break

        with patch.object(learning_service.tutor_agent, "stream", partial):
            asyncio.run(read_until_delta())
        self.assertEqual(closed, [True])
        with self.Session() as db:
            self.assertEqual(db.query(ChatMessage).count(), 0)

    def test_saved_history_preserves_sources_and_isolates_accounts_and_courses(self):
        history = "/api/v1/tutor/history"
        ask = "/api/v1/tutor/ask"
        source = [
            {
                "source": "教材",
                "title": "第一章",
                "location": "p.1",
                "chunk_id": 4,
                "snippet": "来源原文",
                "source_url": "https://example.test/course1",
            }
        ]
        with self.Session.begin() as db:
            other = User(id=2, username="other")
            db.add_all([other, Course(id=2, name="Math")])
            db.flush()
            other_headers = {"Authorization": "Bearer " + create_access_token(other)}
            db.add_all(
                [
                    ChatMessage(user_id=1, role="assistant", content="旧版无课程消息", agent_name="TutorAgent"),
                    ChatMessage(user_id=2, role="user", content="另一人的旧版问题", agent_name="TutorAgent"),
                    ChatMessage(user_id=1, role="user", content="其他功能", agent_name="ProducerAgent"),
                ]
            )
        with patch.object(learning_service, "tutor_evidence", return_value=source):
            for question in ["课程1提问", "课程2提问", "通用提问", "另一人提问"]:
                headers = other_headers if question == "另一人提问" else self.headers
                course_id = {"课程1提问": 1, "课程2提问": 2, "通用提问": None, "另一人提问": 1}[question]
                response = self.client.post(ask, headers=headers, json={"question": question, "course_id": course_id})
                response.raise_for_status()
                if question == "课程1提问":
                    original = response.json()
        self.assertEqual(self.client.get(history).status_code, 401)
        self.assertEqual(self.client.delete(history).status_code, 401)
        records = self.client.get(history + "?course_id=1", headers=self.headers).json()
        self.assertEqual(len(records["items"]), 1)
        self.assertEqual(records["items"][0]["result"], original)
        self.assertEqual(records["items"][0]["result"]["evidence"], source)
        self.assertEqual(records["legacy_messages"], [])
        retry = {"question": "课程1提问", "course_id": 1, "replace_turn_id": original["turn_id"]}
        for headers, override in [
            (other_headers, {}),
            (self.headers, {"course_id": 2}),
            (self.headers, {"question": "改题"}),
        ]:
            self.assertEqual(self.client.post(self.url, headers=headers, json={**retry, **override}).status_code, 404)
        response = self.client.post(self.url, headers=self.headers, json=retry)
        new_result = list(map(json.loads, response.iter_lines()))[-1]["result"]
        self.assertEqual(new_result["turn_id"], original["turn_id"])
        self.assertEqual(len(self.client.get(history + "?course_id=1", headers=self.headers).json()["items"]), 1)
        general = self.client.get(history, headers=self.headers).json()
        self.assertEqual([r["question"] for r in general["items"]], ["通用提问"])
        self.assertEqual([r["content"] for r in general["legacy_messages"]], ["旧版无课程消息"])
        with self.Session.begin() as db:
            db.add(PlatformSetting(id=1, settings_json={"aiTutorEnabled": False}))
        deleted = self.client.delete(history, headers=self.headers)
        deleted.raise_for_status()
        after = self.client.get(history, headers=self.headers).json()
        self.assertEqual(after["revision"], deleted.json()["revision"])
        self.assertFalse(after["items"] or after["legacy_messages"])
        self.assertEqual(len(self.client.get(history + "?course_id=1", headers=self.headers).json()["items"]), 1)
        self.client.delete(history + "?course_id=1", headers=self.headers).raise_for_status()
        self.assertEqual(len(self.client.get(history + "?course_id=2", headers=self.headers).json()["items"]), 1)
        self.assertEqual(len(self.client.get(history + "?course_id=1", headers=other_headers).json()["items"]), 1)
        with self.Session() as db:
            self.assertIsNotNone(db.query(ChatMessage).filter_by(content="其他功能").first())
            self.assertIsNone(db.query(ChatMessage).filter_by(content="课程1提问").first())
            self.assertIsNotNone(db.query(ChatMessage).filter_by(content="另一人的旧版问题").first())

    def test_history_limits_recent_turns_and_in_flight_answer_cannot_undo_clear(self):
        result = {"answer": "讲解", "hints": [], "next_action": "复习"}
        with self.Session() as db:
            for index in range(22):
                tutor_history.save(db, 1, 1, str(index), result, None, "")
            rows = tutor_history.read(db, 1, 1)["items"]
            self.assertEqual([item["question"] for item in rows], list(map(str, range(2, 22))))

        async def clear_during_generation(*args):
            yield {"type": "delta", "text": "未完成"}
            with self.Session() as writer:
                tutor_history.clear(writer, 1, 1)
            yield {"type": "answer", "result": result}

        with patch.object(learning_service.tutor_agent, "stream", clear_during_generation):
            response = self.client.post(self.url, headers=self.headers, json=self.payload)
        events = list(map(json.loads, response.iter_lines()))
        self.assertEqual(events[-1]["type"], "error")
        self.assertIn("清空", events[-1]["message"])
        for name in [self.url, "/api/v1/tutor/ask"]:
            stale = self.client.post(name, headers=self.headers, json={**self.payload, "history_revision": ""})
            self.assertEqual(stale.status_code, 409)
        with self.Session() as db:
            self.assertEqual(tutor_history.read(db, 1, 1)["items"], [])
            self.assertEqual(db.query(ChatMessage).count(), 0)

    def test_provider_sentences_arrive_before_end_and_tokens_are_redacted_across_chunks(self):
        adapter = LLMAdapter()
        provider = Provider("qwen", "fake-model", "https://example.test/chat/completions", 3, "mock-key")
        produced = []

        class Upstream(httpx.AsyncByteStream):
            async def __aiter__(self):
                for delta in ["局部连接。", "请联系 tutor@", "example.test。"]:
                    produced.append(delta)
                    frame = json.dumps({"choices": [{"delta": {"content": delta}}]})
                    yield ("data: " + frame + "\n\n").encode()
                yield b"data: [DONE]\n\n"

        def handler(request):
            self.assertTrue(json.loads(request.content)["stream"])
            return httpx.Response(200, stream=Upstream(), headers={"Content-Type": "text/event-stream"})

        mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        async def run():
            async with aclosing(adapter.tutor_stream("解释卷积", {}, [], [])) as events:
                self.assertEqual((await anext(events))["stage"], "generating")
                self.assertEqual((await anext(events))["text"], "局部连接。")
                self.assertEqual(produced, ["局部连接。"])
                rest = [event async for event in events]
                self.assertIn("[已脱敏邮箱]", rest[0]["text"])
                self.assertNotIn("tutor@", str(rest))
                self.assertFalse(rest[-1]["result"]["generation_meta"]["fallback_used"])

        with (
            patch.object(adapter, "_provider", return_value=provider),
            patch.object(httpx, "AsyncClient", return_value=mock_client),
        ):
            asyncio.run(run())
