from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from backend.app.models import AuthoredCourse, Course, CourseResource, KnowledgePoint, Question, ResourceCenter
from backend.app.services.assessment import prepare_question

BACKEND_ROOT = Path(os.getenv("LEARNPILOT_BACKEND_ROOT", Path(__file__).resolve().parents[4])).resolve()
CATALOG_PATH = BACKEND_ROOT / "data" / "knowledge_base" / "ai_course_seed.json"


def load_ai_course_catalog() -> dict[str, Any]:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    validate_course_catalog(catalog)
    return catalog


def bundled_catalogs() -> list[dict[str, Any]]:
    """The flagship course is seeded first to preserve the order of older installations."""
    catalogs = [load_ai_course_catalog()]
    for path in sorted(CATALOG_PATH.parent.glob("*_seed.json")):
        if path != CATALOG_PATH:
            catalog = json.loads(path.read_text(encoding="utf-8"))
            validate_course_catalog(catalog)
            catalogs.append(catalog)
    for identifiers in ([item["slug"] for item in catalogs], [item["course"]["name"] for item in catalogs]):
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Bundled courses must use unique names and slugs")
    return catalogs


def validate_course_catalog(catalog: dict[str, Any]) -> None:
    provenance = catalog.get("content_provenance") or {}
    if not provenance.get("author") or not provenance.get("license") or not provenance.get("references"):
        raise ValueError("AI course catalog must declare authorship and reference provenance")
    chapters = catalog.get("chapters") or []
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", catalog.get("slug", "")) or not catalog.get("subject"):
        raise ValueError("Bundled courses need a stable URL slug and a subject")
    if not chapters or len({ch["id"] for ch in chapters}) != len(chapters):
        raise ValueError("A course needs chapters with unique IDs")
    points = [point for chapter in chapters for point in chapter.get("knowledge_points") or []]
    if any(not chapter.get("knowledge_points") for chapter in chapters):
        raise ValueError("A published chapter needs knowledge points")
    names = [str(point.get("name") or "").strip() for point in points]
    if not all(names) or len(names) != len(set(names)):
        raise ValueError("knowledge point names must be present and unique")
    known: set[str] = set()
    for point in points:
        prerequisites = [str(item) for item in point.get("prerequisites") or []]
        unknown = set(prerequisites) - known
        if unknown:
            raise ValueError(f"prerequisites must precede {point['name']}: {sorted(unknown)}")
        known.add(str(point["name"]))
    seen: set[str] = set()
    for chapter in chapters:
        point_names = {point["name"] for point in chapter["knowledge_points"]}
        for question in chapter["questions"]:
            stem = question["stem"].strip()
            if not stem or stem in seen or question["knowledge_point"] not in point_names:
                raise ValueError(f"Invalid or duplicate question in {chapter['id']}: {stem}")
            seen.add(stem)
            if question["type"] == "single_choice":
                options = question.get("options") or []
                answer = question["answer"]
                if not isinstance(options, list) or not 2 <= len(options) <= 26:
                    raise ValueError(f"Expected between two and 26 choices: {stem}")
                if not all(isinstance(item, str) and item.strip() for item in options):
                    raise ValueError(f"Expected a nonempty label for each choice: {stem}")
                valid_answers = {chr(65 + index) for index in range(len(options))}
                if len({option.strip() for option in options}) != len(options) or answer not in valid_answers:
                    raise ValueError(f"Invalid choice or answer key: {stem}")


@lru_cache(maxsize=1)
def prerequisites_by_course() -> dict[str, dict[str, list[str]]]:
    return {
        catalog["course"]["name"]: {
            point["name"]: list(point.get("prerequisites") or [])
            for chapter in catalog["chapters"]
            for point in chapter["knowledge_points"]
        }
        for catalog in bundled_catalogs()
    }


def ai_prerequisites() -> dict[str, list[str]]:
    return prerequisites_by_course()["人工智能"]


def seed_bundled_courses(session: Session) -> dict[str, dict[str, int]]:
    return {catalog["slug"]: seed_course(session, catalog) for catalog in bundled_catalogs()}


def seed_ai_course(session: Session) -> dict[str, int]:
    return seed_course(session, load_ai_course_catalog())


def seed_course(session: Session, catalog: dict[str, Any]) -> dict[str, int]:
    source = "ai_course_catalog:v1" if catalog["slug"] == "ai-foundations" else "course_catalog:" + catalog["slug"]
    course_data = catalog["course"]
    session.flush()
    authored = session.query(AuthoredCourse.id).filter(AuthoredCourse.course_id == Course.id).exists()
    course = session.query(Course).filter(Course.name == course_data["name"], ~authored).first()
    if course is None:
        course = Course(name=course_data["name"])
        session.add(course)
        session.flush()
    course.description = course_data["description"]

    points_by_name: dict[str, KnowledgePoint] = {}
    resource_count = 0
    question_count = 0
    for chapter in catalog["chapters"]:
        for point_data in chapter["knowledge_points"]:
            point = (
                session.query(KnowledgePoint)
                .filter(KnowledgePoint.course_id == course.id, KnowledgePoint.name == point_data["name"])
                .first()
            )
            if point is None:
                point = KnowledgePoint(course_id=course.id, name=point_data["name"])
                session.add(point)
                session.flush()
            point.description = point_data["description"]
            point.difficulty = point_data["difficulty"]
            prerequisites = point_data.get("prerequisites") or []
            point.parent_id = points_by_name[prerequisites[0]].id if prerequisites else None
            points_by_name[point.name] = point

        chapter_point_names = [item["name"] for item in chapter["knowledge_points"]]
        chapter_content = _chapter_markdown(course_data, chapter)
        source_metadata = {
            "catalog_slug": catalog["slug"],
            "content_author": catalog["content_provenance"]["author"],
            "content_license": catalog["content_provenance"]["license"],
            "references": catalog["content_provenance"]["references"],
        }
        resource_count += _upsert_course_resource(
            session,
            course.id,
            points_by_name[chapter_point_names[-1]].id,
            f"第{chapter['order']}章 {chapter['title']}课程讲义",
            "lecture",
            chapter_content,
            source,
            {
                "chapter_id": chapter["id"],
                "hours": chapter["hours"],
                "knowledge_points": chapter_point_names,
                **source_metadata,
            },
        )
        resource_count += _upsert_course_resource(
            session,
            course.id,
            points_by_name[chapter_point_names[-1]].id,
            f"第{chapter['order']}章 {chapter['title']}实验任务书",
            "lab",
            _lab_markdown(chapter, catalog["slug"]),
            source,
            {"chapter_id": chapter["id"], "knowledge_points": chapter_point_names, **source_metadata},
        )
        _upsert_resource_center(session, course.name, chapter, chapter_content, chapter_point_names[-1], source_metadata["content_author"])

        for question_data in chapter.get("questions") or []:
            stem, answer = prepare_question(question_data["stem"], question_data.get("options"), question_data["answer"])
            exists = (
                session.query(Question.id)
                .filter(Question.course_id == course.id, Question.stem == stem)
                .first()
            )
            if exists:
                continue
            point = points_by_name.get(question_data.get("knowledge_point"))
            session.add(
                Question(
                    course_id=course.id,
                    knowledge_point_id=point.id if point else None,
                    question_type=question_data["type"],
                    stem=stem,
                    answer=answer,
                    explanation=question_data["explanation"],
                    difficulty=float(question_data["difficulty"]),
                    source=source,
                )
            )
            question_count += 1

    return {
        "course_id": course.id,
        "chapters": len(catalog["chapters"]),
        "knowledge_points": len(points_by_name),
        "resources_written": resource_count,
        "questions_created": question_count,
    }


def _upsert_course_resource(
    session: Session,
    course_id: int,
    point_id: int,
    title: str,
    resource_type: str,
    content: str,
    source: str,
    metadata: dict[str, Any],
) -> int:
    resource = session.query(CourseResource).filter_by(course_id=course_id, title=title).first()
    created = resource is None
    if resource is None:
        resource = CourseResource(course_id=course_id, knowledge_point_id=point_id, title=title)
        session.add(resource)
    resource.course_id = course_id
    resource.knowledge_point_id = point_id
    resource.resource_type = resource_type
    resource.content = content
    resource.source = source
    resource.source_type = "catalog"
    resource.status = "published"
    resource.version = "v1"
    resource.resource_metadata = metadata
    return int(created)


def _upsert_resource_center(
    session: Session,
    course_name: str,
    chapter: dict[str, Any],
    content: str,
    knowledge_point: str,
    author: str,
) -> None:
    title = f"{course_name}·第{chapter['order']}章 {chapter['title']}"
    item = session.query(ResourceCenter).filter(ResourceCenter.title == title).first()
    if item is None:
        item = ResourceCenter(title=title, resource_type="document")
        session.add(item)
    item.description = "；".join(chapter["objectives"])
    item.category = course_name + "课程"
    item.content = content
    item.author = author
    item.status = "published"
    item.open_type = "content"
    item.knowledge_point = knowledge_point
    item.tags = course_name + "," + ",".join(point["name"] for point in chapter["knowledge_points"])
    item.difficulty = "进阶" if any(point["difficulty"] == "hard" for point in chapter["knowledge_points"]) else "基础"
    item.summary = f"第{chapter['order']}章课程讲义、知识点和实验任务。"


def _chapter_markdown(course: dict[str, Any], chapter: dict[str, Any]) -> str:
    objectives = "\n".join(f"- {item}" for item in chapter["objectives"])
    points = "\n\n".join(
        f"### {item['name']}\n\n{item['description']}\n\n"
        f"先修知识：{'、'.join(item.get('prerequisites') or ['无'])}；难度：{item['difficulty']}。"
        for item in chapter["knowledge_points"]
    )
    outcomes = "\n".join(f"- {item}" for item in course["learning_outcomes"])
    return (
        f"# 第{chapter['order']}章 {chapter['title']}\n\n"
        f"课程：{course['name']}｜建议学时：{chapter['hours']} 学时\n\n"
        f"## 本章目标\n\n{objectives}\n\n"
        f"## 知识点\n\n{points}\n\n"
        f"## 实验与迁移任务\n\n{chapter['lab']}\n\n"
        f"## 课程总目标对齐\n\n{outcomes}\n"
    )


def _lab_markdown(chapter: dict[str, Any], slug: str) -> str:
    if slug != "ai-foundations":
        return (
            f"# {chapter['title']}实践任务\n\n{chapter['lab']}\n\n"
            "## 提交内容\n\n写出结论，展示推理或计算步骤，并标明支持结论的材料及其局限。\n"
        )
    return (
        f"# {chapter['title']}实验任务书\n\n"
        f"## 实验目标\n\n{chapter['lab']}\n\n"
        "## 提交物\n\n"
        "1. 可运行代码或可验证过程记录。\n"
        "2. 输入数据、参数配置和运行环境说明。\n"
        "3. 结果截图或指标表。\n"
        "4. 误差分析、风险说明和改进建议。\n\n"
        "## 评价标准\n\n正确性 40%，过程可解释性 25%，实验复现性 20%，反思与改进 15%。\n"
    )
