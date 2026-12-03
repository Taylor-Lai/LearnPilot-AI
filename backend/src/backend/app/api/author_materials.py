from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from python_multipart.exceptions import MultipartParseError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from backend.app.core.database import get_db
from backend.app.core.security import get_current_user
from backend.app.models import User
from backend.app.models.course_upload import CourseUpload
from backend.app.services.material_parser import MAX_UPLOAD, clean_filename, parse_material
from backend.app.services.publication import published_material_owner

router = APIRouter(tags=["course materials"])


@router.post("/api/author/materials/parse")
async def upload_material(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "请以文件表单上传资料")
    # Bound even chunked requests before asking the multipart parser to allocate temporary files.
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_UPLOAD + 64 * 1024:
            raise HTTPException(413, "每份资料最大 8 MiB")
        body.extend(chunk)

    async def chunks():
        yield bytes(body)
        yield b""

    try:
        form = await MultiPartParser(request.headers, chunks(), max_files=1, max_fields=0).parse()
    except (MultiPartException, MultipartParseError) as error:
        raise HTTPException(422, "请使用有效的文件表单，每次上传一份资料") from error
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "请选择要上传的资料")
        filename = clean_filename(file.filename or "")
        data = await file.read(MAX_UPLOAD + 1)
    finally:
        await form.close()
    return await run_in_threadpool(_store_material, db, user.id, filename, data)


def _store_material(db: Session, owner_id: int, filename: str, data: bytes) -> dict:
    text, media_type = parse_material(filename, data)
    key = uuid4().hex
    upload = CourseUpload(id=key, owner_id=owner_id, filename=filename, media_type=media_type, content=data)
    db.add(upload)
    db.commit()
    return {"id": key, "filename": filename, "title": PurePosixPath(filename).stem[:200], "text": text}


@router.get("/api/catalog/courses/{slug}/materials/{material_id}/download")
def download_published_material(slug: str, material_id: str, db: Session = Depends(get_db)):
    owner = published_material_owner(db, slug, material_id)
    if owner is None:
        raise HTTPException(404, "当前课程版本没有这份原件")
    upload = db.query(CourseUpload).filter_by(id=material_id, owner_id=owner).first()
    if upload is None:
        raise HTTPException(404, "当前课程版本没有这份原件")
    return Response(
        upload.content,
        media_type=upload.media_type,
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(upload.filename, safe=""),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
