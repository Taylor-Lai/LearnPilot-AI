from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from backend.app.core.database import get_db
from backend.app.core.security import get_current_user
from backend.app.models import AuthoredCourse, User
from backend.app.schemas.publication import CourseCreate, CourseDraft, DraftSave, RevisionInput, RollbackInput
from backend.app.services import publication

router = APIRouter(tags=["course publication"])
Database = Annotated[Session, Depends(get_db)]
Author = Annotated[User, Depends(get_current_user)]
AUTHOR = "/api/author/courses"
CATALOG = "/api/catalog/courses"


def commit_detail(db, course):
    db.flush()
    detail = publication.author_detail(db, course)
    db.commit()
    return detail


@router.get(AUTHOR)
def list_courses(db: Database, user: Author):
    courses = db.scalars(
        select(AuthoredCourse)
        .options(defer(AuthoredCourse.draft))
        .where(AuthoredCourse.owner_id == user.id)
        .order_by(AuthoredCourse.updated_at.desc(), AuthoredCourse.id.desc())
    )
    return {"items": [publication.author_summary(course) for course in courses]}


@router.post(AUTHOR, status_code=201)
def create_course(payload: CourseCreate, db: Database, user: Author):
    if not payload.title.strip():
        raise HTTPException(422, "请填写课程标题")
    draft = CourseDraft(**payload.model_dump()).model_dump()
    course = AuthoredCourse(
        owner_id=user.id, slug=f"course-{uuid4().hex}", title=draft["title"], subject=draft["subject"], draft=draft
    )
    db.add(course)
    return commit_detail(db, course)


@router.get(AUTHOR + "/{course_id}")
def get_course(course_id: int, db: Database, user: Author):
    return publication.author_detail(db, publication.owned_course(db, course_id, user.id))


@router.put(AUTHOR + "/{course_id}")
def save_draft(course_id: int, payload: DraftSave, db: Database, user: Author):
    course = publication.lock_revision(db, course_id, user.id, payload.revision)
    course.draft = payload.draft.model_dump()
    course.title, course.subject = payload.draft.title, payload.draft.subject
    return commit_detail(db, course)


@router.post(AUTHOR + "/{course_id}/publish")
def publish(course_id: int, payload: RevisionInput, db: Database, user: Author):
    course = publication.lock_revision(db, course_id, user.id, payload.revision)
    publication.release(db, course)
    return commit_detail(db, course)


@router.post(AUTHOR + "/{course_id}/rollback")
def rollback(course_id: int, payload: RollbackInput, db: Database, user: Author):
    course = publication.lock_revision(db, course_id, user.id, payload.revision)
    publication.release(db, course, restored_from=payload.version)
    return commit_detail(db, course)


@router.get(AUTHOR + "/{course_id}/versions/{number}")
def get_snapshot(course_id: int, number: int, db: Database, user: Author):
    course = publication.owned_course(db, course_id, user.id)
    version = publication.version_snapshot(db, course.id, number)
    return {
        **publication.version_meta(version.number, version.created_at, version.restored_from),
        "draft": version.snapshot,
    }


@router.get(CATALOG)
def catalog(db: Database):
    return {"items": publication.published_catalog(db)}


@router.get(CATALOG + "/{slug}")
def get_public_course(slug: str, db: Database):
    return publication.public_detail(db, slug)
