"""Offline test double for the tutor's three model prompts.

This deliberately limited grammar understands rehearsal notes, proof logs, rhythm
examples and table lookups. Values and subjects come from the supplied passages.
It emits several known model mistakes so the application still has to verify them.
Nothing here is loaded by the application or used to score the acceptance checks.
"""

import json
import re
from dataclasses import dataclass


class UnsupportedPrompt(ValueError):
    """The local test fixture cannot service this model request."""


@dataclass(frozen=True)
class Observation:
    subject: str
    field: str
    value: str
    source: int


def _observations(text: str, index: int) -> list[Observation]:
    results = []
    card = re.search(r"([\w]{1,12}组)见([^，。\s]+?)纸签就定格", text)
    if card:
        results.append(Observation(card[1], "纸签颜色", card[2], index))
        duration = re.search(r"定格时间[是为]\s*(\d+\s*秒)", text)
        if duration:
            results.append(Observation(card[1], "定格时间", duration[1], index))
    exposure = re.search(r"([\w]{1,12}组)[^。]*?曝光时间[是为]\s*(\d+\s*毫秒)", text)
    if exposure:
        results.append(Observation(exposure[1], "曝光时间", exposure[2], index))
    proof = re.search(r"([\w -]+):\s*the compositor used ([\w -]+? stock)\b", text, re.I)
    if proof:
        subject = proof[1].strip()
        results.append(Observation(subject, "paper shade", proof[2], index))
        wait = re.search(r"(?:lifted|raised) after (\d+\s+seconds?)", text, re.I)
        if wait:
            results.append(Observation(subject, "wait time", wait[1], index))
    rhythm = re.search(r"([^，：。\s]+?)示范采用([^，。\s]+?)的分组", text)
    if rhythm:
        results.append(Observation(rhythm[1], "示范分组", rhythm[2], index))
    return results


def _requested(question: str) -> list[str]:
    fields = []
    if "颜色" in question:
        fields.append("纸签颜色")
    if "曝光" in question:
        fields.append("曝光时间")
    elif "写完" in question and "编号" in question:
        fields.append("写完编号用时")
    elif re.search(r"保持多少秒|不动多久|定格多久|定格时间", question):
        fields.append("定格时间")
    if "分组" in question:
        fields.append("示范分组")
    if "paper shade" in question.lower():
        fields.append("paper shade")
    if re.search(r"\b(?:how long|elapsed|wait time)\b", question, re.I):
        fields.append("wait time")
    if "retail price" in question.lower():
        fields.append("retail price")
    if not fields:
        raise UnsupportedPrompt("Unsupported question in simulated passage extraction or review")
    return fields


def _generate(data: dict) -> dict:
    question = data["question"]
    passages = data["sentences"]
    requested = _requested(question)
    facts = [fact for passage in passages for fact in _observations(passage["text"], passage["id"])]
    named = list(dict.fromkeys(f.subject for f in facts if f.subject.casefold() in question.casefold()))
    items = []
    for subject in named or [""]:
        for field in requested:
            match = next((f for f in facts if f.subject == subject and f.field == field), None)
            label = (subject + " · " + field) if subject and field != "retail price" else field
            if match:
                # Emit a plausible but wrong id. The adapter must relocate the actual quote.
                wrong_id = next((row["id"] for row in passages if row["id"] != match.source), match.source + 1)
                items.append({"field": label, "value": match.value, "id": wrong_id})
            elif subject and field in {"曝光时间", "写完编号用时"}:
                stop = next((f for f in facts if f.subject == subject and f.field == "定格时间"), None)
                if stop:
                    # Real failure modes: the same unit attached to a different action,
                    # and a made-up measurement which has no occurrence in the source.
                    items.append({"field": label, "value": stop.value, "id": stop.source})
                    invented = int(re.search(r"\d+", stop.value)[0]) + 10000
                    items.append({"field": label, "value": f"{invented}毫秒", "id": stop.source})
                    continue
                items.append({"field": label, "value": None, "id": None})
            else:
                items.append({"field": label, "value": None, "id": None})
    return {"items": items}


def _column_asked(question: str, column: str) -> bool:
    if column in question:
        return True
    if "颜色" in column:
        return "颜色" in question
    if "时长" in column:
        action = column.removesuffix("时长")
        return bool(action and action in question) or (
            action == "静置" and re.search(r"(?:静置|放置|搁置)(?:需要)?多久", question) is not None
        )
    return False


def _select_columns(data: dict) -> dict:
    question, cells = data["question"], data["cells"]
    if not ("颜色" in question or "电导率" in question or "多久" in question or any(c in question for c in cells)):
        raise UnsupportedPrompt("Unsupported table question")
    # Reproduce the previously observed omission for a paraphrased duration.
    return {
        "columns": [
            col
            for col in list(cells)[1:]
            if _column_asked(question, col) and not ("时长" in col and "放置多久" in question and col not in question)
        ]
    }


def _review(data: dict) -> dict:
    question = data["question"]
    if "missing" in data:
        missing = data["missing"].partition("：")[-1].rstrip("。")
        return {
            "asked_property": missing,
            "source_property": "",
            "requested": bool(missing and missing.casefold() in question.casefold()),
            "entailed": False,
        }
    label = data["field"]
    subject, separator, field = label.rpartition(" · ")
    field = field if separator else label
    quote, value = data["quote"], data["value"]
    if data.get("header"):
        columns = [c.strip() for c in data["header"].strip("|").split("|")]
        values = [v.strip() for v in quote.strip("|").split("|")]
        matches_row = bool(subject and values and subject == values[0])
        return {
            "asked_property": field if _column_asked(question, field) else "",
            "source_property": next((col for col, cell in zip(columns, values, strict=False) if cell == value), ""),
            "requested": matches_row and subject in question and _column_asked(question, field),
            "entailed": matches_row
            and len(columns) == len(values)
            and field in columns
            and values[columns.index(field)] == value,
        }
    observations = _observations(quote, 0)
    requested = field in _requested(question) and (not subject or subject.casefold() in question.casefold())
    return {
        "asked_property": field if requested else "",
        "source_property": next((f.field for f in observations if f.value == value), ""),
        "requested": requested,
        "entailed": any(
            f.field == field and f.value == value and (not subject or f.subject == subject) for f in observations
        ),
    }


def simulate_completion(prompt: str) -> dict:
    """Return only the raw simulated model JSON. Unsupported prompt shapes fail loudly."""
    try:
        data = json.loads(prompt.strip().rsplit("\n", 1)[-1])
    except (ValueError, AttributeError) as exc:
        raise UnsupportedPrompt("Expected a structured evidence prompt") from exc
    if not isinstance(data, dict) or not isinstance(data.get("question"), str):
        raise UnsupportedPrompt("Missing question in evidence prompt")
    if "sentences" in data:
        return _generate(data)
    if "cells" in data:
        return _select_columns(data)
    if "quote" in data or "missing" in data:
        return _review(data)
    raise UnsupportedPrompt("Unsupported tutor prompt type")
