from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func
from sqlalchemy.dialects import mysql, postgresql, sqlite
from sqlalchemy.orm import Session

from backend.app.api.path import PathGenerateRequest, generate_path
from backend.app.api.profile import latest_profile, profile_payload, require_own_account, upsert_profile
from backend.app.api.profile_builder import _build_profile, _extract_weak_points
from backend.app.core.database import get_db
from backend.app.core.security import get_current_user, optional_user
from backend.app.models import (
    EvaluationResult,
    KnowledgePoint,
    LearningPath,
    LearningPathNode,
    MLProfileAnswer,
    Question,
    StudentAnswer,
    User,
)
from backend.app.services.platform_settings import require_features

router = APIRouter(prefix="/api/ml", tags=["ml"])


QUESTIONS = [
    {
        "id": "major_grade_course",
        "question_id": "major_grade_course",
        "question": "请简单介绍你的专业、年级和当前正在学习的课程。",
        "type": "text",
        "required": True,
        "field": "basic_info",
    },
    {
        "id": "goal",
        "question_id": "goal",
        "question": "你这次学习最希望达成什么目标？",
        "type": "textarea",
        "required": True,
        "field": "goal",
    },
    {
        "id": "weak_points",
        "question_id": "weak_points",
        "question": "目前哪些知识点最薄弱或最容易卡住？",
        "type": "tags",
        "required": True,
        "field": "weak_points",
    },
    {
        "id": "preference",
        "question_id": "preference",
        "question": "你更喜欢哪种学习资源形式？",
        "type": "select",
        "options": ["讲义", "视频", "练习题", "代码案例", "混合资源"],
        "required": False,
        "field": "preference",
    },
    {
        "id": "cognitive_style",
        "question_id": "cognitive_style",
        "question": "你更习惯哪种学习方式？",
        "type": "select",
        "options": ["循序渐进型", "案例驱动型", "实践优先型", "图解理解型"],
        "required": False,
        "field": "cognitive_style",
    },
    {
        "id": "knowledge_level",
        "question_id": "knowledge_level",
        "question": "你认为自己当前基础水平如何？",
        "type": "select",
        "options": ["beginner", "foundation", "intermediate", "advanced"],
        "required": False,
        "field": "knowledge_level",
    },
]

QUESTION_INDEX = {
    "major_grade_course": 0,
    "basic_info": 0,
    "major": 0,
    "grade": 0,
    "course": 0,
    "goal": 1,
    "weak_points": 2,
    "weakness": 2,
    "preference": 3,
    "style": 4,
    "cognitive_style": 4,
    "foundation": 5,
    "knowledge_level": 5,
}


class AnswerItem(BaseModel):
    question_id: str = ""
    question: str = ""
    answer: str = ""

    model_config = ConfigDict(extra="allow")


class MLProfileAnswerRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=64)
    userId: int | None = None
    question_id: str = Field(min_length=1, max_length=128)
    question: str = ""
    answer: str = ""
    answers: list[AnswerItem] = Field(default_factory=list)

    model_config = ConfigDict(extra="allow")


class MLProfileGenerateRequest(BaseModel):
    userId: int | None = None
    session_id: str | None = Field(default=None, max_length=64)
    answers: list[AnswerItem] = Field(default_factory=list)

    model_config = ConfigDict(extra="allow")


class MLLearningPathRequest(BaseModel):
    course_id: int | None = Field(default=None, gt=0)
    userId: int | None = None
    profile: dict = Field(default_factory=dict)

    model_config = ConfigDict(extra="allow")


def _save_answers(db: Session, session_id: str, user_id: int, answers: list[AnswerItem]) -> None:
    dialect = db.get_bind().dialect.name
    for item in answers:
        question_id = item.question_id.strip()
        if not question_id or not item.answer.strip():
            continue
        values = dict(
            user_id=user_id,
            session_id=session_id,
            question_id=question_id,
            question=item.question,
            answer=item.answer.strip(),
        )
        # Native upsert serializes answers to the same question, including concurrent retries.
        if dialect == "mysql":
            stmt = mysql.insert(MLProfileAnswer).values(**values)
            stmt = stmt.on_duplicate_key_update(question=stmt.inserted.question, answer=stmt.inserted.answer)
        else:
            insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
            stmt = insert(MLProfileAnswer).values(**values)
            stmt = stmt.on_conflict_do_update(
                index_elements=["user_id", "session_id", "question_id"],
                set_={"question": stmt.excluded.question, "answer": stmt.excluded.answer},
            )
        db.execute(stmt)


def _answers_for_builder(answers: list[AnswerItem]) -> list[str]:
    ordered = [""] * 6
    for item in answers:
        index = QUESTION_INDEX.get(item.question_id)
        if index is not None and item.answer.strip():
            ordered[index] = item.answer.strip()
    return ordered


def _split_weak_points(answer: str) -> list[str]:
    parts = re.split(r"\s*(?:、|，|,|；|;|和|与|及|以及)\s*", answer.strip())
    result = []
    for part in parts:
        item = part.strip(" \t\r\n。.!！?？")
        if item and item not in result:
            result.append(item)
    return result


def _normalize_cognitive_style(answer: str) -> str:
    if "循序渐进" in answer:
        return "循序渐进型"
    if "案例" in answer:
        return "案例驱动型"
    if "实践" in answer or "实操" in answer or "代码" in answer:
        return "实践优先型"
    if "图解" in answer or "可视化" in answer:
        return "图解理解型"
    return answer.strip()


def _knowledge_level_from_foundation(answer: str) -> str:
    normalized = answer.strip().lower()
    if any(keyword in normalized for keyword in ("advanced", "高级", "熟练", "精通")):
        return "advanced"
    if any(keyword in normalized for keyword in ("intermediate", "中级", "进阶")):
        return "intermediate"
    if any(keyword in normalized for keyword in ("beginner", "入门", "初学", "新手", "零基础")):
        return "beginner"
    if any(keyword in normalized for keyword in ("foundation", "基础弱", "比较弱", "基础阶段")):
        return "foundation"
    if any(keyword in normalized for keyword in ("basic", "具备", "基础", "学过", "了解")):
        return "foundation"
    return "beginner"


def _learning_stage_from_level(level: str) -> str:
    return {
        "beginner": "foundation",
        "foundation": "practice",
        "intermediate": "integration",
        "advanced": "project",
    }.get(level, "foundation")


def _preference_items(answer: str) -> list[str]:
    aliases = ("视频", "文字", "讲义", "案例", "项目", "刷题", "练习题", "老师讲解", "代码")
    result = [item for item in aliases if item in answer]
    if result:
        return result
    return _split_weak_points(answer)


def _dashboard(db: Session, user_id: int | None, profile: dict) -> dict:
    knowledge, engagement = [], []
    progress = None
    feedback = ""
    if user_id is not None:
        correct_count = func.sum(case((StudentAnswer.correct.is_(True), 1), else_=0))
        scores = (
            db.query(KnowledgePoint.id, KnowledgePoint.name, func.count(StudentAnswer.id), correct_count)
            .select_from(StudentAnswer)
            .join(Question, Question.id == StudentAnswer.question_id)
            .join(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
            .filter(StudentAnswer.user_id == user_id, StudentAnswer.correct.is_not(None))
            .group_by(KnowledgePoint.id, KnowledgePoint.name)
            .order_by(KnowledgePoint.id)
        )
        knowledge = [
            {"name": name, "value": round(100 * correct / total), "attempts": total}
            for _, name, total, correct in scores
        ]
        path = (
            db.query(LearningPath)
            .filter(LearningPath.user_id == user_id, LearningPath.status != "deleted")
            .order_by(LearningPath.id.desc())
            .first()
        )
        if path:
            nodes = db.query(LearningPathNode.status).filter(LearningPathNode.path_id == path.id).all()
            if nodes:
                progress = round(100 * sum(node.status == "completed" for node in nodes) / len(nodes))
        since = datetime.now(UTC).date() - timedelta(days=6)
        day = func.date(StudentAnswer.created_at)
        activity = (
            db.query(day, func.count(StudentAnswer.id))
            .filter(
                StudentAnswer.user_id == user_id,
                StudentAnswer.created_at >= since,
            )
            .group_by(day)
            .order_by(day)
        )
        engagement = [{"day": str(date), "value": count} for date, count in activity]
        evaluation = (
            db.query(EvaluationResult)
            .filter(EvaluationResult.user_id == user_id)
            .order_by(EvaluationResult.id.desc())
            .first()
        )
        if evaluation:
            feedback = evaluation.feedback

    return {
        "goal": {"analysis": profile.get("goal") or "", "progress": progress},
        "knowledge": knowledge,
        "weakPoints": [{"name": name} for name in profile.get("weak_points") or []],
        "preferences": _preference_items(profile.get("preference") or ""),
        "cognition": {"main": profile.get("cognitive_style") or "", "parts": []},
        "engagement": engagement,
        "forgettingRisk": [],
        "feedback": {"analysis": feedback, "tags": []},
        "summary": profile.get("goal") or "",
    }


def _profile_from_answers(answers: list[AnswerItem]) -> dict:
    profile = _build_profile(_answers_for_builder(answers))
    for item in answers:
        question_id = (item.question_id or "").strip().lower()
        answer = item.answer.strip()
        if not answer:
            continue

        if question_id == "major":
            profile["major"] = answer
        elif question_id == "grade":
            profile["grade"] = answer
        elif question_id == "course":
            profile["course"] = answer
        elif question_id == "goal":
            profile["goal"] = answer
        elif question_id in {"weak_points", "weakness"}:
            profile["weak_points"] = _extract_weak_points(answer, use_full_answer=True)
        elif question_id == "preference":
            profile["preference"] = answer
        elif question_id in {"style", "cognitive_style"}:
            profile["cognitive_style"] = _normalize_cognitive_style(answer)
        elif question_id in {"foundation", "knowledge_level"}:
            profile["knowledge_level"] = _knowledge_level_from_foundation(answer)

    profile["weak_points"] = list(profile.get("weak_points") or [])
    if profile.get("knowledge_level"):
        profile["learning_stage"] = _learning_stage_from_level(profile["knowledge_level"])
    return profile


@router.get("/profile/current")
def get_current_ml_profile(
    userId: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(optional_user),
) -> dict:
    user_id = require_own_account(current_user, userId) if current_user else None
    profile = profile_payload(latest_profile(db, user_id) if user_id is not None else None)
    dashboard = _dashboard(db, user_id, profile)
    # Earlier questionnaires wrote estimated percentages into these fields. Only report measured values here.
    profile["mastery"] = {item["name"]: item["value"] / 100 for item in dashboard["knowledge"]}
    profile["engagement_score"] = None
    profile["forgetting_risk"] = None
    return {"userId": str(user_id) if user_id is not None else None, "profile": profile, "dashboard": dashboard}


@router.get("/profile/questions")
def get_ml_profile_questions() -> dict:
    return {"questions": QUESTIONS}


@router.post("/profile/answer", dependencies=[Depends(require_features("profileBuilderEnabled"))])
def save_ml_profile_answer(
    payload: MLProfileAnswerRequest,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(optional_user),
) -> dict:
    session_id = payload.session_id or uuid4().hex
    user_id = require_own_account(current_user, payload.userId) if current_user else None
    main_answer = AnswerItem(
        question_id=payload.question_id,
        question=payload.question,
        answer=payload.answer,
    )
    if user_id is not None:
        _save_answers(db, session_id, user_id, [*payload.answers, main_answer])
        db.commit()
    return {
        "success": True,
        "session_id": session_id,
        "question_id": payload.question_id,
        "answer": payload.answer,
    }


@router.post("/profile/generate", dependencies=[Depends(require_features("profileBuilderEnabled"))])
def generate_ml_profile(
    payload: MLProfileGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(optional_user),
) -> dict:
    user_id = require_own_account(current_user, payload.userId) if current_user else None
    session_id = payload.session_id or uuid4().hex
    answers = payload.answers
    if user_id is not None:
        _save_answers(db, session_id, user_id, answers)
        rows = (
            db.query(MLProfileAnswer)
            .filter_by(user_id=user_id, session_id=session_id)
            .order_by(MLProfileAnswer.id)
            .all()
        )
        answers = [AnswerItem(question_id=row.question_id, answer=row.answer) for row in rows]
    if not any(item.answer.strip() for item in answers):
        raise HTTPException(status_code=422, detail="Please answer a profile question first")
    profile = _profile_from_answers(answers)
    if user_id is not None:
        db.query(User).filter_by(id=user_id).with_for_update().one()
        upsert_profile(db, user_id, profile)
        db.commit()
    return {
        "success": True,
        "saved": user_id is not None,
        "session_id": session_id,
        "userId": str(user_id) if user_id is not None else None,
        "profile": profile,
        "dashboard": _dashboard(db, user_id, profile),
    }


@router.post("/learning-path/generate", dependencies=[Depends(require_features("learningPathEnabled"))])
def generate_ml_learning_path(
    payload: MLLearningPathRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    user_id = require_own_account(current_user, payload.userId)
    result = generate_path(
        PathGenerateRequest(userId=user_id, course_id=payload.course_id, profile=payload.profile),
        db,
        current_user,
    )
    result["pathId"] = str(result["pathId"])
    result["path_id"] = str(result["path_id"])
    return result
