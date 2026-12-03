"""Author-owned workspaces, immutable releases and versioned learning records."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base, utc_timestamp
from backend.app.models.entities import TimestampMixin


class AuthoredCourse(TimestampMixin, Base):
    __tablename__ = "authored_course"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("course.id"), unique=True)
    title: Mapped[str] = mapped_column(String(128))
    subject: Mapped[str] = mapped_column(String(64))
    draft: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(default=1)
    current_version: Mapped[int | None]


class CoursePublication(Base):
    __tablename__ = "course_publication"
    __table_args__ = (UniqueConstraint("workspace_id", "number", name="uq_publication_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("authored_course.id"))
    number: Mapped[int]
    restored_from: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_timestamp)
    snapshot: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[dict] = mapped_column(JSON)
    bindings: Mapped[dict] = mapped_column(JSON)


class PublicationItem(Base):
    """Keep unchanged bank IDs across releases, including reactivation on rollback."""

    __tablename__ = "publication_item"
    __table_args__ = (
        UniqueConstraint("workspace_id", "kind", "item_key", "fingerprint", name="uq_publication_item"),
        Index("ix_publication_item_visibility", "kind", "object_id", "active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("authored_course.id"))
    kind: Mapped[str] = mapped_column(String(16))
    item_key: Mapped[str] = mapped_column(String(96))
    fingerprint: Mapped[str] = mapped_column(String(64))
    object_id: Mapped[int]
    active: Mapped[bool] = mapped_column(Boolean, default=True)
