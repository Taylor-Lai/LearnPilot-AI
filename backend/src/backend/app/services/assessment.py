import re
from collections import Counter

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.models import (
    EvaluationResult,
    KnowledgePoint,
    LearningPath,
    LearningPathNode,
    Question,
    StudentAnswer,
    StudentProfile,
)
from backend.app.services.publication_visibility import current_questions

OBJECTIVE_TYPES = frozenset({"true_false", "judgment", "judge", "single_choice", "multiple_choice"})


def grade_answer(question_type: str, actual: str, expected: str) -> bool | None:
    if question_type not in OBJECTIVE_TYPES:
        return None
    actual, expected = actual.strip().casefold(), expected.strip().casefold()
    if question_type in {"true_false", "judgment", "judge"}:
        values = {
            "true": True,
            "正确": True,
            "对": True,
            "是": True,
            "false": False,
            "错误": False,
            "错": False,
            "否": False,
        }
        return actual in values and expected in values and values[actual] == values[expected]
    if question_type == "multiple_choice":
        picks = re.sub(r"[\s,，、;；]+", "", actual)
        key = re.sub(r"[\s,，、;；]+", "", expected)
        if re.fullmatch(r"[a-z]+", picks) and re.fullmatch(r"[a-z]+", key):
            return sorted(picks) == sorted(key)
    return bool(expected) and actual == expected


def review_item(question: Question, point: str | None, answer: str) -> dict:
    return {
        "question_id": question.id,
        "knowledge_point": point,
        "stem": question.stem,
        "user_answer": answer,
        "correct_answer": question.answer,
        "explanation": question.explanation or "",
    }


def recent_reference_answers(db: Session, user_id: int, limit: int) -> list[dict]:
    rows = (
        db.query(StudentAnswer, Question, KnowledgePoint.name)
        .join(Question, StudentAnswer.question_id == Question.id)
        .outerjoin(KnowledgePoint, Question.knowledge_point_id == KnowledgePoint.id)
        .filter(
            StudentAnswer.user_id == user_id,
            StudentAnswer.correct.is_(None),
            Question.question_type.not_in(OBJECTIVE_TYPES),
        )
        .order_by(StudentAnswer.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            **review_item(question, point, entry.answer or ""),
            "attempt_id": entry.id,
            "created_at": entry.created_at,
            "course_id": entry.course_id,
        }
        for entry, question, point in rows
    ]


def prepare_question(stem: str, options, answer) -> tuple[str, str]:
    """Keep imported choices readable in the existing question bank's text column."""
    lines = []
    choices = {}
    for index, option in enumerate(options[:26] if isinstance(options, list) else []):
        key = chr(65 + index)
        if isinstance(option, dict):
            label = option.get("text") or option.get("label")
            value = str(option.get("value") or key)
        else:
            label = option
            value = key
        if label:
            choices[value] = choices[str(label).strip()] = key
            lines.append(f"{key}. {str(label).strip()}")
    answers = answer if isinstance(answer, list) else ([] if answer is None else [answer])
    normalized = [choices.get(str(item).strip(), str(item).strip()) for item in answers]
    return "\n".join([stem, *lines]), ",".join(normalized)


def split_question_options(stem: str) -> tuple[str, list[dict]]:
    matches = list(re.finditer(r"(?m)^\s*([A-Z])[.．、)）][ \t]*(.+)$", stem))
    if len(matches) < 2:
        return stem, []
    # A quoted exercise inside the prompt can itself contain lines beginning with A. and B.
    start = next((i for i in reversed(range(len(matches))) if matches[i][1] == "A"), 0)
    trailing = matches[start:]
    if len(trailing) >= 2 and all(match[1] == chr(65 + i) for i, match in enumerate(trailing)):
        matches = trailing
    return stem[: matches[0].start()].strip(), [{"value": match[1], "text": match[2].strip()} for match in matches]


def assessment_path(
    db: Session, path_id: int | None, user_id: int, course_id: int | None = None
) -> LearningPath | None:
    if path_id is None:
        return None
    path = db.query(LearningPath).filter_by(id=path_id, user_id=user_id).first()
    if path is None or path.status == "deleted":
        raise HTTPException(404, "学习路径不存在")
    if course_id and path.course_id and path.course_id != course_id:
        raise HTTPException(422, "请选择这条路径所属的课程")
    return path


def select_questions(
    db: Session,
    course_id: int,
    user_id: int,
    path: LearningPath | None,
    limit: int,
    retry_question_id: int | None,
    mode: str = "graded",
    question_ids: list[int] | None = None,
):
    query = (
        db.query(Question, KnowledgePoint.name)
        .outerjoin(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
        .filter(current_questions(), Question.course_id == course_id, Question.answer.isnot(None), Question.answer != "")
    )
    if question_ids is not None:
        query = query.filter(Question.id.in_(question_ids))
    if mode == "reference":
        query = query.filter(Question.question_type.not_in(OBJECTIVE_TYPES))
    else:
        query = query.filter(Question.question_type.in_(OBJECTIVE_TYPES))
    if retry_question_id is not None:
        previous = (
            db.query(Question)
            .join(StudentAnswer, StudentAnswer.question_id == Question.id)
            .filter(
                Question.id == retry_question_id,
                Question.course_id == course_id,
                StudentAnswer.user_id == user_id,
                StudentAnswer.correct.is_(False),
            )
            .first()
        )
        if previous is None:
            raise HTTPException(404, "未找到本课程的错题记录")
        if previous.knowledge_point_id:
            query = query.filter(Question.knowledge_point_id == previous.knowledge_point_id)
        else:
            query = query.filter(Question.id == previous.id)
    rows = query.all()
    profile = db.query(StudentProfile).filter_by(user_id=user_id).order_by(StudentProfile.id.desc()).first()
    weak = {point for point in (profile.weak_points_json or []) if isinstance(point, str)} if profile else set()
    raw_mastery = profile.mastery if profile and isinstance(profile.mastery, dict) else {}
    mastery = {point: value for point, value in raw_mastery.items() if isinstance(value, (int, float))}
    nodes = pending_nodes(db, path) if path else []
    path_text = " ".join(node.title + " " + node.objective for node in nodes[:3])
    history = (
        db.query(StudentAnswer.question_id, StudentAnswer.correct)
        .filter_by(user_id=user_id, course_id=course_id)
        .order_by(StudentAnswer.id)
        .all()
    )
    attempts = Counter(row.question_id for row in history)
    last_correct = {row.question_id: row.correct for row in history}

    def priority(entry):
        question, point = entry
        missed = last_correct.get(question.id) is False
        weak_skill = bool(point and (point in weak or (point in mastery and mastery[point] < 0.65)))
        path_skill = bool(point and point.casefold() in path_text.casefold())
        # Prefer outstanding mistakes and unseen items within the current skills.
        return (
            retry_question_id is not None and attempts[question.id] > 0,
            last_correct.get(question.id) is True,
            not missed,
            not weak_skill,
            not path_skill,
            attempts[question.id],
            abs(question.difficulty - mastery.get(point, 0.5)),
            question.id,
        )

    return sorted(rows, key=priority)[:limit]


def pending_nodes(db: Session, path: LearningPath) -> list[LearningPathNode]:
    return (
        db.query(LearningPathNode)
        .filter(LearningPathNode.path_id == path.id, LearningPathNode.status != "completed")
        .order_by(LearningPathNode.step_order, LearningPathNode.id)
        .all()
    )


def suggested_steps(nodes: list[LearningPathNode], weak_points: list[str], strategy: str) -> list[dict]:
    def matches(node):
        text = (node.title + " " + node.objective).casefold()
        return any(point.casefold() in text for point in weak_points)

    ordered = sorted(nodes, key=lambda node: matches(node) if strategy == "advancement" else not matches(node))
    steps = [
        {"node_id": node.id, "title": node.title, "estimated_minutes": node.estimated_minutes, "action": "continue"}
        for node in ordered
    ]
    if nodes and strategy == "remediation" and weak_points and not any(matches(node) for node in nodes):
        steps.insert(0, {"title": f"{weak_points[0]}专项复习", "estimated_minutes": 20, "action": "review"})
    for i, step in enumerate(steps, 1):
        step["order"] = i
    return steps


def apply_suggestion(db: Session, evaluation_id: int, user_id: int) -> dict:
    if db.get_bind().dialect.name == "sqlite":
        # SQLite ignores SELECT FOR UPDATE. Acquire its writer lock before reading application state.
        db.query(EvaluationResult).filter_by(id=evaluation_id, user_id=user_id).update(
            {EvaluationResult.id: EvaluationResult.id}, synchronize_session=False
        )
    evaluation = db.query(EvaluationResult).filter_by(id=evaluation_id, user_id=user_id).with_for_update().first()
    if evaluation is None:
        raise HTTPException(404, "测评记录不存在")
    data = dict(evaluation.profile_update or {})
    advice = dict(data.get("adaptation") or {})
    path = assessment_path(db, evaluation.path_id, user_id)
    if path is None or not advice:
        raise HTTPException(409, "本次测评没有可调整的路径")
    if advice.get("applied"):
        return advice
    nodes = (
        db.query(LearningPathNode)
        .filter_by(path_id=path.id)
        .order_by(LearningPathNode.step_order, LearningPathNode.id)
        .with_for_update()
        .all()
    )
    pending = [node for node in nodes if node.status != "completed"]
    if not pending:
        raise HTTPException(409, "路径已全部完成")
    newer = (
        db.query(EvaluationResult.id)
        .filter(
            EvaluationResult.path_id == path.id,
            EvaluationResult.user_id == user_id,
            EvaluationResult.id > evaluation.id,
        )
        .first()
    )
    if newer:
        raise HTTPException(409, "这条路径已有新的测评，请使用最新建议")
    steps = suggested_steps(pending, advice.get("weak_points") or [], advice.get("strategy"))
    by_id = {node.id: node for node in pending}
    positions = [node.step_order for node in pending]
    if len(steps) > len(positions):
        positions.append(max(node.step_order for node in nodes) + 1)
    for step, position in zip(steps, positions, strict=True):
        node = by_id.get(step.get("node_id"))
        if node is None:
            node = LearningPathNode(
                path_id=path.id,
                title=step["title"][:200],
                objective="重读对应材料，订正错题，再做一次专项练习。",
                estimated_minutes=step["estimated_minutes"],
                step_order=position,
            )
            db.add(node)
            db.flush()
            step["node_id"] = node.id
        node.step_order = position
    if len(steps) != len(pending):
        completed = len(nodes) - len(pending)
        path.progress = round(100 * completed / (completed + len(steps)))
    advice.update(applied=True, revised_steps=steps)
    evaluation.profile_update = {**data, "adaptation": advice}
    db.commit()
    return advice
