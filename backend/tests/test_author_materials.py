from io import BytesIO

import pytest
from docx import Document
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token
from backend.app.main import app
from backend.app.models import User
from backend.app.services.material_parser import MAX_TEXT, MAX_UPLOAD, parse_material


def test_docx_paragraphs_and_table_follow_reading_order():
    doc = Document()
    doc.add_paragraph("田野记录")
    row = doc.add_table(rows=1, cols=2).rows[0]
    row.cells[0].text = "地点"
    row.cells[1].text = "山谷"
    doc.add_paragraph("复核")
    data = BytesIO()
    doc.save(data)
    text, _ = parse_material("表格.docx", data.getvalue())
    assert text.split("\n\n") == ["田野记录", "地点 | 山谷", "复核"]


def test_pdf_pages_and_scanned_or_password_protected_documents():
    data = BytesIO()
    canvas = Canvas(data)
    for sentence in ["Read the map", "Compare the scales"]:
        canvas.drawString(30, 700, sentence)
        canvas.showPage()
    canvas.save()
    assert parse_material("地图.pdf", data.getvalue())[0] == "Read the map\n\nCompare the scales"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    for password in [None, "private"]:
        data = BytesIO()
        if password:
            writer.encrypt(password)
        writer.write(data)
        with pytest.raises(HTTPException) as error:
            parse_material("扫描件.pdf", data.getvalue())
        assert error.value.status_code == 422


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "gb18030"])
def test_text_encodings(encoding):
    assert parse_material("资料.MD", "# 音律\r\n节拍".encode(encoding)) == ("# 音律\n节拍", "text/markdown")


@pytest.mark.parametrize(
    "name,data,status",
    [
        ("empty.txt", b"", 422),
        ("binary.txt", b"\0\1\2", 422),
        ("broken.docx", b"wrong", 422),
        ("wrong.pdf", b"plain text", 422),
        ("large.txt", b"a" * (MAX_TEXT + 1), 413),
        ("other.bin", b"text", 415),
    ],
    ids=["empty", "binary", "bad-docx", "bad-pdf", "too-long", "unsupported"],
)
def test_file_errors(name, data, status):
    with pytest.raises(HTTPException) as error:
        parse_material(name, data)
    assert error.value.status_code == status


def test_upload_is_authenticated_and_original_is_scoped_to_owner_and_live_snapshot():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    with sessions.begin() as db:
        author, other = User(username="author"), User(username="other")
        db.add_all([author, other])
        db.flush()
        headers = [{"Authorization": f"Bearer {create_access_token(u)}"} for u in (author, other)]

    def database():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = database
    try:
        client = TestClient(app)
        url = "/api/author/materials/parse"
        doc = {"file": ("lecture.md", b"# A source")}
        assert client.post(url, files=doc).status_code == 401
        assert (
            client.post(url, headers=headers[0], files={"file": ("big.txt", b"a" * (MAX_UPLOAD + 1))}).status_code
            == 413
        )
        bad_form = client.post(
            url, headers={**headers[0], "content-type": "multipart/form-data; boundary=unused"}, content=b"oops"
        )
        assert bad_form.status_code == 422
        parsed = client.post(url, headers=headers[0], files=doc)
        assert parsed.is_success
        material = parsed.json()
        for index, auth in enumerate(headers):
            base = "/api/author/courses"
            course = client.post(base, headers=auth, json={"title": "读谱", "subject": "音乐"}).json()
            endpoint = f"{base}/{course['id']}"
            chapter = {
                "id": "reading",
                "title": "读谱",
                "body": "先读拍号",
                "materials": [material],
                "points": [{"id": "meter", "name": "拍号"}],
                "questions": [
                    {"id": "q", "point_id": "meter", "stem": "选择拍号", "options": ["3/4", "C"], "answer": 0}
                ],
            }
            download = f"/api/catalog/courses/{course['slug']}/materials/{material['id']}/download"
            assert client.get(download).status_code == 404
            draft = {**course["draft"], "chapters": [chapter]}
            state = client.put(endpoint, headers=auth, json={"revision": course["revision"], "draft": draft}).json()
            state = client.post(endpoint + "/publish", headers=auth, json={"revision": state["revision"]}).json()
            response = client.get(download)
            if index == 1:
                assert response.status_code == 404
                continue
            assert response.content == b"# A source"
            assert response.headers["content-disposition"].startswith("attachment;")
            chapter["materials"] = []
            saved = client.put(endpoint, headers=auth, json={"revision": state["revision"], "draft": draft}).json()
            assert client.get(download).status_code == 200
            changed = client.post(endpoint + "/publish", headers=auth, json={"revision": saved["revision"]}).json()
            assert client.get(download).status_code == 404
            restored = client.post(
                endpoint + "/rollback", headers=auth, json={"revision": changed["revision"], "version": 1}
            )
            assert restored.is_success and client.get(download).content == b"# A source"
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
