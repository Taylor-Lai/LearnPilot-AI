import hashlib
import json

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from backend.app.models import AuthoredCourse, CourseResource, KnowledgePoint, PublicationItem, Question, ResourceChunk
from backend.app.services.assessment import prepare_question
from backend.app.services.course_materials import chunk_keywords, split_markdown


def exercise_content(question):
    kind = question.get("kind", "single_choice")
    stem = question["stem"].strip()
    if kind == "short_answer":
        return kind, stem, question["reference"].strip()
    if kind == "true_false":
        return kind, stem, "true" if question["answer"] == 0 else "false"
    # Author keys are explicit indices, independent of choice labels such as "A" or "B".
    choices = [" ".join(option.splitlines()).strip() for option in question["options"]]
    stem, _ = prepare_question(stem, choices, None)
    indices = sorted(question["correct_indices"]) if kind == "multiple_choice" else [question["answer"]]
    return kind, stem, ",".join(chr(65 + index) for index in indices)


class ReleaseProjection:
    """Copy changed content into the learning bank without rewriting student history."""

    def __init__(self, db: Session, workspace: AuthoredCourse, number: int):
        self.db = db
        self.course_id = workspace.course_id
        self.workspace_id = workspace.id
        self.slug = workspace.slug
        self.number = number
        items = db.scalars(select(PublicationItem).where(PublicationItem.workspace_id == workspace.id))
        self.existing = {(item.kind, item.item_key.casefold(), item.fingerprint): item for item in items}
        self.used = set()
        self.material_ids = {}
        self.point_ids = {}
        self.question_ids = {}

    def bind(self, kind, key, model, values):
        encoded = json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        fingerprint = hashlib.sha256(encoded).hexdigest()
        # The same editor key compares consistently on SQLite/Postgres and MySQL's default collation.
        key = key.casefold()
        identity = (kind, key, fingerprint)
        self.used.add(identity)
        previous = self.existing.get(identity)
        if previous:
            return previous.object_id

        row = model(course_id=self.course_id, **values)
        if isinstance(row, CourseResource):
            row.version = f"v{self.number}"
        self.db.add(row)
        self.db.flush([row])
        self.db.add(
            PublicationItem(
                workspace_id=self.workspace_id,
                kind=kind,
                item_key=key,
                fingerprint=fingerprint,
                object_id=row.id,
                active=True,
            )
        )
        if isinstance(row, CourseResource):
            self.db.execute(
                insert(ResourceChunk),
                [
                    dict(
                        course_id=self.course_id,
                        resource_id=row.id,
                        chunk_index=i,
                        content=chunk,
                        token_count=len(chunk),
                        keywords=chunk_keywords(chunk),
                    )
                    for i, chunk in enumerate(split_markdown(row.content), 1)
                ],
            )
        return row.id

    def resource(self, chapter, kind, key, title, content, filename=""):
        points = chapter["points"]
        return self.bind(
            kind,
            key,
            CourseResource,
            {
                "title": title.strip(),
                "content": content,
                "source": filename or title.strip(),
                "resource_type": "lecture" if kind == "chapter" else "document",
                "source_type": "authored_course",
                "knowledge_point_id": self.point_ids[points[0]["id"]],
                "resource_metadata": {
                    "catalog_slug": self.slug,
                    "chapter_id": chapter["id"],
                    "chapter_title": chapter["title"],
                    "knowledge_points": [point["name"].strip() for point in points],
                    "source_name": filename or chapter["title"].strip(),
                },
            },
        )

    def project(self, chapters):
        for chapter in chapters:
            for point in chapter["points"]:
                self.point_ids[point["id"]] = self.bind(
                    "point",
                    point["id"],
                    KnowledgePoint,
                    {
                        "name": point["name"].strip(),
                        "description": point["description"],
                    },
                )
            sections = [chapter["body"], *(f"{p['name']}\n{p['description']}" for p in chapter["points"])]
            chapter_text = "\n\n".join(section.strip() for section in sections if section.strip())
            self.resource(chapter, "chapter", chapter["id"], chapter["title"], chapter_text)
            for material in chapter["materials"]:
                self.material_ids[material["id"]] = self.resource(
                    chapter, "material", material["id"], material["title"], material["text"], material["filename"]
                )
            chapter_questions = []
            for question in chapter["questions"]:
                kind, stem, answer = exercise_content(question)
                question_id = self.bind(
                    "question",
                    question["id"],
                    Question,
                    {
                        "knowledge_point_id": self.point_ids[question["point_id"]],
                        "question_type": kind,
                        "stem": stem,
                        "answer": answer,
                        "explanation": question["explanation"],
                        "source": self.slug,
                    },
                )
                chapter_questions.append(question_id)
            self.question_ids[chapter["id"]] = chapter_questions
        resource_changes = {"published": [], "archived": []}
        for identity, item in self.existing.items():
            active = identity in self.used
            if item.active != active:
                item.active = active
                if item.kind in {"chapter", "material"}:
                    resource_changes["published" if active else "archived"].append(item.object_id)
        for status, ids in resource_changes.items():
            if ids:
                self.db.execute(update(CourseResource).where(CourseResource.id.in_(ids)).values(status=status))
        return {"materials": self.material_ids, "points": self.point_ids, "questions": self.question_ids}
