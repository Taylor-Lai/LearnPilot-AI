from backend.app.models import CourseResource, ResourceChunk
from backend.app.services.course_materials import markdown_chunk_spans, split_markdown
from backend.app.services.learning_service import LearningService
from backend.app.services.tutor_offsets import restore_citation_offsets


def test_citation_after_redacted_email_uses_original_unicode_offsets():
    original = {
        "course_id": 1,
        "resource_id": 3,
        "chunk_id": 4,
        "quote_start": 90,
        "snippet": "🎼排练请联系 student@example.test。灯光熄灭后停三拍。",
    }
    quote = "灯光熄灭后停三拍。"
    citation = {**original, "snippet": quote, "quote_start": 90 + len("🎼排练请联系 [已脱敏邮箱]。")}
    result = restore_citation_offsets({"grounded": True, "evidence": [citation]}, [original])
    item = result["evidence"][0]
    assert original["snippet"][item["quote_start"] - 90 : item["quote_end"] - 90] == quote
    assert "student@example" not in str(result)


def test_citations_cannot_quote_replacement_text_as_if_it_were_the_original():
    original = {"chunk_id": 4, "snippet": "学生邮箱是 student@example.test。"}
    citation = {"chunk_id": 4, "snippet": "学生邮箱是 [已脱敏邮箱]。"}
    result = restore_citation_offsets({"grounded": True, "evidence": [citation]}, [original])
    assert result["grounded"] is False and result["evidence"] == []


def test_repeated_markdown_sections_and_overlapping_chunks_keep_their_source_positions():
    source = "  # 同一段\n🎼敲击三次。\n\n# 过门\n休息。\n\n# 同一段\n🎼敲击三次。\n"
    resource = CourseResource(id=7, course_id=1, content=source, source_type="authored_course")
    text = split_markdown(source)[2]
    chunk = ResourceChunk(id=9, resource_id=7, chunk_index=3, content=text)
    passage = LearningService._course_passage(resource, chunk, [])
    assert passage["quote_start"] == source.rindex(text)
    assert source[passage["quote_start"]:passage["quote_end"]] == passage["snippet"]
    resource.source_type = "unknown_legacy"
    ambiguous = LearningService._course_passage(resource, chunk, [])
    assert ambiguous["snippet"] == text and "quote_start" not in ambiguous

    repeated = " " + "🎼" * 2500 + " "
    spans = list(markdown_chunk_spans(repeated))
    assert spans == [(1, 1201), (1081, 2281), (2161, 2501)]
    assert split_markdown(repeated) == [repeated[a:b] for a, b in spans]
