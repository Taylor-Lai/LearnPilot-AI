from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ItemKey = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,96}$")]
ShortTitle = Annotated[str, Field(max_length=128)]
Label = Annotated[str, Field(max_length=200)]
Description = Annotated[str, Field(max_length=10000)]
DocumentText = Annotated[str, Field(max_length=500_000)]


class AuthorInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def validate_text(cls, value):
        # PostgreSQL TEXT/JSON cannot persist a NUL, even when JSON-escaped in a request.
        fields = value if isinstance(value, list) else (value,)
        for field in fields:
            if isinstance(field, str) and "\x00" in field:
                raise ValueError("文本中不能包含空字符")
        return value


class Point(AuthorInput):
    id: ItemKey
    name: ShortTitle = ""
    description: Description = ""


class Material(AuthorInput):
    id: ItemKey
    title: Label = ""
    filename: str = Field(default="", max_length=255)
    text: DocumentText = ""


class Exercise(AuthorInput):
    id: ItemKey
    kind: Literal["single_choice", "multiple_choice", "true_false", "short_answer"] = "single_choice"
    point_id: str = Field(default="", max_length=96)
    stem: str = Field(default="", max_length=4000)
    options: list[Annotated[str, Field(max_length=900)]] = Field(default_factory=list, max_length=8)
    answer: int | None = Field(default=None, strict=True)
    correct_indices: list[Annotated[int, Field(strict=True)]] = Field(default_factory=list, max_length=8)
    reference: Description = ""
    explanation: Description = ""


class Chapter(AuthorInput):
    id: ItemKey
    title: Label = ""
    body: DocumentText = ""
    points: list[Point] = Field(default_factory=list, max_length=200)
    materials: list[Material] = Field(default_factory=list, max_length=100)
    questions: list[Exercise] = Field(default_factory=list, max_length=300)


class CourseCreate(AuthorInput):
    title: ShortTitle
    subject: str = Field(default="通识", max_length=64)
    description: Description = ""


class CourseDraft(CourseCreate):
    chapters: list[Chapter] = Field(default_factory=list, max_length=150)

    @model_validator(mode="after")
    def check_document_size(self):
        if len(self.model_dump_json().encode()) > 4 * 1024 * 1024:
            raise ValueError("每门课程的草稿最多可保存 4 MiB 文本")
        if sum(1 + len(c.points) + len(c.materials) + len(c.questions) for c in self.chapters) > 3000:
            raise ValueError("每门课程最多可保存 3000 项内容")
        return self


class RevisionInput(AuthorInput):
    revision: int = Field(ge=1, le=2_147_483_646)


class DraftSave(RevisionInput):
    draft: CourseDraft


class RollbackInput(RevisionInput):
    version: int = Field(ge=1, le=2_147_483_647)
