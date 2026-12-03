import json
import logging
from contextlib import aclosing
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.app.adapters.ml_service_client import MLServiceClient
from backend.app.api.profile import require_own_account
from backend.app.core.config import get_settings
from backend.app.core.database import check_database, get_db
from backend.app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_role,
    verify_password,
)
from backend.app.models import (
    AuthoredCourse,
    Course,
    CourseResource,
    EvaluationResult,
    ImportJob,
    KnowledgePoint,
    Question,
    StudentAnswer,
    User,
)
from backend.app.schemas.dto import (
    AssessmentQuestionOut,
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthResponse,
    CourseResourceOut,
    EvaluationSubmitRequest,
    EvaluationSubmitResponse,
    ImportJobOut,
    LearningStartRequest,
    LearningStartResponse,
    PathNodeOut,
    PathPlanRequest,
    PathPlanResponse,
    ProfileAnalyzeRequest,
    ProfileAnalyzeResponse,
    QuestionOut,
    ResourceGenerateRequest,
    ResourceGenerateResponse,
    ResourceImportRequest,
    ResourceOut,
    StudentProfileOut,
    TutorAskRequest,
    TutorAskResponse,
    UserOut,
)
from backend.app.services import publication, tutor_history
from backend.app.services.assessment import (
    apply_suggestion,
    assessment_path,
    grade_answer,
    recent_reference_answers,
    review_item,
    select_questions,
    split_question_options,
)
from backend.app.services.import_service import resource_import_service
from backend.app.services.learning_service import LearningService, learning_service
from backend.app.services.platform_settings import require_features
from backend.app.services.publication_visibility import current_points, current_questions

router = APIRouter()


def to_profile_out(profile: dict) -> StudentProfileOut:
    return StudentProfileOut(**profile)


def to_resource_out(resource) -> ResourceOut:
    return ResourceOut(
        id=resource.id,
        title=resource.title,
        resource_type=resource.resource_type,
        content=resource.content,
        review_status=resource.review_status,
        review_notes=resource.review_notes,
    )


def to_path_response(path, nodes) -> PathPlanResponse:
    return PathPlanResponse(
        path_id=path.id,
        title=path.title,
        goal=path.goal,
        nodes=[
            PathNodeOut(
                id=node.id,
                step_order=node.step_order,
                title=node.title,
                objective=node.objective,
                estimated_minutes=node.estimated_minutes,
                resource_id=node.resource_id,
            )
            for node in nodes
        ],
    )


@router.get("/health", tags=["system"])
def health() -> dict:
    settings = get_settings()
    ml_status = False
    if settings.use_ml_service:
        try:
            ml_status = MLServiceClient(timeout=0.2).health().get("status") == "ok"
        except Exception:
            ml_status = False
    redis_status = _check_redis(settings.redis_url)
    database_status = check_database()
    llm_provider = settings.learnpilot_llm_provider.lower()
    provider_credential = settings.dashscope_api_key if llm_provider == "qwen" else settings.spark_api_password
    llm_configured = bool(provider_credential) or settings.learnpilot_llm_mode.lower() in {
        "template",
        "offline",
    }
    dependencies_ok = database_status and redis_status and (ml_status or not settings.use_ml_service)
    return {
        "status": "ok" if dependencies_ok else "degraded",
        "database": database_status,
        "ml_service": ml_status,
        "redis": redis_status,
        "llm_configured": llm_configured,
        "qwen_configured": bool(settings.dashscope_api_key),
        "spark_configured": bool(settings.spark_api_password),
        "llm_provider": llm_provider,
        "llm_mode": settings.learnpilot_llm_mode,
    }


@router.post(
    "/api/v1/auth/register",
    response_model=AuthResponse,
    tags=["auth"],
    dependencies=[Depends(require_features("allowRegister"))],
)
def register(payload: AuthRegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.strip() if payload.email else None
    if email and db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    user = User(
        username=payload.username,
        display_name=payload.display_name or payload.username,
        email=email,
        role="student",
        is_admin=False,
        status="active",
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthResponse(access_token=create_access_token(user), user=to_user_out(user))


@router.post("/api/v1/auth/login", response_model=AuthResponse, tags=["auth"])
def login(payload: AuthLoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    user = db.query(User).filter(User.username == payload.username).first()
    if (
        user is None
        or (user.status or "active") == "deleted"
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    return AuthResponse(access_token=create_access_token(user), user=to_user_out(user))


@router.get("/api/v1/auth/me", response_model=UserOut, tags=["auth"])
def me(user: User = Depends(get_current_user)) -> UserOut:
    return to_user_out(user)


@router.get("/api/v1/courses", tags=["course"])
def list_courses(db: Session = Depends(get_db)) -> list[dict]:
    rows = (
        db.query(Course, AuthoredCourse.slug).outerjoin(AuthoredCourse, AuthoredCourse.course_id == Course.id)
        .order_by(AuthoredCourse.id.is_not(None), Course.id)
    )
    return [{"id": item.id, "name": item.name, "description": item.description, "catalog_slug": slug} for item, slug in rows]


@router.get("/api/v1/knowledge-points", tags=["course"])
def list_knowledge_points(course_id: int | None = None, db: Session = Depends(get_db)) -> list[dict]:
    query = db.query(KnowledgePoint).filter(current_points())
    if course_id:
        query = query.filter(KnowledgePoint.course_id == course_id)
    return [
        {
            "id": item.id,
            "course_id": item.course_id,
            "name": item.name,
            "description": item.description,
            "difficulty": item.difficulty,
        }
        for item in query.all()
    ]


@router.post("/api/v1/courses/{course_id}/resources/import", response_model=ImportJobOut, tags=["course"])
def import_course_resource(
    course_id: int,
    payload: ResourceImportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("teacher", "admin")),
) -> ImportJobOut:
    if db.get(Course, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    if db.query(AuthoredCourse.id).filter_by(course_id=course_id).first():
        raise HTTPException(409, "请在创作中心修改资料并发布新版本")
    job = resource_import_service.import_payload(
        db, course_id, user.id, payload.filename, payload.source_type, payload.content
    )
    return to_import_job_out(job)


@router.get("/api/v1/import-jobs/{job_id}", response_model=ImportJobOut, tags=["course"])
def get_import_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ImportJobOut:
    job = db.get(ImportJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import job not found")
    if user.role == "student" and job.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return to_import_job_out(job)


@router.get("/api/v1/courses/{course_id}/resources", response_model=list[CourseResourceOut], tags=["course"])
def list_course_resources(course_id: int, db: Session = Depends(get_db)) -> list[CourseResourceOut]:
    return [
        CourseResourceOut(
            id=item.id,
            course_id=item.course_id,
            knowledge_point_id=item.knowledge_point_id,
            title=item.title,
            resource_type=item.resource_type,
            content=item.content,
            source=item.source,
            source_name=(item.resource_metadata or {}).get("source_name"),
            source_url=(item.resource_metadata or {}).get("source_url"),
            source_type=item.source_type or "text",
            status=item.status or "published",
            version=item.version or "v1",
        )
        for item in db.query(CourseResource).filter_by(course_id=course_id, status="published").all()
    ]


@router.get("/api/v1/courses/{course_id}/resources/{resource_id}", response_model=CourseResourceOut, tags=["course"])
def read_course_resource(course_id: int, resource_id: int, db: Session = Depends(get_db)):
    row = db.query(CourseResource).filter_by(id=resource_id, course_id=course_id, status="published").first()
    if row is None:
        raise HTTPException(404, "课程材料不存在")
    return row


@router.get("/api/v1/courses/{course_id}/questions", response_model=list[QuestionOut], tags=["course"])
def list_course_questions(
    course_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_role("teacher", "admin")),
) -> list[QuestionOut]:
    return [
        QuestionOut(
            id=item.id,
            course_id=item.course_id,
            knowledge_point_id=item.knowledge_point_id,
            question_type=item.question_type,
            stem=item.stem,
            answer=item.answer,
            explanation=item.explanation,
            difficulty=item.difficulty,
            source=item.source,
        )
        for item in db.query(Question).filter(Question.course_id == course_id, current_questions()).all()
    ]


@router.get(
    "/api/v1/courses/{course_id}/assessment/questions",
    response_model=list[AssessmentQuestionOut],
    tags=["evaluation"],
)
def list_assessment_questions(
    course_id: int,
    limit: int = Query(5, ge=1, le=20),
    path_id: int | None = None,
    retry_question_id: int | None = None,
    mode: Literal["graded", "reference"] = "graded",
    chapter: str | None = Query(None, max_length=96),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AssessmentQuestionOut]:
    path = assessment_path(db, path_id, current_user.id, course_id)
    if retry_question_id is not None and mode != "graded":
        raise HTTPException(422, "错题再练使用客观题")
    question_ids = None
    if chapter is not None:
        question_ids = publication.chapter_questions(db, course_id, chapter)
        if question_ids is None:
            raise HTTPException(404, "当前课程版本中找不到这个章节，请重新选择练习范围")
    rows = select_questions(db, course_id, current_user.id, path, limit, retry_question_id, mode, question_ids)
    result = []
    for item, point in rows:
        stem, options = split_question_options(item.stem) if item.question_type in {"single_choice", "multiple_choice"} else (item.stem, [])
        result.append(AssessmentQuestionOut(
            id=item.id,
            course_id=item.course_id,
            knowledge_point_id=item.knowledge_point_id,
            knowledge_point=point,
            question_type=item.question_type,
            stem=stem,
            options=options,
            difficulty=item.difficulty,
        ))
    return result


@router.post(
    "/api/v1/profile/analyze",
    response_model=ProfileAnalyzeResponse,
    tags=["profile"],
    dependencies=[Depends(require_features("profileBuilderEnabled"))],
)
def analyze_profile(
    payload: ProfileAnalyzeRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> ProfileAnalyzeResponse:
    db_profile, profile = learning_service.analyze_profile(
        db, require_own_account(current_user, payload.user_id), payload.text
    )
    return ProfileAnalyzeResponse(profile_id=db_profile.id, profile=to_profile_out(profile))


@router.post(
    "/api/v1/resources/generate",
    response_model=ResourceGenerateResponse,
    tags=["resource"],
    dependencies=[Depends(require_features("multiAgentEnabled"))],
)
def generate_resources(
    payload: ResourceGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ResourceGenerateResponse:
    user_id = require_own_account(current_user, payload.user_id)
    resources = learning_service.generate_resources(
        db,
        user_id,
        payload.course_id,
        payload.topic,
        payload.weak_points,
        payload.resource_types,
    )
    return ResourceGenerateResponse(resources=[to_resource_out(item) for item in resources])


@router.post(
    "/api/v1/paths/plan",
    response_model=PathPlanResponse,
    tags=["path"],
    dependencies=[Depends(require_features("learningPathEnabled"))],
)
def plan_path(
    payload: PathPlanRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> PathPlanResponse:
    path, nodes = learning_service.plan_path(
        db, require_own_account(current_user, payload.user_id), payload.course_id, payload.goal, payload.weak_points, payload.resource_ids
    )
    return to_path_response(path, nodes)


@router.post(
    "/api/v1/tutor/ask",
    response_model=TutorAskResponse,
    tags=["tutor"],
    dependencies=[Depends(get_current_user), Depends(require_features("aiTutorEnabled"))],
)
def ask_tutor(
    payload: TutorAskRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> TutorAskResponse:
    user_id, revision = _prepare_tutor(payload, db, current_user)
    answer = learning_service.ask_tutor(
        db,
        user_id,
        payload.question,
        payload.profile.model_dump() if payload.profile else None,
        payload.history,
        course_id=payload.course_id,
        replace_turn_id=payload.replace_turn_id,
        resource_id=payload.resource_id,
        revision=revision,
    )
    return TutorAskResponse(**answer)


def _prepare_tutor(payload: TutorAskRequest, db: Session, user: User) -> tuple[int, str]:
    user_id = require_own_account(user, payload.user_id)
    if payload.course_id is not None and db.get(Course, payload.course_id) is None:
        raise HTTPException(status_code=404, detail="课程不存在")
    if payload.resource_id is not None and not db.query(CourseResource.id).filter_by(
        id=payload.resource_id, course_id=payload.course_id, status="published"
    ).first():
        raise HTTPException(404, "这份资料已更新，请从当前课程重新选择")
    revision = tutor_history.prepare(
        db, user_id, payload.course_id, payload.question, payload.replace_turn_id, payload.history_revision
    )
    return user_id, revision


@router.get("/api/v1/tutor/history", tags=["tutor"])
def get_tutor_history(
    response: Response,
    course_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    return tutor_history.read(db, current_user.id, course_id)


@router.get("/api/v1/tutor/turns/{turn_id}/citations/{citation_id}", tags=["tutor"])
def read_tutor_citation(
    turn_id: int, citation_id: int, response: Response, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    response.headers["Cache-Control"] = "private, no-store"
    return tutor_history.read_citation(db, user.id, turn_id, citation_id)


@router.delete("/api/v1/tutor/history", tags=["tutor"])
def clear_tutor_history(
    course_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    if course_id is not None and db.get(Course, course_id) is None:
        raise HTTPException(404, "课程不存在")
    owner_id = current_user.id
    db.rollback()  # Start the writer transaction after authentication and course validation.
    return tutor_history.clear(db, owner_id, course_id)


@router.post(
    "/api/v1/tutor/ask/stream",
    tags=["tutor"],
    dependencies=[Depends(get_current_user), Depends(require_features("aiTutorEnabled"))],
)
def stream_tutor(
    payload: TutorAskRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    user_id, revision = _prepare_tutor(payload, db, current_user)
    bind = db.get_bind()
    db.rollback()
    profile = payload.profile.model_dump() if payload.profile else None

    # Streaming may outlive FastAPI's request-scoped dependency. Release each SQL session before network I/O.
    def retrieve():
        with Session(bind) as read_db:
            return learning_service.tutor_evidence(read_db, payload.question, payload.history, payload.course_id, payload.resource_id)

    def save(evidence, result):
        with Session(bind) as write_db:
            answer = learning_service.complete_tutor_turn(
                write_db,
                user_id,
                payload.question,
                profile,
                evidence,
                result,
                payload.course_id,
                payload.replace_turn_id,
                revision,
            )
        return TutorAskResponse(**answer).model_dump()

    async def events():
        yield {"type": "status", "stage": "retrieving"}
        evidence = await run_in_threadpool(retrieve)
        if payload.resource_id is not None and not evidence:
            raise HTTPException(409, "提问期间这份资料已更新，请打开当前版本后再问")
        yield {"type": "status", "stage": "retrieved", "count": len(evidence)}
        async with aclosing(
            learning_service.tutor_agent.stream(payload.question, profile, payload.history, evidence)
        ) as upstream:
            async for event in upstream:
                if event["type"] == "answer":
                    if await request.is_disconnected():
                        return
                    result = await run_in_threadpool(save, evidence, event["result"])
                    yield {"type": "done", "result": result}
                    return
                yield event

    async def body():
        try:
            async with aclosing(events()) as messages:
                async for event in messages:
                    yield json.dumps(event, ensure_ascii=False) + "\n"
        except HTTPException as error:
            yield json.dumps({"type": "error", "message": error.detail}, ensure_ascii=False) + "\n"
        except Exception:
            logging.getLogger(__name__).exception("Tutor stream failed")
            yield json.dumps({"type": "error", "message": "讲解未能完成，请重新发送。"}, ensure_ascii=False) + "\n"

    return StreamingResponse(
        body(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/api/v1/evaluations/submit", response_model=EvaluationSubmitResponse, tags=["evaluation"])
def submit_evaluation(
    payload: EvaluationSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationSubmitResponse:
    user_id = current_user.id
    if payload.user_id is not None and payload.user_id != user_id:
        raise HTTPException(403, "只能提交自己的测评")
    path = assessment_path(db, payload.path_id, user_id, payload.course_id)
    wrong_items: list[dict] = []
    reference_items: list[dict] = []
    graded_seconds = 0
    point_outcomes: dict[str, list[bool]] = {}
    evaluation_course_id = payload.course_id or (path.course_id if path else None)
    question_ids = [item.question_id for item in payload.answers]
    if len(question_ids) != len(set(question_ids)):
        raise HTTPException(422, "同一题目只能提交一个答案")
    questions = db.query(Question).filter(Question.id.in_(question_ids)).all()
    if question_ids and db.query(Question.id).filter(Question.id.in_(question_ids), ~current_questions()).first():
        raise HTTPException(409, "课程已发布新版本，请重新开始本次练习")
    question_map = {item.id: item for item in questions}
    if questions:
        evaluation_course_id = evaluation_course_id or questions[0].course_id
    if any(item.course_id != evaluation_course_id for item in questions):
        raise HTTPException(422, "提交的题目必须属于所选课程")
    point_ids = {item.knowledge_point_id for item in questions if item.knowledge_point_id}
    points = dict(db.query(KnowledgePoint.id, KnowledgePoint.name).filter(KnowledgePoint.id.in_(point_ids)).all())
    correct_count = 0
    for submitted in payload.answers:
        question = question_map.get(submitted.question_id)
        if question is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Question {submitted.question_id} does not exist",
            )
        expected = (question.answer or "").strip()
        actual = submitted.answer.strip()
        if not actual:
            raise HTTPException(422, "请先作答再提交")
        correct = grade_answer(question.question_type, actual, expected)
        point = points.get(question.knowledge_point_id)
        if correct is None:
            reference_items.append(review_item(question, point, actual))
        else:
            graded_seconds += submitted.elapsed_seconds
            correct_count += int(correct)
            if point:
                point_outcomes.setdefault(point, []).append(correct)
            if not correct:
                wrong_items.append(review_item(question, point, actual))
        db.add(
            StudentAnswer(
                user_id=user_id,
                course_id=question.course_id,
                question_id=question.id,
                knowledge_point=str(question.knowledge_point_id or ""),
                answer=actual,
                score=None if correct is None else float(correct),
                correct=correct,
                elapsed_seconds=submitted.elapsed_seconds,
            )
        )
    total_count = len(payload.answers) - len(reference_items)
    if total_count == 0:
        db.commit()
        return EvaluationSubmitResponse(
            mastery_score=None, feedback="简答已保存。请逐题对照参考要点，检查自己的解释。",
            profile_update={}, reference_items=reference_items, correct_count=0, total_count=0,
        )

    evaluation = learning_service.evaluate(
        db,
        user_id,
        payload.path_id,
        correct_count,
        total_count,
        payload.completed_resource_count,
        round(graded_seconds / 60) if reference_items else payload.study_minutes,
        course_id=evaluation_course_id,
        point_scores={point: sum(values) / len(values) for point, values in point_outcomes.items()},
        assessment={
            "correct_count": correct_count,
            "total_count": total_count,
            "accuracy": correct_count / total_count,
            "wrong_items": wrong_items,
            "reference_items": reference_items,
            "course_id": evaluation_course_id,
            "elapsed_seconds": graded_seconds,
        },
    )
    accuracy = correct_count / total_count
    return EvaluationSubmitResponse(
        evaluation_id=evaluation.id,
        mastery_score=evaluation.mastery_score,
        feedback=evaluation.feedback,
        profile_update=evaluation.profile_update or {},
        path_adjustment=(evaluation.profile_update or {}).get("path_adjustment"),
        updated_profile=(evaluation.profile_update or {}).get("mastery") and evaluation.profile_update,
        adaptation=(evaluation.profile_update or {}).get("adaptation"),
        score=round(accuracy * 100, 1),
        accuracy=accuracy,
        correct_count=correct_count,
        total_count=total_count,
        wrong_items=wrong_items,
        reference_items=reference_items,
    )


def _evaluation_payload(evaluation: EvaluationResult) -> dict:
    profile_update = evaluation.profile_update or {}
    assessment = profile_update.get("assessment") or {}
    accuracy = assessment.get("accuracy")
    return {
        "evaluation_id": evaluation.id,
        "path_id": evaluation.path_id,
        "course_id": assessment.get("course_id"),
        "mastery_score": evaluation.mastery_score,
        "score": round(float(accuracy) * 100, 1) if accuracy is not None else None,
        "accuracy": accuracy,
        "correct_count": assessment.get("correct_count"),
        "total_count": assessment.get("total_count"),
        "wrong_items": assessment.get("wrong_items") or [],
        "reference_items": assessment.get("reference_items") or [],
        "feedback": evaluation.feedback,
        "profile_update": profile_update,
        "created_at": evaluation.created_at.isoformat() if evaluation.created_at else None,
    }


@router.post(
    "/api/v1/evaluations/{evaluation_id}/apply",
    tags=["evaluation"],
    dependencies=[Depends(require_features("learningPathEnabled"))],
)
def apply_evaluation(evaluation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return apply_suggestion(db, evaluation_id, current_user.id)


@router.get("/api/v1/evaluations/history", tags=["evaluation"])
def evaluation_history(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    rows = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.user_id == current_user.id)
        .order_by(EvaluationResult.id.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )
    return {
        "items": [_evaluation_payload(item) for item in rows], "total": len(rows),
        "reference_items": recent_reference_answers(db, current_user.id, max(1, min(limit, 100))),
    }


@router.get("/api/v1/evaluations/{evaluation_id}", tags=["evaluation"])
def evaluation_detail(
    evaluation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    evaluation = db.get(EvaluationResult, evaluation_id)
    if evaluation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation not found")
    is_admin = bool(current_user.is_admin) or current_user.role == "admin"
    if evaluation.user_id != current_user.id and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Evaluation access denied")
    return _evaluation_payload(evaluation)


@router.post(
    "/api/v1/learning/start",
    response_model=LearningStartResponse,
    tags=["workflow"],
    dependencies=[Depends(require_features("profileBuilderEnabled", "multiAgentEnabled", "learningPathEnabled"))],
)
def start_learning(
    payload: LearningStartRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> LearningStartResponse:
    user_id = require_own_account(current_user, payload.user_id)
    service = LearningService()
    profile, resources, path, nodes = service.start_learning(
        db,
        user_id,
        payload.course_id,
        payload.requirement,
    )
    return LearningStartResponse(
        profile=to_profile_out(profile),
        resources=[to_resource_out(item) for item in resources],
        path=to_path_response(path, nodes),
        ml_trace=(service.last_ml_result or {}).get("agent_traces", []),
        retrieval_evidence=(service.last_ml_result or {}).get("retrieval_evidence", []),
        generation_quality=(service.last_ml_result or {}).get("generation_quality"),
    )


def _check_redis(redis_url: str) -> bool:
    try:
        import redis

        client = redis.Redis.from_url(redis_url, socket_connect_timeout=0.15, socket_timeout=0.15)
        return bool(client.ping())
    except Exception:
        return False


def to_user_out(user: User) -> UserOut:
    return UserOut(id=user.id, username=user.username, display_name=user.display_name, role=user.role)


def to_import_job_out(job: ImportJob) -> ImportJobOut:
    return ImportJobOut(
        id=job.id,
        course_id=job.course_id,
        user_id=job.user_id,
        source_type=job.source_type,
        filename=job.filename,
        status=job.status,
        message=job.message,
        result=job.result,
    )
