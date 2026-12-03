"""Render the selected producer outputs from one shared document outline."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from html import escape
from textwrap import wrap
from typing import Any


@dataclass(frozen=True)
class ExportedFile:
    content: bytes
    filename: str
    media_type: str


def _lines(value: Any) -> list[str]:
    return [line.strip() for line in str(value or "").splitlines() if line.strip()]


def _outline(result: dict) -> list[tuple[str, list[str]]]:
    sections = []

    def add(title, lines):
        content = [str(line) for line in lines if line]
        if content:
            sections.append((title, content))

    add("学习要求", _lines(result.get("requirement")))
    lecture = result.get("lecture") or {}
    add("课程讲义", _lines(lecture.get("content") if isinstance(lecture, dict) else lecture))
    mind = result.get("mind_map") or {}
    add("知识结构", _lines(mind.get("content")) or [n.get("label") or n.get("title") for n in mind.get("nodes", [])])
    steps = (result.get("roadmap") or {}).get("nodes") or []
    add("学习路线", [" · ".join(filter(None, (s.get("title"), s.get("description")))) for s in steps])
    questions = []
    for index, question in enumerate(result.get("exercises") or [], 1):
        questions.append(f"{index}. {question.get('question') or question.get('prompt') or ''}")
        for option in question.get("options") or []:
            questions.append(option.get("text") or option.get("label") if isinstance(option, dict) else option)
        questions.extend([f"参考答案 · {question.get('answer') or ''}", question.get("analysis")])
    add("练习与答案", questions)
    for example in result.get("code_examples") or []:
        add("代码练习", [example.get("title"), example.get("explanation"), example.get("code")])
    reading = result.get("reading") or {}
    if isinstance(reading, dict):
        add("拓展阅读", [reading.get("title"), reading.get("content")])
    elif isinstance(reading, list):
        add("拓展阅读", [r.get("title") or r.get("content") if isinstance(r, dict) else r for r in reading])
    else:
        add("拓展阅读", _lines(reading))
    for field, title in (("datasets", "数据集"), ("videos", "视频与分镜")):
        entries = []
        for item in result.get(field) or []:
            entries.extend([item.get("title"), item.get("description"), item.get("url")])
            for scene in item.get("scenes") or []:
                entries.extend([scene.get("visual"), scene.get("narration")])
        add(title, entries)
    references = []
    for item in result.get("retrieval_evidence") or result.get("reused_resources") or []:
        references.extend(
            [
                item.get("title") or item.get("source_title"),
                item.get("snippet"),
                item.get("source_url") or item.get("url") or item.get("chunk_id"),
            ]
        )
    add("课程依据", references)
    review = result.get("review_cycle") or {}
    if review:
        add("质量复核", [f"复核轮次 · {review.get('attempts', 0)}", f"结果 · {review.get('status') or '未记录'}"])
    add(
        "生成记录",
        [
            " · ".join(str(t[k]) for k in ("agent", "action", "output") if t.get(k))
            for t in result.get("agent_traces") or []
        ],
    )
    return sections


class LearningResourceExportService:
    _MEDIA_TYPES = {
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "pdf": "application/pdf",
    }

    def export(self, result: dict[str, Any], file_format: str) -> ExportedFile:
        fmt = file_format.strip().lower()
        if fmt not in self._MEDIA_TYPES:
            raise ValueError("Supported export formats are docx, pptx and pdf")
        topic = str(result.get("topic") or "学习资料")
        title = f"{topic} · 学习资料"
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", topic).strip(" .-")[:80] or "学习资料"
        render = getattr(self, f"_render_{fmt}")
        return ExportedFile(render(title, _outline(result)), f"{filename}-个性化学习资源.{fmt}", self._MEDIA_TYPES[fmt])

    @staticmethod
    def _render_docx(title: str, sections: list) -> bytes:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.shared import Pt, RGBColor

        document = Document()
        for name in ("Normal", "Title", "Heading 1"):
            style = document.styles[name]
            style.font.name = "Microsoft YaHei"
            style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            style.font.color.rgb = RGBColor.from_string("264C3D")
        document.styles["Normal"].font.size = Pt(10.5)
        document.add_heading(title, 0)
        for label, lines in sections:
            document.add_heading(label, 1)
            for line in lines:
                document.add_paragraph(line)
        out = io.BytesIO()
        document.save(out)
        return out.getvalue()

    @staticmethod
    def _render_pptx(title: str, sections: list) -> bytes:
        from pptx import Presentation
        from pptx.util import Inches, Pt

        deck = Presentation()
        deck.slide_width, deck.slide_height = Inches(13.33), Inches(7.5)
        cover = deck.slides.add_slide(deck.slide_layouts[0])
        cover.shapes.title.text = title
        cover.placeholders[1].text = "LearnPilot"
        for label, lines in sections:
            points = [part for line in lines for row in line.splitlines() for part in wrap(row, width=55)]
            for offset in range(0, len(points), 6):
                slide = deck.slides.add_slide(deck.slide_layouts[1])
                slide.shapes.title.text = label
                frame = slide.placeholders[1].text_frame
                for index, point in enumerate(points[offset : offset + 6]):
                    p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
                    p.text = point
                    p.font.name, p.font.size, p.space_after = "Microsoft YaHei", Pt(18), Pt(7)
        out = io.BytesIO()
        deck.save(out)
        return out.getvalue()

    @staticmethod
    def _render_pdf(title: str, sections: list) -> bytes:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate

        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        ink = colors.HexColor("#264C3D")
        body = ParagraphStyle("Body", fontName="STSong-Light", fontSize=10.5, leading=17, wordWrap="CJK", spaceAfter=4)
        heading = ParagraphStyle("Heading", parent=body, fontSize=16, leading=22, spaceBefore=12, textColor=ink)
        cover = ParagraphStyle("Title", parent=heading, fontSize=24, leading=32, spaceAfter=10)
        story = [Paragraph(escape(title), cover)]
        for label, lines in sections:
            story.append(Paragraph(escape(label), heading))
            for line in lines:
                story.append(Paragraph(escape(line).replace("\n", "<br/>"), body))
        out = io.BytesIO()
        SimpleDocTemplate(out, pagesize=A4, title=title, leftMargin=20 * mm, rightMargin=20 * mm).build(story)
        return out.getvalue()


learning_resource_export_service = LearningResourceExportService()
