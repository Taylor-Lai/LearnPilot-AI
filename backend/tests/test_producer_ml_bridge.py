from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("DATABASE_MODE", "sqlite")
os.environ.setdefault("SQLITE_DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("USE_ML_SERVICE", "false")
os.environ.setdefault("LEARNPILOT_LLM_MODE", "template")

from backend.app.api.producer import _merge_ml_generation, _ml_generation_payload


class ProducerMlBridgeTest(unittest.TestCase):
    def test_empty_resource_search_is_explicit_in_ml_request(self) -> None:
        with patch("backend.app.api.producer._matching_resources", return_value=[]):
            payload = _ml_generation_payload(None, "课程专属主题", "练习", "student")
        self.assertEqual(payload["resources"], [])
        self.assertEqual(payload["knowledge_graph"][0]["name"], "课程专属主题")

    def test_ml_resource_bundle_enriches_legacy_frontend_shape(self) -> None:
        local_result = {
            "topic": "CNN",
            "lecture": {"title": "旧讲义", "content": "旧内容"},
            "videos": [],
            "agent_traces": [{"agent": "本地生成器"}],
        }
        ml_result = {
            "generated_cards": [
                {
                    "resource_bundle": {
                        "title": "CNN 个性化资源包",
                        "formats": {
                            "lecture": {"markdown": "# CNN\n个性化讲义"},
                            "mind_map": {
                                "mermaid": "mindmap\n  root((CNN))",
                                "nodes": [{"id": "cnn", "label": "CNN"}],
                                "edges": [],
                            },
                            "quiz_bank": {
                                "questions": [
                                    {
                                        "id": "q1",
                                        "type": "short_answer",
                                        "prompt": "卷积核的作用是什么？",
                                        "answer": "提取局部特征",
                                        "rubric": ["说明局部感受野"],
                                    }
                                ]
                            },
                            "video_storyboard": {
                                "scenes": [
                                    {
                                        "visual": "卷积核移动",
                                        "narration": "观察卷积核如何提取局部特征。",
                                    }
                                ]
                            },
                        },
                    },
                    "quality_check": {"passed": True},
                    "review_cycle": {"attempts": 1},
                    "safety_meta": {"safe": True},
                    "rag_context": [{"resource_id": "r1"}],
                }
            ],
            "agent_traces": [{"agent": "RAG 检索智能体"}],
        }

        merged = _merge_ml_generation(local_result, ml_result)

        self.assertEqual(merged["lecture"]["title"], "CNN 个性化资源包")
        self.assertIn("个性化讲义", merged["lecture"]["content"])
        self.assertEqual(merged["exercises"][0]["answer"], "提取局部特征")
        self.assertIn("mindmap", merged["mind_map"]["content"])
        self.assertTrue(merged["generation_quality"]["passed"])
        self.assertEqual(len(merged["agent_traces"]), 2)
        self.assertTrue(merged["videos"][0]["generated"])
        self.assertIn("卷积核移动", merged["videos"][0]["animation_html"])

        selective = {"topic": "CNN", "requested_types": ["exercise"], "agent_traces": []}
        bundle = ml_result["generated_cards"][0]["resource_bundle"]
        bundle["manifest"] = [{"type": name} for name in bundle["formats"]]
        _merge_ml_generation(selective, ml_result)
        self.assertEqual(set(selective["resource_bundle"]["formats"]), {"quiz_bank"})
        self.assertEqual(selective["resource_bundle"]["manifest"], [{"type": "quiz_bank"}])
        self.assertTrue(selective["exercises"])
        for omitted in ("videos", "lecture", "mind_map"):
            self.assertNotIn(omitted, selective)

    def test_ml_bridge_drops_invalid_quiz_rows(self) -> None:
        local_result = {
            "topic": "Python",
            "lecture": {"title": "旧讲义", "content": "旧内容"},
            "videos": [],
            "agent_traces": [],
        }
        ml_result = {
            "generated_cards": [{
                "resource_bundle": {"formats": {"quiz_bank": {"questions": [
                    {"id": "bad", "type": "short_answer", "prompt": ""},
                    {"id": "ok", "type": "short_answer", "prompt": "解释变量。", "answer": "变量保存值。"},
                ]}}},
                "rag_context": [],
            }],
        }

        merged = _merge_ml_generation(local_result, ml_result)

        self.assertEqual(len(merged["exercises"]), 1)
        self.assertEqual(merged["exercises"][0]["question"], "解释变量。")


if __name__ == "__main__":
    unittest.main()
