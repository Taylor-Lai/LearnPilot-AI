"""Course-scoped, completed Tutor turns and the account's older unscoped messages."""

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session, aliased

from backend.app.models import ChatMessage, CourseResource, ResourceChunk, TutorTurn, User
from backend.app.schemas.dto import TutorAskResponse
from backend.app.services.course_materials import chunk_source_start


def _scope(db: Session, user_id: int, course_id: int | None):
    return db.query(TutorTurn).filter_by(user_id=user_id, course_id=course_id)


def _lock_writer(db: Session, user_id: int) -> None:
    # Serialize final commits and clears for this account, including on SQLite.
    db.execute(update(User).where(User.id == user_id).values(id=User.id, updated_at=User.updated_at))


def _revision(scope) -> str:
    return scope.filter(TutorTurn.reset_token.is_not(None)).with_entities(TutorTurn.reset_token).scalar() or ""


def _replaceable(scope, turn_id: int, question: str) -> TutorTurn:
    row = (
        scope.join(ChatMessage, ChatMessage.id == TutorTurn.question_message_id)
        .with_entities(TutorTurn, ChatMessage.content)
        .filter(TutorTurn.id == turn_id)
        .one_or_none()
    )
    if row is None or row.content != question:
        raise HTTPException(404, "原对话不存在，请刷新学习记录")
    return row[0]


def prepare(db, user_id, course_id, question, replace_turn_id, history_revision):
    scope = _scope(db, user_id, course_id)
    revision = _revision(scope)
    if history_revision is not None and history_revision != revision:
        raise HTTPException(409, "对话已在其他设备清空，请重新加载")
    if replace_turn_id is not None:
        _replaceable(scope, replace_turn_id, question)
    return revision


def save(db, user_id, course_id, question, answer, replace_turn_id, revision):
    result = TutorAskResponse.model_validate(answer)
    metadata = result.model_dump(exclude={"answer", "turn_id"})
    try:
        _lock_writer(db, user_id)
        scope = _scope(db, user_id, course_id)
        if _revision(scope) != revision:
            raise HTTPException(409, "对话已清空，本次回答未保存")
        if replace_turn_id is None:
            prompt = ChatMessage(user_id=user_id, role="user", content=question, agent_name="TutorAgent")
            reply = ChatMessage(user_id=user_id, role="assistant", content=result.answer, agent_name="TutorAgent")
            db.add_all([prompt, reply])
            db.flush()
            turn = TutorTurn(
                user_id=user_id, course_id=course_id, question_message_id=prompt.id, answer_message_id=reply.id
            )
            db.add(turn)
        else:
            turn = _replaceable(scope, replace_turn_id, question)
            db.get(ChatMessage, turn.answer_message_id).content = result.answer
        turn.answer_metadata = metadata
        db.flush()
        result.turn_id = turn.id
        db.commit()
    except Exception:
        db.rollback()
        raise
    return result.model_dump()


def _legacy(db, user_id):
    return db.query(ChatMessage).filter(
        ChatMessage.user_id == user_id,
        ChatMessage.agent_name == "TutorAgent",
        ~select(TutorTurn.id).where(TutorTurn.question_message_id == ChatMessage.id).exists(),
        ~select(TutorTurn.id).where(TutorTurn.answer_message_id == ChatMessage.id).exists(),
    )


def read(db, user_id, course_id):
    scope = _scope(db, user_id, course_id)
    revision = _revision(scope)
    prompt, reply = aliased(ChatMessage), aliased(ChatMessage)
    rows = (
        scope.join(prompt, prompt.id == TutorTurn.question_message_id)
        .join(reply, reply.id == TutorTurn.answer_message_id)
        .with_entities(TutorTurn, prompt.content, reply.content)
        .order_by(TutorTurn.id.desc())
        .limit(20)
        .all()
    )
    items = [
        {
            "id": turn.id,
            "question": question,
            "created_at": turn.created_at,
            "result": {**turn.answer_metadata, "answer": answer, "turn_id": turn.id},
        }
        for turn, question, answer in reversed(rows)
    ]
    legacy = _legacy(db, user_id).order_by(ChatMessage.id.desc()).limit(40).all() if course_id is None else []
    return {
        "user_id": user_id,
        "items": items,
        "revision": revision,
        "legacy_messages": [{"id": msg.id, "role": msg.role, "content": msg.content} for msg in reversed(legacy)],
    }


def _saved_quote_position(db, resource, item):
    quote, text = item["snippet"], resource.content
    if not quote or not text:
        return None
    chunk_id = item.get("chunk_id")
    base = 0
    if isinstance(chunk_id, int):
        chunk = db.query(ResourceChunk).filter_by(id=chunk_id, resource_id=resource.id).first()
        if chunk is None:
            return None
        base = chunk_source_start(resource, chunk)
        if base is None:
            return None
        text = chunk.content
    reported = item.get("quote_start")
    if isinstance(reported, int) and reported >= base and text.startswith(quote, reported - base):
        return reported
    first = text.find(quote)
    return base + first if first >= 0 and text.find(quote, first + 1) < 0 else None


def read_citation(db: Session, user_id: int, turn_id: int, citation_id: int) -> dict:
    turn = db.query(TutorTurn).filter_by(id=turn_id, user_id=user_id).first()
    evidence = (turn.answer_metadata or {}).get("evidence", []) if turn else []
    for item in evidence:
        if item.get("citation_id") != citation_id or item.get("source_kind") != "course":
            continue
        course_id = item.get("course_id")
        resource_id = item.get("resource_id")
        published = db.query(CourseResource).filter_by(id=resource_id, course_id=course_id, status="published").first()
        saved = {
            "resource_id": resource_id, "course_id": course_id, "title": item["title"], "snippet": item["snippet"],
            "location": item.get("location"), "archived": published is None,
        }
        position = _saved_quote_position(db, published, item) if published else None
        if position is not None:
            saved.update(quote_start=position, quote_end=position + len(item["snippet"]))
        return saved
    raise HTTPException(404, "找不到这条对话引用")


def clear(db, user_id, course_id):
    try:
        _lock_writer(db, user_id)
        scope = _scope(db, user_id, course_id)
        if course_id is None:
            _legacy(db, user_id).delete(synchronize_session=False)
        while (
            rows := scope.filter(TutorTurn.question_message_id.is_not(None))
            .with_entities(TutorTurn.id, TutorTurn.question_message_id, TutorTurn.answer_message_id)
            .order_by(TutorTurn.id)
            .limit(200)
            .all()
        ):
            scope.filter(TutorTurn.id.in_([row.id for row in rows])).delete(synchronize_session=False)
            ids = [key for _, prompt, reply in rows for key in (prompt, reply)]
            db.query(ChatMessage).filter(ChatMessage.user_id == user_id, ChatMessage.id.in_(ids)).delete(
                synchronize_session=False
            )
        marker = scope.filter(TutorTurn.reset_token.is_not(None)).one_or_none()
        if marker is None:
            marker = TutorTurn(user_id=user_id, course_id=course_id)
            db.add(marker)
        revision = uuid4().hex
        marker.reset_token = revision
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"revision": revision}
