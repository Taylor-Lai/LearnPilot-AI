import asyncio
import json
from unittest.mock import patch

import pytest

from backend.app.adapters.llm_adapter import LLMAdapter, Provider
from backend.app.services.tutor_citations import focused_table, question_units, source_units, verify_citations


def test_unclosed_response_recovers_only_final_brace_after_complete_array():
    decode = LLMAdapter()._decode_json_object
    assert decode('{"items":[{"value":"keep } literal"}]') == {"items": [{"value": "keep } literal"}]}
    for incomplete in ['{"items":[{"value":"cut off', '{"items":[{}', '{"items":[{"value":"ok"},']:
        with pytest.raises(json.JSONDecodeError):
            decode(incomplete)


def test_original_offsets_compound_question_and_wrong_provider_index():
    text = "🎵序言\n蓝灯后等待七小节。\n  第八小节入场。"
    units = source_units([{"snippet": text, "quote_start": 230, "resource_id": 7}])
    result = verify_citations(
        {
            "items": [
                {"field": "等待时间", "value": "七小节", "id": 1},
                {"field": "入场", "value": "第八小节", "id": 2},
                {"field": "演出日期", "value": None, "id": None},
            ]
        },
        units,
        "等待时间、入场和演出日期？",
    )
    assert result["grounded"] and len(result["evidence"]) == 2
    assert "等待时间：七小节 [1]" in result["answer"] and "入场：第八小节 [2]" in result["answer"]
    assert "资料未说明：演出日期" in result["answer"]
    for number, citation in enumerate(result["evidence"], 1):
        assert citation["citation_id"] == number
        assert text[citation["quote_start"] - 230 : citation["quote_end"] - 230] == citation["snippet"]


def test_unsupported_fact_and_two_subjects_in_one_document():
    notes = "Oak: use sand paper. Wait 86 seconds.\nLarch: use linen. Wait 94 seconds."
    units = source_units([{"snippet": notes}])
    question = "Which paper and how long for Oak?"
    for value in ["140 seconds", "94 seconds", None]:
        result = verify_citations({"items": [{"field": "Oak", "value": value, "id": 2}]}, units, question)
        assert result["evidence"] == [] and not result["grounded"]
    result = verify_citations({"items": [{"field": "Oak", "value": "86 seconds", "id": 2}]}, units, question)
    assert result["evidence"][0]["snippet"] == notes.splitlines()[0]
    assert result["answer"] == "Oak：86 seconds [1]"


def test_spurious_unasked_missing_item_is_omitted():
    result = verify_citations(
        {
            "items": [
                {"field": "上色", "value": "檀紫色", "id": 1},
                {"field": "演出日期", "value": None, "id": None},
            ]
        },
        [{"snippet": "票面印檀紫色。"}],
        "票面要如何上色？",
    )
    assert result["answer"] == "上色：檀紫色 [1]"


def test_offline_excerpt_with_redacted_text_cannot_link_to_a_different_span():
    adapter = LLMAdapter()
    notes = [{"snippet": "Email the class at example@example.org. The cover is yellow.", "quote_start": 0}]
    with patch.object(adapter, "_provider", return_value=None):
        result = adapter.tutor_answer("What color is the cover?", evidence=notes)
    assert result["generation_meta"]["fallback_used"] and not result["grounded"]
    assert result["evidence"] == [] and "example@example.org" not in result["answer"]


def test_grounded_stream_only_emits_checked_text():
    adapter = LLMAdapter()
    decoded = json.dumps({"items": [{"field": "入场", "value": "第八小节", "id": 1}]}, ensure_ascii=False)
    provider = Provider("test", "model", "https://example.test", 5, "fixture")

    async def upstream(_provider, prompt, *, temperature):
        assert temperature == 0
        if "entailed" in prompt:
            yield '{"requested":true,"entailed":true}'
            return
        yield decoded[:23]
        yield decoded[23:]

    async def collect():
        with (
            patch.object(adapter, "_provider", return_value=provider),
            patch.object(adapter, "_provider_text_chunks", upstream),
        ):
            return [
                event async for event in adapter.tutor_stream("哪一拍入场？", None, [], [{"snippet": "第八小节入场"}])
            ]

    events = asyncio.run(collect())
    assert [event["type"] for event in events] == ["status", "delta", "answer"]
    assert events[1]["text"] == events[-1]["result"]["answer"] == "入场：第八小节 [1]"
    assert events[-1]["result"]["grounded"] and not events[-1]["result"]["generation_meta"]["fallback_used"]


def test_selected_table_row_preserves_header_and_both_known_and_unknown_parts():
    data = {"snippet": "样本 | 包装 | 校准值\n苔岸 | 青灰 | 41克\n浅湾 | 草绿 | 53克", "quote_start": 20}
    question = "苔岸的包装是什么颜色？收费多少？"
    units = question_units([data], question)
    table = focused_table(units, question)
    assert table is not None and "浅湾" not in table.prompt()
    result = verify_citations(
        {"selections": [{"part": 1, "columns": ["包装"]}, {"part": 2, "columns": []}]}, units, question
    )
    assert result["answer"] == "苔岸 · 包装：青灰 [1]\n\n资料未说明：收费多少。"
    citation = result["evidence"][0]
    assert citation["table_header"] == "样本 | 包装 | 校准值"
    assert (
        data["snippet"][citation["quote_start"] - 20 : citation["quote_end"] - 20]
        == citation["snippet"]
        == "苔岸 | 青灰 | 41克"
    )


def test_markdown_table_preserves_raw_row_and_empty_cells_are_missing():
    data = {"snippet": "| Site | Mass | Color |\n|---|---|---|\n| Bracken | — | Yellow |"}
    question = "What is the mass and color of Bracken?"
    result = verify_citations(
        {"selections": [{"part": 1, "columns": ["Mass", "Color"]}]}, question_units([data], question), question
    )
    assert "Color：Yellow [1]" in result["answer"] and "资料未说明：Bracken · Mass" in result["answer"]
    assert result["evidence"][0]["snippet"] == "| Bracken | — | Yellow |"


def test_empty_model_column_selection_needs_unambiguous_attribute_and_operation():
    sample = {"snippet": "地点 | 记号颜色 | 冷却时长\n石门 | 茶绿 | 52分钟"}
    parts = ["石门使用哪种颜色的记号", "在那里冷却多久", "运输多久", "样品单价是多少"]
    question = "？".join(parts)
    empty = {"selections": [{"part": index, "columns": []} for index in range(1, len(parts) + 1)]}
    result = verify_citations(empty, question_units([sample], question), question)
    assert (
        result["grounded"] and "记号颜色：茶绿 [1]" in result["answer"] and "冷却时长：52分钟 [1]" in result["answer"]
    )
    assert "资料未说明：运输多久。" in result["answer"] and "资料未说明：样品单价是多少。" in result["answer"]
    two_timings = {"snippet": "地点 | 预冷时长 | 冷却时长\n石门 | 41分钟 | 52分钟"}
    assert not verify_citations(empty, question_units([two_timings], question), question)["grounded"]
    placement = {"snippet": "地点 | 静置时长\n石门 | 52分钟"}
    for unrelated in ["石门装置的运输需要多久？", "石门放置在设备上的货物要运输多久？"]:
        assert not verify_citations(empty, question_units([placement], unrelated), unrelated)["grounded"]


@pytest.mark.parametrize("stream", [False, True])
def test_table_selection_calls_handle_each_subquestion_separately(stream):
    adapter = LLMAdapter()
    material = [{"snippet": "试样 | 数量 | 库位\n南港 | 38件 | H2", "quote_start": 0, "resource_id": 5}]
    asked = []

    def reply(prompt, *, temperature):
        assert temperature == 0
        if "entailed" in prompt:
            return {"requested": True, "entailed": True}
        data = json.loads(prompt.split("\n")[-1])
        asked.append(data["question"])
        return {"columns": ["库位"] if "库" in data["question"] else ["数量"]}

    async def parts(_provider, prompt, *, temperature):
        yield json.dumps(reply(prompt, temperature=temperature), ensure_ascii=False)

    async def last_answer(question):
        messages = [msg async for msg in adapter.tutor_stream(question, {}, [], material)]
        return messages[-1]["result"]

    question = "南港的库位是哪里？一共有几件？"
    with (
        patch.object(adapter, "_provider_json", side_effect=reply),
        patch.object(
            adapter, "_provider", return_value=Provider("test", "model", "https://example.test", 5, "fixture")
        ),
        patch.object(adapter, "_provider_text_chunks", parts),
    ):
        result = asyncio.run(last_answer(question)) if stream else adapter.tutor_answer(question, {}, [], material)
    assert asked == ["南港的库位是哪里", "一共有几件"]
    assert "库位：H2 [1]" in result["answer"] and "数量：38件 [1]" in result["answer"]


def test_numeric_answer_stays_with_the_event_named_in_the_question():
    passage = {
        "title": "登台记录",
        "resource_id": 13,
        "snippet": "红队入场时停留12秒。登记员把道具编号写在侧边。",
    }
    generated = {"items": [{"field": "持续时间", "value": "12秒", "id": 1}]}
    wrong_event = "红队把道具编号写完用了多少秒？"
    result = verify_citations(generated, question_units([passage], wrong_event), wrong_event)
    assert not result["grounded"] and not result["evidence"]
    correct_event = "红队入场时停留了多少秒？"
    result = verify_citations(generated, question_units([passage], correct_event), correct_event)
    assert result["grounded"] and result["evidence"][0]["snippet"] == "红队入场时停留12秒。"
