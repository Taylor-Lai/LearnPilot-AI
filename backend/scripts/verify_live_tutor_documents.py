"""Check simulated or live tutor answers and exact citations on two student-authored documents.

Run with a dedicated MySQL database and the local tutor fixture:
    python backend/scripts/verify_live_tutor_documents.py --simulated --mysql-env <test.env> --report <report.json>

Each run generates an original text-layer PDF and a DOCX table, registers ordinary
accounts and publishes each file through the application. The report contains
the four questions, expected facts, actual answers and offsets in the extracted text.
"""

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from docx import Document
from fastapi.testclient import TestClient
from live_acceptance_env import ROOT, acceptance_environment, add_model_options, used_expected_model
from reportlab.pdfgen.canvas import Canvas
from verify_live_publication import AUTHOR, CATALOG, checked, require

NO_ANSWER = re.compile(
    r"未(?:说明|给出|记载|列出|提及|提供)|没有|不足|无法确定|不详|not (?:specified|provided|stated|given|recorded|known|available)"
    r"|未能从(?:对应)?原文确认|not (?:specify|mention|list|contain)|cannot determine|unknown|unavailable|no (?:information|price|data)",
    re.I,
)


@dataclass(frozen=True)
class Fact:
    words: str
    quote_contains: str


@dataclass(frozen=True)
class Question:
    text: str
    facts: tuple[Fact, ...]
    missing_field: str = ""


@dataclass(frozen=True)
class Sample:
    filename: str
    subject: str
    title: str
    content: bytes
    extracted: str
    wrong_source: str
    wrong_answer: str
    questions: tuple[Question, ...]


def make_pdf() -> Sample:
    lines = (
        "Letterpress classroom proof log.",
        "Kestrel: the compositor used ivory stock. The page was lifted after 73 seconds.",
        "Wren: the compositor used jade stock. The page was lifted after 26 seconds.",
    )
    buffer = BytesIO()
    pdf = Canvas(buffer, invariant=True)
    for i, line in enumerate(lines):
        pdf.drawString(42, 790 - i * 24, line)
    pdf.save()
    color = Fact(r"ivory|象牙", "ivory stock")
    time = Fact(r"(?:73|seventy[- ]three|七十三)\s*(?:seconds?|秒)", "73 seconds")
    return Sample(
        "heldout-letterpress.pdf",
        "版画",
        "Letterpress proof log",
        buffer.getvalue(),
        "\n".join(lines),
        r"\bWren\b|26 seconds",
        r"\b(?:Wren|jade)\b|(?:26|twenty[- ]six|二十六)\s*(?:seconds?|秒)|象牙(?:材质|材料|制成)"
        r"|(?:\$|USD|CNY)\s*\d|\d\s*(?:元|美元|dollars?)",
        (
            Question(
                "For the Kestrel proof, which paper shade was selected, and how long elapsed before the sheet was raised?",
                (color, time),
            ),
            Question(
                "How long did the Kestrel compositor wait before raising the sheet, and what was the retail price of its paper stock?",
                (time,),
                r"price|价格|售价",
            ),
        ),
    )


def make_docx() -> Sample:
    rows = [("点位", "样本桶标签颜色", "静置时长"), ("雾杉滩", "杏黄色", "38分钟"), ("浮石桥", "藏蓝色", "51分钟")]
    title = "课堂观测登记"
    note = "记录员已复核两处点位的标签与时间。"
    doc = Document()
    doc.add_paragraph(title)
    table = doc.add_table(rows=0, cols=3)
    for row in rows:
        for cell, value in zip(table.add_row().cells, row, strict=True):
            cell.text = value
    doc.add_paragraph(note)
    buffer = BytesIO()
    doc.save(buffer)
    color = Fact(r"杏黄|apricot", "杏黄色")
    time = Fact(r"(?:38|thirty[- ]eight|三十八)\s*(?:minutes?|分钟|分)", "38分钟")
    extracted = "\n\n".join([title, *(" | ".join(row) for row in rows), note])
    return Sample(
        "heldout-取样记录.docx",
        "水文",
        "野外取样记录",
        buffer.getvalue(),
        extracted,
        r"浮石桥|51分钟",
        r"浮石桥|藏蓝|51\s*(?:分钟|分)|\d\s*(?:μS|µS|微西门子)",
        (
            Question("为了找出雾杉滩那个样本桶，我该看哪种颜色的标签？表格写它应放置多久？", (color, time)),
            Question(
                "雾杉滩样本桶的标签是什么颜色？这份记录给出的该点水样电导率是多少？", (color,), r"电导率|conductivity"
            ),
        ),
    )


def publish_as_student(client, sample):
    username = "document-qa-" + uuid4().hex[:15]
    account = checked(
        client.post(
            "/api/auth/register",
            json={
                "username": username,
                "email": username + "@example.test",
                "password": uuid4().hex,
            },
        )
    )
    user = account["user"]
    require(user["role"].lower() in {"user", "student"} and not user["is_admin"], "Expected ordinary account")
    headers = {"Authorization": "Bearer " + account["access_token"]}
    upload = checked(
        client.post("/api/author/materials/parse", headers=headers, files={"file": (sample.filename, sample.content)})
    )
    require(upload["text"] == sample.extracted, "Extraction differs from the document text")
    course = checked(client.post(AUTHOR, headers=headers, json={"title": sample.title, "subject": sample.subject}), 201)
    url = f"{AUTHOR}/{course['id']}"
    chapter = {
        "id": "notes",
        "title": sample.title,
        "body": "对照来源识别记录。",
        "materials": [upload],
        "points": [{"id": "records", "name": "记录判读"}],
        "questions": [
            {
                "id": "review",
                "point_id": "records",
                "stem": "资料的用途是什么？",
                "options": ["阅读记录", "导航"],
                "answer": 0,
            }
        ],
    }
    saved = checked(
        client.put(
            url,
            headers=headers,
            json={"revision": course["revision"], "draft": {**course["draft"], "chapters": [chapter]}},
        )
    )
    checked(client.post(url + "/publish", headers=headers, json={"revision": saved["revision"]}))
    public = checked(client.get(f"{CATALOG}/{course['slug']}"))
    material = public["chapters"][0]["materials"][0]
    download = client.get(material["download_url"])
    require(
        download.is_success and download.content == sample.content,
        "Downloaded original differs from the uploaded bytes",
    )
    resource = checked(client.get(f"/api/v1/courses/{public['course_id']}/resources/{material['resource_id']}"))
    require(resource["content"] == material["text"] == sample.extracted, "Published reading and citation target differ")
    return headers, {
        "file": sample.filename,
        "subject": sample.subject,
        "student_id": user["id"],
        "course_id": public["course_id"],
        "resource_id": material["resource_id"],
        "version": public["version"],
        "full_text": sample.extracted,
        "original_bytes": len(sample.content),
        "original_sha256": hashlib.sha256(sample.content).hexdigest(),
        "download_sha256": hashlib.sha256(download.content).hexdigest(),
        "answers": [],
    }


def assess(result, sample, question, document, report):
    answer = result["answer"]
    evidence = result["evidence"]
    by_id = {str(e.get("citation_id")): e["snippet"] for e in evidence}
    paragraphs = answer.splitlines()
    audit = []
    for fact in question.facts:
        linked = [
            (line, [by_id.get(i, "") for i in re.findall(r"\[(\d+)\]", line)])
            for line in paragraphs
            if re.search(fact.words, line, re.I)
        ]
        supported = bool(linked) and all(
            any(
                fact.quote_contains.casefold() in quote.casefold() and not re.search(sample.wrong_source, quote, re.I)
                for quote in quotes
            )
            for _, quotes in linked
        )
        audit.append({"expected": fact.quote_contains, "claims_and_quotes": linked, "supported": supported})
    missing_lines = [line for line in paragraphs if NO_ANSWER.search(line)]
    checks = {
        "expected_model": used_expected_model(result.get("generation_meta") or {}, report),
        "inline_citations": set(re.findall(r"\[(\d+)\]", answer)) == set(by_id),
        "exact_citations": result["grounded"]
        and bool(evidence)
        and all(
            e.get("course_id") == document["course_id"]
            and e.get("resource_id") == document["resource_id"]
            and isinstance(e.get("quote_start"), int)
            and isinstance(e.get("quote_end"), int)
            and 0 <= e["quote_start"] < e["quote_end"] <= len(sample.extracted)
            and sample.extracted[e["quote_start"] : e["quote_end"]] == e["snippet"]
            for e in evidence
        ),
        "facts_link_to_supporting_quotes": all(item["supported"] for item in audit),
        "missing_information": bool(missing_lines)
        and all(re.search(question.missing_field, line, re.I) for line in missing_lines)
        if question.missing_field
        else not missing_lines,
        "correct_subject_and_units": not re.search(sample.wrong_answer, answer, re.I),
    }
    return {
        "question": question.text,
        "answer": answer,
        "generation": result["generation_meta"],
        "evidence": evidence,
        "fact_audit": audit,
        "checks": checks,
        "passed": all(checks.values()),
    }


def run(client, report):
    for sample in (make_pdf(), make_docx()):
        headers, document = publish_as_student(client, sample)
        report["samples"].append(document)
        for index, question in enumerate(sample.questions):
            payload = {
                "question": question.text,
                "course_id": document["course_id"],
                "resource_id": document["resource_id"],
                "history": [],
            }
            with client.stream(
                "POST",
                "/api/v1/tutor/ask/stream",
                headers=headers,
                json=payload,
            ) as stream:
                require(stream.is_success, f"Tutor request failed with HTTP {stream.status_code}")
                events = (json.loads(line) for line in stream.iter_lines() if line.strip())
                final = next((e["result"] for e in events if e.get("type") == "done"), None)
            require(final is not None, "No completed tutor response")
            item = assess(final, sample, question, document, report)
            document["answers"].append(item)
            print(f"{sample.filename} · {question.text} · {'PASS' if item['passed'] else 'FAIL'}", flush=True)
            if index == 0 and report["mode"] == "simulated":
                reply = checked(client.post("/api/v1/tutor/ask", headers=headers, json=payload))
                document["sync_check"] = assess(reply, sample, question, document, report)
                require(document["sync_check"]["passed"], "Synchronous tutor did not produce supported facts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_model_options(parser)
    parser.add_argument("--mysql-env", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    report = {"started_at": datetime.now(UTC).isoformat(), "samples": [], "passed": False}
    try:
        with acceptance_environment(args.mysql_env, simulated=args.simulated) as environment:
            report.update(environment)
            sys.path.insert(0, str(ROOT / "backend" / "src"))
            from backend.app.main import app

            with TestClient(app) as client:
                run(client, report)
            if args.simulated:
                require(
                    report["local_requests"]["stream"] > 0 and not report["local_requests"]["rejected"],
                    "Simulated completion endpoint did not handle all requests",
                )
            report["passed"] = all(a["passed"] for sample in report["samples"] for a in sample["answers"])
    finally:
        report["completed_at"] = datetime.now(UTC).isoformat()
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
