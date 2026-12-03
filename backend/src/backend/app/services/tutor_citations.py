"""Resolve the model's per-claim source selections against immutable source text."""

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher

_DIGITS = {char: value for value, char in enumerate("零一二三四五六七八九")}
_DIGITS.update({"〇": 0, "两": 2})
_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}
_NUMERAL = r"[零〇一二两三四五六七八九十百千万]+"
_DURATION_LABEL = re.compile(r"时长|用时|耗时|工期|时间|duration|elapsed time|time", re.I)
_DURATION_QUESTION = re.compile(r"多久|多长时间|how much time|how long (?:did|does|must|should|before|until)\b", re.I)
_DURATION_VALUE = re.compile(
    r"(?:\d|[一二两三四五六七八九十])\s*(?:毫秒|秒|分钟|小时|天|milliseconds?|seconds?|minutes?|hours?|days?)", re.I
)


def _number(token: str) -> Decimal:
    if token[0].isascii():
        return Decimal(token)
    if all(char in _DIGITS for char in token):
        return Decimal("".join(str(_DIGITS[char]) for char in token))
    total = section = digit = 0
    for char in token:
        if char in _DIGITS:
            digit = _DIGITS[char]
        elif char == "万":
            total += (section + digit or 1) * 10000
            section = digit = 0
        else:
            section += (digit or 1) * _UNITS[char]
            digit = 0
    return Decimal(total + section + digit)


def _quantities(text: str, *, ignore_article: bool = False) -> set[Decimal]:
    # Bare 一 often forms an article or connective. Arabic 1 remains checkable.
    return {
        _number(token)
        for token in re.findall(r"-?[0-9]+(?:\.[0-9]+)?|" + _NUMERAL, text)
        if token != "一" or not ignore_article
    }


def source_units(passages: list[dict]) -> list[dict]:
    units = []
    for passage in passages:
        text = passage["snippet"]
        columns = None
        # Preserve source characters and offsets, including Markdown and Unicode.
        for line in re.finditer(r"[^\r\n]+", text):
            # A proof-log entry or table row names its subject once, before the
            # remaining cells/sentences. Keep the label attached to its values.
            entry = line.group()
            label = re.match(r"^\s*\|?\s*([^|:：。.!?！？]{1,55}?)\s*[|:：]", entry)
            is_table = "|" in entry
            if not is_table:
                columns = None
            if label and len(entry) <= 400:
                ranges = [(0, len(entry))]
            else:
                ends = [m.end() for m in re.finditer(r"[。！？]+|[.!?](?=\s|$)", entry)]
                bounds = [0, *ends, len(entry)]
                ranges = zip(bounds[:-1], bounds[1:], strict=True)
            for start, end in ranges:
                quote = entry[start:end].strip()
                if not quote:
                    continue
                unit = {**passage, "snippet": quote}
                if label:
                    unit["_subject"] = label[1].strip()
                if is_table and columns:
                    unit["table_header"] = columns
                if "quote_start" in passage:
                    unit["quote_start"] += line.start() + entry.find(quote, start)
                    unit["quote_end"] = unit["quote_start"] + len(quote)
                units.append(unit)
            if is_table and columns is None:
                columns = entry.strip()
    return units


def question_units(passages: list[dict], question: str) -> list[dict]:
    units = source_units(passages)
    labels = {u["_subject"].casefold() for u in units if u.get("_subject")}
    mentioned = {label for label in labels if label in question.casefold()}
    if mentioned:
        units = [unit for unit in units if not unit.get("_subject") or unit["_subject"].casefold() in mentioned]
    return units


@dataclass
class QuestionTable:
    row: dict
    cells: dict[str, str]
    parts: list[str]

    def prompt(self, part: int = 0) -> str:
        return (
            "你在帮助学生查表，当前只处理一个问题。按学生问的属性找到同义的表头，"
            "把这些列的原名写进 columns 数组；若没有这种属性，返回空数组。不要选择用来定位行的列。"
            '只返回一个 JSON 对象，格式为 {"columns":["列名"]}。\n'
            + json.dumps(
                {
                    "record": self.row["_subject"],
                    "cells": self.cells,
                    "question": self.parts[part],
                },
                ensure_ascii=False,
            )
        )

    def combine(self, responses: list[dict]) -> dict:
        return {
            "selections": [
                {"part": i, "columns": reply["columns"]}
                for i, reply in enumerate(responses, 1)
                if isinstance(reply.get("columns"), list)
            ]
        }

    def explicit_column(self, question: str) -> list[str]:
        """Recover an omitted selection only if the learner unambiguously asks for one column."""
        columns = list(self.cells)[1:]  # first cell names the row
        names = re.findall(r"(?:什么|哪种|哪一种)([\u3400-\u9fff]{2,12}?)(?=的|[？，。\s]|$)", question)
        matches = [col for col in columns if any(col.endswith(name) for name in names)]
        if len(matches) == 1:
            return matches
        if not _DURATION_QUESTION.search(question):
            return []
        timings = [col for col in columns if _DURATION_LABEL.search(col) and _DURATION_VALUE.search(self.cells[col])]
        if len(timings) != 1:
            return []
        # A time for one action cannot be used as the time for another action.
        operation = _DURATION_LABEL.sub("", timings[0]).strip().casefold()
        if len(operation) < 2:
            return []
        # With no matching model selection, use only an explicit action paired with
        # the duration question. A noun like 装置 does not imply the action 静置.
        verbs = ("静置", "放置", "搁置") if operation == "静置" else (operation,)
        if any(
            re.search(re.escape(verb) + r"(?:需要|大约|通常|至少|要|了|约|共|需){0,3}(?:多久|多长时间)", question)
            for verb in verbs
        ):
            return timings
        if operation.isascii() and re.search(r"\b" + re.escape(operation) + r"\b", question, re.I):
            return timings
        return []

    def answer(self, response: dict) -> dict:
        selections = response.get("selections") or []
        choices = {}
        for item in selections if isinstance(selections, list) else []:
            if isinstance(item, dict) and str(item.get("part", "")).isdigit() and isinstance(item.get("columns"), list):
                choices[int(item["part"])] = [
                    name for name in item["columns"] if isinstance(name, str) and name in self.cells
                ]
        lines, unknown = [], []
        for i, part in enumerate(self.parts, 1):
            fields = (choices[i] or self.explicit_column(part)) if i in choices else []
            if fields:
                for name in fields:
                    if not self.cells[name].strip("-–— "):
                        unknown.append(f"资料未说明：{self.row['_subject']} · {name}。")
                        continue
                    line = f"{self.row['_subject']} · {name}：{self.cells[name]} [1]"
                    if line not in lines:
                        lines.append(line)
            else:
                unknown.append(f"资料未说明：{part}。")
        if not lines:
            return {"answer": "当前资料中没有足够的原文依据回答这个问题。", "grounded": False, "evidence": []}
        citation = {key: value for key, value in self.row.items() if key != "_subject"}
        return {
            "answer": "\n\n".join([*lines, *unknown]),
            "grounded": True,
            "evidence": [{**citation, "citation_id": 1}],
        }


def focused_table(units: list[dict], question: str) -> QuestionTable | None:
    """Resolve an explicitly named row before asking which of its columns the learner needs."""
    rows = [
        u
        for u in units
        if u.get("table_header") and u.get("_subject") and u["_subject"].casefold() in question.casefold()
    ]
    if len(rows) != 1:
        return None
    row = rows[0]
    fields = [field.strip() for field in row["table_header"].strip("|").split("|")]
    values = [value.strip() for value in row["snippet"].strip("|").split("|")]
    if len(fields) != len(values) or len(fields) < 2 or len(set(fields)) != len(fields) or not all(fields):
        return None
    parts = [p.strip() for p in re.split(r"[？?；;]", question) if p.strip()]
    if len(parts) > 6:
        return None
    return QuestionTable(row=row, cells=dict(zip(fields, values, strict=True)), parts=parts or [question])


def _terms(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", text.casefold()))
    for phrase in re.findall(r"[\u3400-\u9fff]+", text):
        words.update(phrase[i : i + 2] for i in range(len(phrase) - 1))
    return words


def _overlap(text: str, terms: set[str]) -> float:
    return len(_terms(text) & terms) / max(1, len(terms))


def _measurement_has_competing_anchor(question: str, value: str, selected: dict, units: list[dict]) -> bool:
    """A numeric answer must not migrate between distinct events in one document."""
    if not re.fullmatch(r"\s*[-+]?\d+(?:[.,]\d+)?\s*[^\d\s]{0,14}\s*", value):
        return False
    if len([p for p in re.split(r"[?？;；]", question) if p.strip()]) != 1:
        return False

    # Remove the document / record name, which identifies the material but
    # cannot distinguish between two actions described inside that material.
    body = question.casefold()
    for name in (selected.get("_subject"), selected.get("title")):
        if name:
            for match in SequenceMatcher(None, body, name.casefold(), autojunk=False).get_matching_blocks():
                if match.size >= 2:
                    body = body[: match.a] + " " * match.size + body[match.a + match.size :]

    def anchor_length(unit: dict) -> int:
        spans = SequenceMatcher(None, body, unit["snippet"].casefold(), autojunk=False).get_matching_blocks()
        longest = 0
        for match in spans:
            shared = body[match.a : match.a + match.size]
            for anchor in re.findall(r"[\u3400-\u9fff]{2,}|\b[a-z]{3,}(?: [a-z]{3,})+\b", shared):
                longest = max(longest, len(anchor))
        return longest

    selected_anchor = anchor_length(selected)
    for unit in units:
        if (
            unit is selected
            or unit.get("resource_id") != selected.get("resource_id")
            or unit.get("title") != selected.get("title")
        ):
            continue
        # A distinctive phrase points elsewhere and the cited sentence has no
        # corresponding anchor. A numerical coincidence cannot bridge them.
        if anchor_length(unit) >= max(4, selected_anchor + 3):
            return True
    return False


def _locate(value: str, field: str, question: str, suggested: object, units: list[dict]):
    # Compare actual answer words before consulting the model's sentence index.
    # Preserve the source spelling, time unit, punctuation and capitalization.
    words = value.strip('“”「」"').split()
    if not words or len(value) > 1600:
        return None
    pattern = re.compile(r"\s*".join(re.escape(char) for char in "".join(words)), re.I)
    terms, field_terms, question_terms = _terms(value), _terms(field), _terms(question)
    numbers = _quantities(value, ignore_article=True)
    labels = {unit["_subject"].casefold() for unit in units if unit.get("_subject")}
    subjects = {label for label in labels if label in field.casefold()}
    if not subjects:
        subjects = {label for label in labels if label in question.casefold()}
    candidates = []
    for index, unit in enumerate(units, 1):
        if subjects and unit.get("_subject") and unit["_subject"].casefold() not in subjects:
            continue
        sentence = unit["snippet"]
        if numbers - _quantities(sentence):
            continue
        match = pattern.search(sentence)
        overlap = _overlap(sentence, terms)
        if match is None and (len(terms) < 2 or overlap < 0.42):
            continue
        context = str(unit.get("title") or "") + " " + sentence
        score = (
            match is not None,
            overlap,
            _overlap(context, field_terms),
            _overlap(context, question_terms),
            str(index) == str(suggested),
        )
        candidates.append((score, index, match.group() if match else sentence))
    if not candidates:
        return None
    candidates.sort(key=lambda candidate: candidate[0], reverse=True)
    best = candidates[0]
    if len(candidates) > 1 and candidates[1][0] == best[0] and candidates[1][2] != best[2]:
        return None
    return best[1:]


def verify_citations(generated: dict, units: list[dict], question: str) -> dict:
    table = focused_table(units, question)
    if table is not None:
        return table.answer(generated)
    missing = {"answer": "当前资料中没有足够的原文依据回答这个问题。", "evidence": [], "grounded": False}
    items = generated.get("items")
    if not isinstance(items, list) or not items:
        return missing
    used = {}
    lines, unanswered = [], []
    for item in items:
        if not isinstance(item, dict):
            continue
        field = str(item.get("field") or "").strip().strip("？?")
        if not field:
            continue
        value = item.get("value")
        if value is None or str(value).strip().lower() in {
            "",
            "null",
            "unknown",
            "not specified",
            "未说明",
            "未提供",
            "未记载",
        }:
            if field in question or _overlap(question, _terms(field)) >= 0.4:
                unanswered.append(field)
            continue
        located = _locate(str(value), field, question, item.get("id"), units)
        if located is None:
            if field in question:
                unanswered.append(field)
            continue
        index, excerpt = located
        source = units[index - 1]
        if _measurement_has_competing_anchor(question, excerpt, source, units):
            unanswered.append(field)
            continue
        if index not in used:
            used[index] = {**{k: v for k, v in source.items() if k != "_subject"}, "citation_id": len(used) + 1}
        line = f"{field}：{excerpt} [{used[index]['citation_id']}]"
        if line not in lines:
            lines.append(line)
    if not lines:
        return missing
    for topic in dict.fromkeys(unanswered):
        lines.append(f"资料未说明：{topic}。")
    return {"answer": "\n\n".join(lines), "evidence": list(used.values()), "grounded": True}
