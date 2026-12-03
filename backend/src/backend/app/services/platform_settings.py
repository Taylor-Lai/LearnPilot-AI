"""Public platform preferences and request-time feature gates."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from sqlalchemy.dialects import mysql, postgresql, sqlite
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.models import PlatformSetting


class PlatformPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    siteName: str = Field(default="汇知灵创", min_length=1, max_length=80)
    notice: str = Field(default="", max_length=1000)
    allowRegister: StrictBool = True
    multiAgentEnabled: StrictBool = True
    learningPathEnabled: StrictBool = True
    profileBuilderEnabled: StrictBool = True
    resourceRecommendEnabled: StrictBool = True
    aiTutorEnabled: StrictBool = True


def public_preferences(row: PlatformSetting | None) -> dict:
    result = PlatformPreferences().model_dump()
    stored = row.settings_json if row is not None else None
    if not isinstance(stored, dict):
        return result
    # Former clients could save arbitrary JSON. Never publish unknown keys or malformed values.
    for key in result.keys() & stored.keys():
        try:
            result[key] = getattr(PlatformPreferences.model_validate({key: stored[key]}), key)
        except ValidationError:
            continue
    return result


def deployment_info() -> dict:
    settings = get_settings()
    return {
        "llmProvider": "qwen" if settings.learnpilot_llm_provider.lower() == "qwen" else "spark",
        "llmMode": settings.learnpilot_llm_mode,
        "mlServiceEnabled": settings.use_ml_service,
        "producerAsyncEnabled": settings.producer_async_enabled,
        "videoRenderEnabled": settings.video_render_enabled,
    }


def save_preferences(db: Session, payload: PlatformPreferences) -> dict:
    # Acquire the singleton before reading its JSON. Concurrent partial saves retain unrelated fields.
    dialect = db.get_bind().dialect.name
    if dialect == "mysql":
        stmt = mysql.insert(PlatformSetting).values(id=1, settings_json={})
        db.execute(stmt.on_duplicate_key_update(id=stmt.inserted.id))
    else:
        insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
        db.execute(insert(PlatformSetting).values(id=1, settings_json={}).on_conflict_do_nothing(index_elements=["id"]))
    row = db.query(PlatformSetting).filter_by(id=1).with_for_update().one()
    stored = row.settings_json if isinstance(row.settings_json, dict) else {}
    row.settings_json = {**stored, **payload.model_dump(exclude_unset=True)}
    db.commit()
    return public_preferences(row)


FEATURE_LABELS = {
    "allowRegister": "新账户注册",
    "multiAgentEnabled": "资源生成",
    "learningPathEnabled": "学习路径规划",
    "profileBuilderEnabled": "学习画像构建",
    "resourceRecommendEnabled": "路径资源推荐",
    "aiTutorEnabled": "导师答疑",
}


def require_features(*names: str) -> Callable:
    def check(db: Annotated[Session, Depends(get_db)]) -> None:
        preferences = public_preferences(db.get(PlatformSetting, 1))
        for name in names:
            if not preferences[name]:
                raise HTTPException(status_code=403, detail=f"管理员已暂停{FEATURE_LABELS[name]}。")

    return check
