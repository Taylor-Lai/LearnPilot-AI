"""Map verified quotes from the model's redacted input back to the published text."""


def _passage_key(item: dict) -> tuple:
    return item.get("course_id"), item.get("resource_id"), item.get("chunk_id")


def restore_citation_offsets(result: dict, raw_evidence: list[dict]) -> dict:
    if not result.get("grounded"):
        return result
    passages = {_passage_key(item): item for item in raw_evidence}
    verified = []
    for citation in result.get("evidence") or []:
        passage = passages.get(_passage_key(citation)) or {}
        original = passage.get("snippet") or ""
        quote = citation.get("snippet") or ""
        base = passage.get("quote_start")
        reported = citation.get("quote_start")
        offset = reported - base if isinstance(base, int) and isinstance(reported, int) else -1
        if offset < 0 or not original.startswith(quote, offset):
            offset = original.find(quote)
            if offset >= 0 and original.find(quote, offset + 1) != -1 and base is not None:
                offset = -1  # Redaction changed the offset and multiple locations would be possible.
        if not quote or offset < 0:
            return {
                **result,
                "answer": "这条引文无法与原文核对，请选择更具体的资料重新提问。",
                "evidence": [],
                "grounded": False,
            }
        item = dict(citation)
        if isinstance(base, int):
            item.update(quote_start=base + offset, quote_end=base + offset + len(quote))
        verified.append(item)
    return {**result, "evidence": verified}
