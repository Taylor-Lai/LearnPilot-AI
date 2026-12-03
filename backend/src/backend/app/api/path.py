from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.app.api.profile import (
    PROFILE_INPUT_FIELDS,
    latest_profile,
    profile_payload,
    require_own_account,
    upsert_profile,
)
from backend.app.core.config import get_settings
from backend.app.core.database import get_db, utc_timestamp
from backend.app.core.security import get_current_user
from backend.app.models import (
    Course,
    CourseResource,
    KnowledgePoint,
    LearningPath,
    LearningPathNode,
    PathFeedback,
    PathNodeProgress,
    ResourceCenter,
    StudentProfile,
    User,
)
from backend.app.services.learning_service import learning_service
from backend.app.services.platform_settings import require_features
from backend.app.services.publication_visibility import current_points

router = APIRouter(prefix="/path", tags=["path"])


class PathGenerateRequest(BaseModel):
    course_id: int | None = Field(default=None, gt=0)
    userId: int | None = None
    profile: dict = Field(default_factory=dict)


class PathProgressUpdateRequest(BaseModel):
    pathId: str | int
    nodeId: str | int
    completed: bool


class PathFeedbackRequest(BaseModel):
    pathId: str | int
    rating: int = Field(ge=1, le=5)
    comment: str = ""


class PathEditRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    goal: str = Field(min_length=1, max_length=4000)


def _path_or_404(db: Session, path_id: int, user: User, *, allow_admin: bool = False) -> LearningPath:
    path = db.get(LearningPath, path_id)
    if path is None or path.status == "deleted":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning path not found")
    if path.user_id != user.id and not (allow_admin and (user.is_admin or user.role == "admin")):
        raise HTTPException(status_code=403, detail="Learning path access denied")
    return path


def _node_or_404(db: Session, node_id: int) -> LearningPathNode:
    node = db.get(LearningPathNode, node_id)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning path node not found")
    return node


def _level_label(level: str, step: int) -> str:
    mapping = {
        "beginner": "入门",
        "foundation": "基础",
        "intermediate": "进阶",
        "advanced": "高级",
    }
    if step >= 5 and level in {"beginner", "foundation"}:
        return "综合"
    return mapping.get(level, level or "基础")


def _local_nodes(profile: dict) -> list[dict]:
    weak_points = list(profile.get("weak_points") or [])
    topic = profile.get("course") or "当前课程"
    goal = profile.get("goal") or "提升课程掌握度"
    focus = weak_points or [topic]
    nodes = []
    for point in focus:
        nodes.append(
            {
                "title": f"{point}基础概念",
                "description": f"梳理{point}的关键术语，找一个实例说明它们的含义。",
                "objective": f"围绕“{goal}”掌握{point}的基础概念，并能用自己的话解释核心作用。",
                "estimated_minutes": 30,
            }
        )
        nodes.append(
            {
                "title": f"{point}原理与练习",
                "description": f"结合例题理解{point}的核心原理，完成针对性练习并记录易错点。",
                "objective": f"独立完成一道关于{point}的练习，并说明判断依据。",
                "estimated_minutes": 45,
            }
        )
    nodes.extend(
        [
            {
                "title": f"{topic}应用任务",
                "description": f"从实际情境中选择一个与{topic}有关的问题，尝试用所学方法解答。",
                "objective": "提交一份案例分析，写明问题、采用的方法和支持结论的依据。",
                "estimated_minutes": 50,
            },
            {
                "title": f"{topic}综合复盘",
                "description": f"围绕{goal}完成阶段测评，整理薄弱点和下一轮复习计划。",
                "objective": "完成知识点自测、错题归类和学习总结。",
                "estimated_minutes": 35,
            },
        ]
    )
    return nodes[:8]


def _course_materials(db: Session, course_id: int):
    return (
        db.query(
            CourseResource.id,
            CourseResource.title,
            CourseResource.resource_type,
            CourseResource.knowledge_point_id,
            CourseResource.resource_metadata,
            func.substr(CourseResource.content, 1, 800).label("intro"),
        )
        .filter_by(course_id=course_id, status="published")
        .order_by(CourseResource.id)
        .all()
    )


def _material_excerpt(material) -> str:
    return next(
        (line.strip() for line in (material.intro or "").splitlines() if line.strip() and not line.startswith("#")),
        "",
    )


def _material_points(material, point_names: dict[int, str]) -> list[str]:
    names = (material.resource_metadata or {}).get("knowledge_points") or []
    if isinstance(names, list) and names:
        return [name for name in names if isinstance(name, str)]
    name = point_names.get(material.knowledge_point_id)
    return [name] if name else []


def _course_nodes(db: Session, course_id: int, profile: dict) -> list[dict]:
    points = (
        db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course_id, current_points())
        .order_by(KnowledgePoint.id).all()
    )
    materials = _course_materials(db, course_id)
    point_names = {point.id: point.name for point in points}
    focus_text = " ".join(str(value) for value in [profile.get("goal") or "", *(profile.get("weak_points") or [])])
    chapters = {}
    for material in materials:
        chapter_id = (material.resource_metadata or {}).get("chapter_id")
        if chapter_id and material.resource_type in {"lecture", "lab"}:
            chapters.setdefault(chapter_id, {})[material.resource_type] = material

    nodes = []
    for _, section in sorted(chapters.items()):
        reading, lab = section.get("lecture"), section.get("lab")
        material = reading or lab
        names = _material_points(material, point_names)
        focus = [name for name in names if name in focus_text]
        objective = f"学习{'、'.join(names)}。" if names else ""
        if focus:
            objective += f"重点复习{'、'.join(focus)}。"
        task = _material_excerpt(lab or material)
        nodes.append(
            {
                "title": material.title,
                "description": task,
                "objective": objective + task,
                "estimated_minutes": 45 if reading and lab else 25,
            }
        )
    if nodes:
        return nodes

    # Imported courses may have individual topics or readings without chapters.
    for point in points:
        nodes.append(
            {
                "title": point.name,
                "objective": f"解释{point.name}并举例说明。",
                "description": point.description or point.name,
                "estimated_minutes": 30,
            }
        )
    if nodes:
        return nodes
    return [
        {
            "title": material.title,
            "description": _material_excerpt(material),
            "objective": f"阅读《{material.title}》，用自己的话写出要点。",
            "estimated_minutes": 25,
        }
        for material in materials
    ]


def _ml_nodes(
    db: Session,
    user_id: int,
    course_id: int | None,
    profile: dict,
) -> tuple[str | None, list[dict]]:
    if course_id is None or not get_settings().use_ml_service:
        return None, []
    goal = profile.get("goal") or "提升课程掌握度"
    payload = learning_service.ml_adapter.build_recommend_payload(db, user_id, course_id, goal)
    result = learning_service.ml_adapter.plan_path(payload)
    if not isinstance(result, dict):
        return None, []
    path_data = result.get("learning_path") or result.get("path") or result
    if isinstance(path_data, list):
        raw_nodes = path_data
        title = f"{profile.get('course') or '课程'}个性化学习路径"
    elif isinstance(path_data, dict):
        raw_nodes = path_data.get("nodes") or path_data.get("steps") or []
        title = str(path_data.get("title") or "") or None
    else:
        return None, []
    if not isinstance(raw_nodes, list):
        return None, []
    nodes = []
    for item in raw_nodes:
        if not isinstance(item, dict):
            continue
        point = item.get("knowledge_point") or item.get("title") or item.get("name")
        if not point:
            continue
        description = (
            item.get("description") or item.get("rationale") or item.get("objective") or item.get("content") or ""
        )
        objective = item.get("objective") or item.get("checkpoint") or description
        nodes.append(
            {
                "title": str(point),
                "description": str(description),
                "objective": str(objective),
                "estimated_minutes": int(item.get("estimated_minutes") or item.get("duration") or 30),
            }
        )
    return title, nodes


def _node_payload(node: LearningPathNode) -> dict:
    normalized_status = "not_started" if node.status in {"pending", ""} else node.status
    return {
        "id": str(node.id),
        "nodeId": str(node.id),
        "node_id": node.id,
        "title": node.title,
        "description": node.description or node.objective,
        "objective": node.objective,
        "status": normalized_status,
        "level": node.level or "基础",
        "step_order": node.step_order,
        "estimated_minutes": node.estimated_minutes,
    }


def _edges(nodes: list[LearningPathNode]) -> list[dict]:
    ordered = sorted(nodes, key=lambda item: item.step_order)
    return [
        {"from": str(current.id), "to": str(following.id)}
        for current, following in zip(ordered, ordered[1:], strict=False)
    ]


def _path_detail_payload(path: LearningPath, nodes: list[LearningPathNode]) -> dict:
    return {
        "pathId": str(path.id),
        "path_id": path.id,
        "title": path.title,
        "goal": path.goal,
        "course_id": path.course_id,
        "nodes": [_node_payload(node) for node in sorted(nodes, key=lambda item: item.step_order)],
        "edges": _edges(nodes),
    }


def _recalculate_progress(db: Session, path: LearningPath) -> tuple[int, int, int]:
    nodes = db.query(LearningPathNode).filter(LearningPathNode.path_id == path.id).all()
    completed_nodes = sum(1 for node in nodes if node.status == "completed")
    progress = round(completed_nodes * 100 / len(nodes)) if nodes else 0
    return len(nodes), completed_nodes, progress


@router.post("/generate", dependencies=[Depends(require_features("learningPathEnabled"))])
def generate_path(
    payload: PathGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    user_id = require_own_account(current_user, payload.userId)
    try:
        values = {k: v for k, v in payload.profile.items() if k in PROFILE_INPUT_FIELDS}
        course = db.get(Course, payload.course_id) if payload.course_id is not None else None
        if payload.course_id is not None and course is None:
            raise HTTPException(404, "课程不存在")
        if course:
            values["course"] = course.name
        db_profile = upsert_profile(db, user_id, values)
        course_name = values.get("course") or db_profile.course or ""
        if course is None and course_name:
            course = db.query(Course).filter_by(name=course_name).order_by(Course.id).first()
        current_profile = profile_payload(db_profile)
        ml_title, nodes_data = _ml_nodes(db, user_id, course.id if course else None, current_profile)
        if not nodes_data and course:
            nodes_data = _course_nodes(db, course.id, current_profile)
        if not nodes_data:
            nodes_data = _local_nodes(current_profile)

        goal = payload.profile.get("goal") or db_profile.goal or "提升课程掌握度"
        path = LearningPath(
            user_id=user_id,
            course_id=course.id if course else None,
            title=ml_title or f"{course_name or '课程'}个性化学习路径",
            goal=goal,
            status="active",
            progress=0,
        )
        db.add(path)
        db.flush()

        level = payload.profile.get("knowledge_level") or db_profile.knowledge_level or "foundation"
        nodes = []
        for index, item in enumerate(nodes_data, start=1):
            node = LearningPathNode(
                path_id=path.id,
                step_order=index,
                title=item["title"],
                objective=item.get("objective") or item.get("description") or "",
                description=item.get("description") or item.get("objective") or "",
                level=_level_label(level, index),
                estimated_minutes=int(item.get("estimated_minutes") or 30),
                status="not_started",
            )
            db.add(node)
            nodes.append(node)
        db.flush()
        db.commit()
        db.refresh(path)
        for node in nodes:
            db.refresh(node)
        return _path_detail_payload(path, nodes)
    except Exception:
        db.rollback()
        raise


@router.get("/detail")
def get_path_detail(
    pathId: int = Query(gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    path = _path_or_404(db, pathId, current_user)
    nodes = db.query(LearningPathNode).filter(LearningPathNode.path_id == path.id).all()
    return _path_detail_payload(path, nodes)


@router.get("/list")
def list_paths(
    userId: int | None = Query(None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    user_id = require_own_account(current_user, userId)
    paths = (
        db.query(LearningPath)
        .filter(LearningPath.user_id == user_id, LearningPath.status != "deleted")
        .order_by(LearningPath.created_at.desc())
        .all()
    )
    course_ids = {path.course_id for path in paths if path.course_id}
    courses = (
        {course.id: course.name for course in db.query(Course).filter(Course.id.in_(course_ids)).all()}
        if course_ids
        else {}
    )
    items = [
        {
            "pathId": str(path.id),
            "path_id": path.id,
            "title": path.title,
            "goal": path.goal,
            "course": courses.get(path.course_id, ""),
            "course_id": path.course_id,
            "progress": round(path.progress or 0),
            "status": path.status,
            "created_at": path.created_at.isoformat() if path.created_at else None,
        }
        for path in paths
    ]
    return {"items": items, "total": len(items)}


@router.delete("/delete")
def delete_path(
    pathId: int = Query(gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    path = _path_or_404(db, pathId, current_user, allow_admin=True)
    path.status = "deleted"
    db.commit()
    return {"success": True, "pathId": str(path.id), "path_id": path.id}


@router.patch("/{path_id}")
def edit_path(
    path_id: int,
    payload: PathEditRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    path = _path_or_404(db, path_id, current_user)
    title, goal = payload.title.strip(), payload.goal.strip()
    if not title or not goal:
        raise HTTPException(422, "路径名称和目标不能为空")
    path.title, path.goal = title, goal
    db.commit()
    return {"path_id": path.id, "title": path.title, "goal": path.goal}


@router.post("/progress/update")
def update_path_progress(
    payload: PathProgressUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    path = _path_or_404(db, int(payload.pathId), current_user)
    node = _node_or_404(db, int(payload.nodeId))
    if node.path_id != path.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Node does not belong to path")

    progress = (
        db.query(PathNodeProgress)
        .filter(PathNodeProgress.path_id == path.id, PathNodeProgress.node_id == node.id)
        .first()
    )
    if progress is None:
        progress = PathNodeProgress(path_id=path.id, node_id=node.id, user_id=path.user_id)
        db.add(progress)
    progress.completed = payload.completed
    progress.status = "completed" if payload.completed else "in_progress"
    progress.completed_at = utc_timestamp() if payload.completed else None
    node.status = progress.status
    _, _, percentage = _recalculate_progress(db, path)
    path.progress = float(percentage)
    path.status = "completed" if percentage == 100 else "active"
    db.commit()
    return {
        "success": True,
        "pathId": str(path.id),
        "path_id": path.id,
        "nodeId": str(node.id),
        "node_id": node.id,
        "completed": payload.completed,
        "progress": percentage,
    }


@router.get("/progress")
def get_path_progress(
    pathId: int = Query(gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    path = _path_or_404(db, pathId, current_user)
    nodes = (
        db.query(LearningPathNode)
        .filter(LearningPathNode.path_id == path.id)
        .order_by(LearningPathNode.step_order.asc())
        .all()
    )
    total, completed, percentage = _recalculate_progress(db, path)
    current = next((node for node in nodes if node.status != "completed"), None)
    return {
        "pathId": str(path.id),
        "path_id": path.id,
        "total_nodes": total,
        "completed_nodes": completed,
        "progress": percentage,
        "current_node": (
            {"id": str(current.id), "nodeId": str(current.id), "title": current.title} if current else None
        ),
    }


def _resource_keywords(node: LearningPathNode, profile: StudentProfile | None) -> list[str]:
    values = [node.title, node.objective, node.description or ""]
    if profile and profile.weak_points_json:
        values.extend(str(item) for item in profile.weak_points_json)
    keywords = []
    for value in values:
        for token in str(value).replace("、", " ").replace("，", " ").split():
            cleaned = token.strip("，。；：,.!?()（）")
            if len(cleaned) >= 2 and cleaned not in keywords:
                keywords.append(cleaned)
    return keywords[:12]


def _course_node_resources(db: Session, course_id: int, node: LearningPathNode) -> list[dict]:
    point_names = dict(
        db.query(KnowledgePoint.id, KnowledgePoint.name).filter(KnowledgePoint.course_id == course_id, current_points()).all()
    )
    materials = _course_materials(db, course_id)
    chapters = {(row.resource_metadata or {}).get("chapter_id") for row in materials if row.title == node.title} - {
        None
    }
    text = " ".join((node.title, node.description or "", node.objective or "")).casefold()
    matches = []
    for material in materials:
        exact = material.title == node.title
        same_chapter = (material.resource_metadata or {}).get("chapter_id") in chapters
        points = _material_points(material, point_names)
        if exact or same_chapter or any(point.casefold() in text for point in points):
            matches.append((not exact, not same_chapter, material.id, material))
    return [
        {
            "id": material.id,
            "course_id": course_id,
            "title": material.title,
            "type": material.resource_type,
            "resource_type": material.resource_type,
            "url": f"/resources?course={course_id}&open={material.id}",
            "detail_url": f"/api/v1/courses/{course_id}/resources/{material.id}",
            "open_type": "url",
            "description": _material_excerpt(material),
            "summary": _material_excerpt(material),
        }
        for _, _, _, material in sorted(matches)[:12]
    ]


@router.get("/resources", dependencies=[Depends(require_features("resourceRecommendEnabled"))])
def get_node_resources(
    nodeId: int = Query(gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    node = _node_or_404(db, nodeId)
    path = _path_or_404(db, node.path_id, current_user)
    if path.course_id:
        return {"nodeId": str(node.id), "node_id": node.id, "items": _course_node_resources(db, path.course_id, node)}
    profile = latest_profile(db, path.user_id)
    keywords = _resource_keywords(node, profile)
    query = db.query(ResourceCenter).filter(ResourceCenter.status == "published")
    clauses = []
    for keyword in keywords:
        pattern = f"%{keyword}%"
        clauses.extend(
            [
                ResourceCenter.title.ilike(pattern),
                ResourceCenter.description.ilike(pattern),
                ResourceCenter.content.ilike(pattern),
                ResourceCenter.knowledge_point.ilike(pattern),
                ResourceCenter.tags.ilike(pattern),
            ]
        )
    resources = query.filter(or_(*clauses)).limit(12).all() if clauses else []
    items = []
    for resource in resources:
        resource_type = (resource.resource_type or "").lower()
        url = f"/resources/{resource.id}/view" if resource_type == "document" else (resource.url or "")
        items.append(
            {
                "id": resource.id,
                "title": resource.title,
                "type": resource_type,
                "resource_type": resource_type,
                "open_type": "url",
                "url": url,
                "detail_url": f"/resources/{resource.id}",
                "description": resource.description or "",
                "difficulty": resource.difficulty or "",
                "summary": resource.summary or "",
            }
        )
    return {"nodeId": str(node.id), "node_id": node.id, "items": items}


@router.get("/recommend", dependencies=[Depends(require_features("learningPathEnabled", "resourceRecommendEnabled"))])
def recommend_paths(
    userId: int | None = Query(None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    user_id = require_own_account(current_user, userId)
    profile = profile_payload(latest_profile(db, user_id))
    weak_points = profile["weak_points"] or ["课程核心概念"]
    course = profile["course"] or "当前课程"
    goal = profile["goal"] or "提升课程掌握度"
    preference = profile["preference"] or "混合资源"
    return {
        "items": [
            {
                "title": f"{course}基础巩固路径",
                "description": f"适合“{goal}”的基础巩固路线，结合{preference}推进学习。",
                "course": course,
                "estimated_days": 7,
                "difficulty": profile["knowledge_level"] or "foundation",
                "tags": [*weak_points[:3], preference],
                "reason": f"根据你的薄弱点{'、'.join(weak_points)}推荐",
            }
        ]
    }


@router.post("/feedback")
def submit_path_feedback(
    payload: PathFeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    path = _path_or_404(db, int(payload.pathId), current_user)
    db.add(
        PathFeedback(
            path_id=path.id,
            user_id=path.user_id,
            rating=payload.rating,
            comment=payload.comment,
        )
    )
    db.commit()
    return {"success": True, "message": "反馈已提交"}
