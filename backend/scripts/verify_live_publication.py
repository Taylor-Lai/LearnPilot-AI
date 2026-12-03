"""Run the author/student lifecycle on isolated MySQL with a simulated or live tutor.

From the repository root:
  python backend/scripts/verify_live_publication.py --simulated --mysql-env .venv/mysqlqa-live/connection.env \
      --report .venv/mysqlqa-live/acceptance.json

Each run creates two ordinary accounts and a new course in the chosen test database.
The tutor questions use only the original rehearsal notes below. No test records are deleted.
"""

import argparse
import json
import logging
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from live_acceptance_env import ROOT, acceptance_environment, add_model_options, used_expected_model

FIRST = "雾桥排演是本班原创的默剧。白桦组见琥珀色纸签就定格，定格时间是27秒。场记在木盒内侧写下本场编号。"
SECOND = "雾桥排演是本班原创的默剧。松针组见松绿色纸签就定格，定格时间是46秒。松针组单独试拍时，摄像曝光时间为19毫秒。"
REVISED = "雾桥排演是本班原创的默剧。白桦组见靛蓝色纸签就定格，定格时间是31秒。场记在木盒内侧写下本场编号。"
FIRST_FACTS = (r"琥珀", r"(?:27|二十七)\s*秒")
SECOND_FACTS = (r"松绿", r"(?:46|四十六)\s*秒")
REVISED_FACTS = (r"靛蓝", r"(?:31|三十一)\s*秒")
SOURCE_QUESTION = "白桦组要等到哪种颜色的纸签出现才停住？这一姿势保持多少秒？"
AUTHOR = "/api/author/courses"
CATALOG = "/api/catalog/courses"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def checked(response, status=200):
    require(
        response.status_code == status,
        f"{response.request.method} {response.request.url.path}: HTTP {response.status_code}, expected {status}",
    )
    return response.json()


def account(client, name):
    body = {"username": name, "email": name + "@example.test", "password": uuid4().hex}
    result = checked(client.post("/api/auth/register", json=body))
    return {"Authorization": "Bearer " + result["access_token"]}


def upload(client, author, filename, original):
    raw = original.encode()
    material = checked(
        client.post(
            "/api/author/materials/parse",
            headers=author,
            files={"file": (filename, raw, "text/plain")},
        )
    )
    require(material["text"] == original, "Upload changed the original text")
    return material


def exercise(client, student, course_id, correct):
    quiz = checked(
        client.get(
            f"/api/v1/courses/{course_id}/assessment/questions",
            params={"chapter": "rehearsal"},
            headers=student,
        )
    )
    require(len(quiz) == 1 and "answer" not in quiz[0], "Expected one public practice question without its answer")
    result = checked(
        client.post(
            "/api/v1/evaluations/submit",
            headers=student,
            json={
                "course_id": course_id,
                "answers": [{"question_id": quiz[0]["id"], "answer": "A"}],
            },
        )
    )
    require(result["correct_count"] == correct and result["total_count"] == 1, "Grading used the wrong edition")
    return {"evaluation_id": result["evaluation_id"], "question_id": quiz[0]["id"], "score": correct}


def read_materials(client, public_url, version, originals):
    detail = checked(client.get(public_url))
    require(detail["version"] == version, "Public reader served the wrong edition")
    chapter = detail["chapters"][0]
    require(chapter["body"] and len(chapter["materials"]) == len(originals), "Missing published chapter or material")
    materials = chapter["materials"]
    for material, original in zip(materials, originals, strict=True):
        resource = checked(client.get(f"/api/v1/courses/{detail['course_id']}/resources/{material['resource_id']}"))
        require(resource["content"] == original == material["text"], "Reader and citation target disagree")
        response = client.get(material["download_url"])
        require(response.is_success and response.content == original.encode(), "Download differs from uploaded bytes")
    return materials


def evidence_sources(materials):
    return {m["resource_id"]: m["text"] for m in materials}


def claims_for_fact(answer, evidence, resource_id, pattern):
    """Every clause asserting this fixture fact must cite the passage that states it."""
    by_id = {item["citation_id"]: item for item in evidence}
    cited = list(re.finditer(r"((?:\[\d+\]\s*)+)", answer))
    previous = 0
    checks = []
    for marker in cited:
        claim = answer[previous : marker.start()]
        previous = marker.end()
        if re.search(pattern, claim):
            sources = [by_id.get(int(number), {}) for number in re.findall(r"\d+", marker.group())]
            checks.append(
                any(s.get("resource_id") == resource_id and re.search(pattern, s["snippet"]) for s in sources)
            )
    return bool(checks) and all(checks) and not re.search(pattern, answer[previous:])


class TutorCheck:
    def __init__(self, client, course_id, report):
        self.client, self.course_id, self.report = client, course_id, report

    def ask(self, actor, case, question, materials, facts, *, pin=None, history=(), absent=False, links=()):
        payload = {"course_id": self.course_id, "question": question, "history": list(history)}
        if pin is not None:
            payload["resource_id"] = pin
        started = time.monotonic()
        with self.client.stream("POST", "/api/v1/tutor/ask/stream", headers=actor, json=payload) as response:
            require(response.status_code == 200, f"Tutor HTTP {response.status_code} ({case})")
            events = [json.loads(line) for line in response.iter_lines() if line]
        require(events and events[-1]["type"] == "done", f"Tutor stream incomplete ({case})")
        result = events[-1]["result"]
        delta = [e["text"] for e in events if e["type"] == "delta" and e.get("text")]
        meta = result.get("generation_meta") or {}
        answer = result.get("answer", "")
        evidence = result.get("evidence") or []
        checks = {}
        row = {
            "case": case,
            "question": question,
            "answer": answer,
            "turn_id": result["turn_id"],
            "model": meta.get("model"),
            "provider": meta.get("provider"),
            "fallback_used": meta.get("fallback_used"),
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "delta_count": len(delta),
            "evidence": [
                {
                    k: e.get(k)
                    for k in (
                        "citation_id",
                        "resource_id",
                        "course_id",
                        "title",
                        "snippet",
                        "location",
                        "quote_start",
                        "quote_end",
                    )
                }
                for e in evidence
            ],
            "checks": checks,
        }
        self.report["responses"].append(row)
        checks["expected_model"] = used_expected_model(meta, self.report)
        require(checks["expected_model"], f"Unexpected model or fallback ({case})")
        checks["streamed_answer"] = bool(delta) and "".join(delta).strip() == answer.strip()
        sources = evidence_sources(materials)
        checks["original_quotes"] = all(
            e.get("course_id") == self.course_id
            and e.get("resource_id") in sources
            and bool(e.get("snippet"))
            and e["snippet"] in sources[e["resource_id"]]
            and isinstance(e.get("quote_start"), int)
            and isinstance(e.get("quote_end"), int)
            and 0 <= e["quote_start"] < e["quote_end"] <= len(sources[e["resource_id"]])
            and sources[e["resource_id"]][e["quote_start"] : e["quote_end"]] == e["snippet"]
            and (pin is None or e["resource_id"] == pin)
            for e in evidence
        )
        # Footers and source lists cannot stand in for an answer to the question.
        prose = re.split(r"(?:^|\n)\s*(?:#{1,6}\s*)?(?:参考资料|引用来源|参考来源)\s*[:：]?\s*(?:\n|$)", answer)[0]
        citations = {int(n) for n in re.findall(r"\[(\d+)\]", prose)}
        returned = {e.get("citation_id") for e in evidence}
        checks["inline_citations"] = citations == returned and (absent or bool(citations))
        if absent:
            checks["abstained"] = (
                result["grounded"] is False
                and not evidence
                and bool(
                    re.search(
                        r"未(?:给|提|说明|写|记|载|列|标|包含|涉及|明确)|没有|无法|不足|不能确定|不清楚|不详|不确定|缺少|无从",
                        prose,
                    )
                )
            )
            checks["no_invented_duration"] = not re.search(
                r"(?:\d+|[一二三四五六七八九十]+)\s*(?:毫秒|秒|ms|seconds?)", prose, re.I
            )
        else:
            checks["grounded"] = result["grounded"] is True
            checks["no_unrequested_exposure"] = not re.search(r"(?:19|十九)\s*(?:毫秒|ms)", prose, re.I)
            for resource_id, expected in facts.items():
                snippets = " ".join(e.get("snippet", "") for e in evidence if e.get("resource_id") == resource_id)
                checks[f"facts_and_support_{resource_id}"] = all(
                    re.search(pattern, snippets) and claims_for_fact(prose, evidence, resource_id, pattern)
                    for pattern in expected
                )
            for subject, fact, other_subject, source_id in links:
                # Each group's line must cite the note that actually supports its assigned colour.
                claims = re.findall(rf"{subject}(?:(?!{other_subject}).){{0,180}}", prose, re.S)
                ids = {e["citation_id"] for e in evidence if e["resource_id"] == source_id}
                checks[f"association_{subject}"] = any(
                    fact in claim and any(f"[{number}]" in claim for number in ids) for claim in claims
                )
        print(
            f"{case}: {row['model']}; {row['elapsed_seconds']}s; "
            + (", ".join(key for key, passed in checks.items() if not passed) or "passed"),
            flush=True,
        )
        return row


def conversation(row):
    return ["学生：" + row["question"], "导师：" + row["answer"]]


def verify_saved_source(client, owner, other, turn, archived):
    for source in turn["evidence"]:
        url = f"/api/v1/tutor/turns/{turn['turn_id']}/citations/{source['citation_id']}"
        saved = checked(client.get(url, headers=owner))
        require(saved["archived"] is archived and saved["snippet"] == source["snippet"], "Historical quote changed")
        require(client.get(url, headers=other).status_code == 404, "Another account can read this citation")


def run(client, report):
    run_id = uuid4().hex[:12]
    author, student = account(client, "author-" + run_id), account(client, "learner-" + run_id)
    title = "雾桥默剧排演 " + run_id
    work = checked(client.post(AUTHOR, headers=author, json={"title": title, "subject": "戏剧"}), 201)
    url, public_url = f"{AUTHOR}/{work['id']}", f"{CATALOG}/{work['slug']}"
    primary = upload(client, author, "白桦组场记.txt", FIRST)
    other = upload(client, author, "松针组场记.txt", SECOND)
    draft = work["draft"]
    chapter = {
        "id": "rehearsal",
        "title": "排演记录",
        "body": "阅读两份原创场记，区分两组排演对定格的不同要求。",
        "points": [{"id": "timing", "name": "定格记录"}],
        "materials": [primary, other],
        "questions": [
            {
                "id": "q",
                "point_id": "timing",
                "stem": "白桦组的定格时间是哪一项？",
                "options": ["27秒", "31秒"],
                "answer": 0,
                "explanation": "请核对白桦组场记。",
            }
        ],
    }
    draft["chapters"] = [chapter]

    def save(revision):
        return checked(client.put(url, headers=author, json={"revision": revision, "draft": draft}))["revision"]

    def publish(revision):
        return checked(client.post(url + "/publish", headers=author, json={"revision": revision}))

    saved = save(work["revision"])
    require(
        client.get(public_url).status_code == 404 and client.get(url, headers=student).status_code == 404,
        "Private draft exposed",
    )
    first = publish(saved)
    course_id = first["course_id"]
    require(
        any(item["course_id"] == course_id for item in checked(client.get(CATALOG))["items"]),
        "Published course missing from catalog",
    )
    report.update({"course": title, "course_id": course_id, "slug": work["slug"]})
    materials = read_materials(client, public_url, 1, [FIRST, SECOND])
    a, b = (m["resource_id"] for m in materials)
    report["originals"] = {"v1": [FIRST, SECOND], "v2": [REVISED, SECOND], "v3": [FIRST, SECOND]}
    tutor = TutorCheck(client, course_id, report)
    owner_turn = tutor.ask(author, "v1_uploader_pinned", SOURCE_QUESTION, materials, {a: FIRST_FACTS}, pin=a)
    reader_turn = tutor.ask(
        student,
        "v1_student_paraphrase",
        "排演现场点到松针组，看到什么颜色的提示后该不动多久？",
        materials,
        {b: SECOND_FACTS},
    )
    unavailable = tutor.ask(
        student,
        "v1_unrecorded",
        "白桦组摄像机的曝光时间是多少毫秒？",
        materials,
        {},
        pin=a,
        absent=True,
        history=conversation(reader_turn),
    )
    same_unit = tutor.ask(
        student,
        "v1_unrecorded_same_unit",
        "白桦组的场记写完本场编号一共用时多少秒？",
        materials,
        {},
        pin=a,
        absent=True,
    )
    comparison = tutor.ask(
        student,
        "v1_compare_sources",
        "请按组名各写一行，比较白桦组和松针组的定格纸签颜色。",
        materials,
        {a: (r"琥珀",), b: (r"松绿",)},
        links=[("白桦", "琥珀", "松针", a), ("松针", "松绿", "白桦", b)],
    )
    grades = [exercise(client, student, course_id, 1)]

    updated = upload(client, author, "白桦组修订场记.txt", REVISED)
    chapter["materials"][0] = updated
    chapter["questions"][0]["answer"] = 1
    staged = save(first["revision"])
    read_materials(client, public_url, 1, [FIRST, SECOND])
    second = publish(staged)
    materials2 = read_materials(client, public_url, 2, [REVISED, SECOND])
    a2 = materials2[0]["resource_id"]
    require(
        a2 != a and client.get(materials[0]["download_url"]).status_code == 404, "Superseded upload still available"
    )
    invalid_reference = client.post(
        "/api/v1/tutor/ask",
        headers=student,
        json={
            "course_id": course_id,
            "resource_id": a,
            "question": "概括这份资料",
        },
    )
    require(invalid_reference.status_code == 404, "Tutor accepted a retired material")
    revised = tutor.ask(
        student,
        "v2_corrected",
        SOURCE_QUESTION,
        materials2,
        {a2: REVISED_FACTS},
        pin=a2,
        history=conversation(comparison),
    )
    grades.append(exercise(client, student, course_id, 0))
    verify_saved_source(client, author, student, owner_turn, archived=True)

    rolled = checked(
        client.post(url + "/rollback", headers=author, json={"revision": second["revision"], "version": 1})
    )
    require(
        rolled["course_id"] == course_id and rolled["versions"][0]["restored_from"] == 1,
        "Rollback lost version lineage",
    )
    restored = read_materials(client, public_url, 3, [FIRST, SECOND])
    require(
        restored[0]["resource_id"] == a and client.get(materials2[0]["download_url"]).status_code == 404,
        "Rollback left stale content",
    )
    final = tutor.ask(
        student, "v3_restored", SOURCE_QUESTION, restored, {a: FIRST_FACTS}, pin=a, history=conversation(revised)
    )
    grades.append(exercise(client, student, course_id, 1))
    history = checked(client.get("/api/v1/evaluations/history", headers=student))
    require(
        {r["evaluation_id"]: r["correct_count"] for r in history["items"]}
        == {r["evaluation_id"]: r["score"] for r in grades},
        "Earlier grading history changed",
    )
    for headers, rows in [
        (author, [owner_turn]),
        (student, [reader_turn, unavailable, same_unit, comparison, revised, final]),
    ]:
        history = checked(client.get("/api/v1/tutor/history", params={"course_id": course_id}, headers=headers))[
            "items"
        ]
        require(
            [(r["id"], r["result"]["answer"]) for r in history] == [(r["turn_id"], r["answer"]) for r in rows],
            "Conversation history changed or crossed accounts",
        )
    report["grades"] = grades
    verify_saved_source(client, author, student, owner_turn, archived=False)
    report["versions"] = [1, 2, 3]
    require(
        all(all(row["checks"].values()) for row in report["responses"]), "One or more response-quality checks failed"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_model_options(parser)
    parser.add_argument("--mysql-env", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = {"started_utc": datetime.now(UTC).isoformat(), "responses": [], "passed": False}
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
        report["passed"] = True
    except Exception as exc:
        # Unexpected library exceptions can contain credential-bearing URLs or SQL parameters.
        report["error"] = str(exc) if type(exc) in (RuntimeError, ValueError) else type(exc).__name__
        print("Publication acceptance failed:", report["error"], file=sys.stderr)
    finally:
        report["finished_utc"] = datetime.now(UTC).isoformat()
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    logging.getLogger("httpx").setLevel(logging.WARNING)
    raise SystemExit(main())
