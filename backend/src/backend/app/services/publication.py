from datetime import UTC

from fastapi import HTTPException
from sqlalchemy import and_, select, update
from sqlalchemy.orm import Session

from backend.app.models import AuthoredCourse, Course, CoursePublication, Question
from backend.app.models.course_upload import CourseUpload
from backend.app.services.publication_projection import ReleaseProjection
from backend.app.services.publication_visibility import current_questions


def owned_course(db: Session, course_id: int, owner_id: int) -> AuthoredCourse:
    course = db.scalar(
        select(AuthoredCourse).filter_by(id=course_id, owner_id=owner_id).execution_options(populate_existing=True)
    )
    if course is None:
        raise HTTPException(404, "创作课程不存在")
    return course


def lock_revision(db: Session, course_id: int, owner_id: int, revision: int) -> AuthoredCourse:
    # The compare-and-swap obtains the write lock before reading the draft or updating any student records.
    result = db.execute(
        update(AuthoredCourse)
        .filter_by(id=course_id, owner_id=owner_id, revision=revision)
        .values(revision=revision + 1)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        owned_course(db, course_id, owner_id)
        raise HTTPException(409, "课程已被更新，请重新加载草稿")
    return owned_course(db, course_id, owner_id)


def version_snapshot(db, workspace_id, number):
    row = db.scalar(select(CoursePublication).filter_by(workspace_id=workspace_id, number=number))
    if row is None:
        raise HTTPException(404, "发布版本不存在")
    return row


def author_summary(course):
    return {
        "id": course.id,
        "slug": course.slug,
        "title": course.title,
        "subject": course.subject,
        "course_id": course.course_id,
        "revision": course.revision,
        "current_version": course.current_version,
        "updated_at": course.updated_at.replace(tzinfo=UTC),
    }


def version_meta(number, created_at, restored_from):
    return {"number": number, "created_at": created_at.replace(tzinfo=UTC), "restored_from": restored_from}


def author_detail(db, course):
    versions = db.execute(
        select(CoursePublication.number, CoursePublication.created_at, CoursePublication.restored_from)
        .where(CoursePublication.workspace_id == course.id, CoursePublication.number <= (course.current_version or 0))
        .order_by(CoursePublication.number.desc())
    )
    published_snapshot = None
    if course.current_version:
        published_snapshot = db.scalar(
            select(CoursePublication.snapshot).filter_by(workspace_id=course.id, number=course.current_version)
        )
    return {
        **author_summary(course),
        "draft": course.draft,
        "versions": [version_meta(*row) for row in versions],
        "has_unpublished_changes": course.draft != published_snapshot,
    }


def validate_release(draft):
    def require(value, message):
        if not value:
            raise HTTPException(422, message)

    require(draft["title"].strip() and draft["subject"].strip(), "发布前请填写课程标题与学科")
    chapters = draft["chapters"]
    require(chapters, "发布前请至少添加一章")
    require(any(c["questions"] for c in chapters), "发布前请至少添加一道练习")
    kinds = {"章节": chapters}
    for field, label in (("points", "知识点"), ("materials", "资料"), ("questions", "练习")):
        kinds[label] = [item for chapter in chapters for item in chapter[field]]
    for label, rows in kinds.items():
        require(len({row["id"].casefold() for row in rows}) == len(rows), f"{label}标识重复，请重新添加重复项")
    for order, chapter in enumerate(chapters, 1):
        title = chapter["title"].strip()
        require(title, f"第 {order} 章缺少标题")
        require(chapter["body"].strip() or chapter["materials"], f"「{title}」需要正文或资料")
        points = chapter["points"]
        require(points and all(p["name"].strip() for p in points), f"「{title}」需要填写知识点名称")
        point_ids = {p["id"] for p in points}
        for m in chapter["materials"]:
            require(
                all(m[k].strip() for k in ("title", "filename", "text")), f"「{title}」的资料缺少标题、文件名或正文"
            )
        for i, q in enumerate(chapter["questions"], 1):
            prefix = f"「{title}」练习 {i}"
            require(q["stem"].strip() and q["point_id"] in point_ids, prefix + " 需要题干和本章知识点")
            kind = q.get("kind", "single_choice")
            if kind == "short_answer":
                require(q["reference"].strip(), prefix + " 需要简答参考要点")
                continue
            if kind == "true_false":
                require(q["answer"] in (0, 1), prefix + " 需要指定正确或错误")
                continue
            options = [" ".join(s.splitlines()).strip() for s in q["options"]]
            require(
                len(options) >= 2 and all(options) and len(set(options)) == len(options),
                prefix + " 需要至少两个不同的有效选项",
            )
            indices = q["correct_indices"] if kind == "multiple_choice" else [q["answer"]]
            if kind == "multiple_choice":
                require(len(indices) >= 2 and len(indices) == len(set(indices)), prefix + " 至少需要两个不同的正确选项")
            require(all(i is not None and 0 <= i < len(options) for i in indices), prefix + " 需要指定有效的正确答案")


def exercise_counts(chapter):
    questions = chapter["questions"]
    references = sum(q.get("kind") == "short_answer" for q in questions)
    return {"graded_question_count": len(questions) - references, "reference_question_count": references}


def catalog_summary(workspace, draft, number):
    chapters = [
        {
            "id": chapter["id"],
            "order": i,
            "title": chapter["title"].strip(),
            "points": [{"anchor": p["id"], "name": p["name"].strip()} for p in chapter["points"]],
            **exercise_counts(chapter),
        }
        for i, chapter in enumerate(draft["chapters"], 1)
    ]
    return {
        "slug": workspace.slug,
        "subject": draft["subject"].strip(),
        "course_id": workspace.course_id,
        "version": number,
        "chapter_count": len(chapters),
        "graded_question_count": sum(ch["graded_question_count"] for ch in chapters),
        "reference_question_count": sum(ch["reference_question_count"] for ch in chapters),
        "course": {
            "name": draft["title"].strip(),
            "description": draft["description"],
            "code": "",
            "credits": None,
            "total_hours": None,
            "audience": "",
            "learning_outcomes": [],
        },
        "chapters": chapters,
    }


def release(db: Session, workspace: AuthoredCourse, restored_from: int | None = None):
    draft = workspace.draft
    if restored_from is not None:
        if workspace.current_version == restored_from:
            raise HTTPException(409, "该版本已经发布")
        draft = version_snapshot(db, workspace.id, restored_from).snapshot
    else:
        validate_release(draft)
        if (
            workspace.current_version
            and draft == version_snapshot(db, workspace.id, workspace.current_version).snapshot
        ):
            raise HTTPException(409, "当前草稿已发布，请先编辑课程")
    course = db.get(Course, workspace.course_id) if workspace.course_id else Course()
    course.name = draft["title"].strip()
    course.description = draft["description"]
    db.add(course)
    db.flush()
    workspace.course_id = course.id
    number = (workspace.current_version or 0) + 1
    bindings = ReleaseProjection(db, workspace, number).project(draft["chapters"])
    db.add(
        CoursePublication(
            workspace_id=workspace.id,
            number=number,
            restored_from=restored_from,
            snapshot=draft,
            summary=catalog_summary(workspace, draft, number),
            bindings=bindings,
        )
    )
    workspace.current_version = number
    workspace.draft = draft
    workspace.title, workspace.subject = draft["title"], draft["subject"]


CURRENT_RELEASE = and_(
    CoursePublication.workspace_id == AuthoredCourse.id,
    CoursePublication.number == AuthoredCourse.current_version,
)


def published_catalog(db):
    return list(
        db.scalars(
            select(CoursePublication.summary)
            .join(AuthoredCourse, CURRENT_RELEASE)
            .order_by(CoursePublication.created_at.desc(), CoursePublication.id.desc())
        )
    )


def published_material_owner(db, slug, material_id):
    row = db.execute(
        select(AuthoredCourse.owner_id, CoursePublication.bindings)
        .join(CoursePublication, CURRENT_RELEASE)
        .where(AuthoredCourse.slug == slug)
    ).first()
    return row.owner_id if row and material_id in row.bindings["materials"] else None


def chapter_questions(db, course_id, chapter_id):
    row = db.execute(
        select(CoursePublication.bindings, CoursePublication.summary)
        .join(AuthoredCourse, CURRENT_RELEASE)
        .where(AuthoredCourse.course_id == course_id)
    ).first()
    if row is None:
        return None
    if "questions" in row.bindings:
        return row.bindings["questions"].get(chapter_id)
    # A previously published snapshot may predate per-chapter question bindings.
    chapter = next((ch for ch in row.summary["chapters"] if ch["id"] == chapter_id), None)
    if chapter is None:
        return None
    point_ids = [row.bindings["points"][point["anchor"]] for point in chapter["points"]]
    return list(
        db.scalars(
            select(Question.id).where(
                Question.course_id == course_id,
                Question.knowledge_point_id.in_(point_ids),
                current_questions(),
            )
        )
    )


def public_detail(db, slug):
    row = db.execute(
        select(CoursePublication, AuthoredCourse.owner_id)
        .join(AuthoredCourse, CURRENT_RELEASE)
        .where(AuthoredCourse.slug == slug)
    ).first()
    if row is None:
        raise HTTPException(404, "公开课程不存在")
    publication, owner_id = row
    bindings = publication.bindings
    uploads = set(
        db.scalars(
            select(CourseUpload.id).where(
                CourseUpload.owner_id == owner_id,
                CourseUpload.id.in_(bindings["materials"]),
            )
        )
    )
    chapters = []
    for i, ch in enumerate(publication.snapshot["chapters"], 1):
        materials = []
        for item in ch["materials"]:
            key = item["id"]
            material = {**item, "resource_id": bindings["materials"][key]}
            if key in uploads:
                material["download_url"] = f"/api/catalog/courses/{slug}/materials/{key}/download"
            materials.append(material)
        chapters.append(
            {
                "id": ch["id"],
                "order": i,
                "title": ch["title"].strip(),
                "body": ch["body"],
                "hours": None,
                "objectives": [],
                "lab": "",
                "materials": materials,
                **exercise_counts(ch),
                "points": [
                    {
                        **p,
                        "anchor": p["id"],
                        "knowledge_point_id": bindings["points"][p["id"]],
                        "difficulty": "medium",
                        "prerequisites": [],
                    }
                    for p in ch["points"]
                ],
            }
        )
    return {**publication.summary, "chapters": chapters}
