"""Extract editable course text without rendering embedded document content."""

import codecs
import io
import re
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.table import Table
from fastapi import HTTPException
from pypdf import PdfReader

MAX_UPLOAD = 8 * 1024 * 1024
MAX_TEXT = 500_000
TYPES = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
}


def clean_filename(value: str) -> str:
    name = PurePosixPath(value.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if not name or len(name) > 255:
        raise HTTPException(422, "请使用长度在 1 至 255 字符之间的文件名")
    return name


def _plain(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


def _docx(data: bytes):
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 2048 or sum(e.file_size for e in entries) > 48 * 1024 * 1024:
            raise HTTPException(413, "Word 文档解压后过大，请按章节拆分再上传")
        if "word/document.xml" not in archive.namelist():
            raise BadZipFile("Missing Word document")
    for block in Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                yield " | ".join(cell.text for cell in row.cells)
        else:
            yield block.text


def _pdf(data: bytes):
    if not data.startswith(b"%PDF-"):
        raise ValueError("Missing PDF header")
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise HTTPException(422, "请先移除 PDF 密码，再上传文档")
    if len(reader.pages) > 300:
        raise HTTPException(413, "单份 PDF 最多 300 页，请按章节拆分后上传")
    for page in reader.pages:
        yield page.extract_text() or ""


def parse_material(filename: str, data: bytes) -> tuple[str, str]:
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in TYPES:
        raise HTTPException(415, "请选择 TXT、Markdown、DOCX 或 PDF 文件")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "每份资料最大 8 MiB，请按章节拆分后上传")
    if not data:
        raise HTTPException(422, "文件为空，请选择有正文的资料")
    pieces = []
    length = 0
    try:
        if suffix == ".pdf":
            blocks = _pdf(data)
        elif suffix == ".docx":
            blocks = _docx(data)
        else:
            blocks = [_plain(data)]
        for block in blocks:
            block = block.replace("\r\n", "\n").replace("\r", "\n").strip()
            if not block:
                continue
            if re.search(r"[\x00-\x08\x0e-\x1f\x7f]", block):
                raise ValueError("Contains binary data")
            length += len(block) + (2 if pieces else 0)
            if length > MAX_TEXT:
                raise HTTPException(413, "单份资料最多 50 万字符，请按章节拆分后上传")
            pieces.append(block)
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(422, "无法读取这份资料，请检查文件格式，或另存为 TXT 后上传") from error
    if not pieces:
        raise HTTPException(422, "未提取到正文。扫描件请先识别文字，再上传可选中文字的 PDF 或文本")
    return "\n\n".join(pieces), TYPES[suffix]
