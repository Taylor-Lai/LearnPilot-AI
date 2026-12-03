from sqlalchemy import select

from backend.app.models import KnowledgePoint, PublicationItem, Question


def _current_item(kind, object_id):
    # Native/legacy records have no publication mapping and keep their existing visibility.
    return (
        ~select(PublicationItem.id)
        .where(
            PublicationItem.kind == kind,
            PublicationItem.object_id == object_id,
            PublicationItem.active.is_(False),
        )
        .exists()
    )


def current_questions():
    return _current_item("question", Question.id)


def current_points():
    return _current_item("point", KnowledgePoint.id)
