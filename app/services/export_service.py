"""Notebook Markdown export (phase 7).

Renders one notebook — its sources, notes, chat history and Studio
outputs — as a single Markdown document the user can download. The
export is complete and textual: sources keep their full extracted
text, and every Studio output is included as a fenced JSON block so
nothing is lost in translation.
"""

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import ChatMessage, Note, Notebook, Source, StudioOutput
from app.models.studio_output import STUDIO_KIND_LABELS
from app.services.notebook_service import NotebookNotFoundError


def _heading(level: int, text: str) -> str:
    return f"{'#' * level} {text}"


class ExportService:
    def __init__(self, db: Session):
        self.db = db

    def render_markdown(self, notebook_id: int) -> str:
        """Build the full Markdown export of one notebook."""
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)

        sources = (
            self.db.query(Source)
            .filter(Source.notebook_id == notebook_id)
            .order_by(Source.id.asc())
            .all()
        )
        notes = (
            self.db.query(Note)
            .filter(Note.notebook_id == notebook_id)
            .order_by(Note.id.asc())
            .all()
        )
        messages = (
            self.db.query(ChatMessage)
            .filter(ChatMessage.notebook_id == notebook_id)
            .order_by(ChatMessage.id.asc())
            .all()
        )
        outputs = (
            self.db.query(StudioOutput)
            .filter(StudioOutput.notebook_id == notebook_id)
            .order_by(StudioOutput.id.asc())
            .all()
        )

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines: list[str] = []
        lines.append(_heading(1, notebook.title))
        lines.append("")
        if notebook.description:
            lines.append(notebook.description)
            lines.append("")
        lines.append(
            f"خروجی Markdown دفترچه «{notebook.title}» — ساخته‌شده {now} "
            f"با NotebookLM محلی. {len(sources)} منبع، {len(notes)} یادداشت، "
            f"{len(messages)} پیام چت، {len(outputs)} خروجی استودیو."
        )
        lines.append("")

        lines.append(_heading(2, "منابع"))
        lines.append("")
        if not sources:
            lines.append("هنوز منبعی اضافه نشده است.")
            lines.append("")
        for source in sources:
            lines.append(_heading(3, source.title))
            lines.append("")
            lines.append(f"نوع: {source.kind} — انتخاب‌شده برای چت: "
                         f"{'بله' if source.selected else 'خیر'}"
                         + (" — نشان‌شده" if source.starred else ""))
            lines.append("")
            lines.append(source.content_text or "(بدون متن)")
            lines.append("")

        lines.append(_heading(2, "یادداشت‌ها"))
        lines.append("")
        if not notes:
            lines.append("هنوز یادداشتی نیست.")
            lines.append("")
        for note in notes:
            if note.title:
                lines.append(_heading(3, note.title))
                lines.append("")
            lines.append(note.content)
            lines.append("")

        lines.append(_heading(2, "تاریخچه چت"))
        lines.append("")
        if not messages:
            lines.append("هنوز گفت‌وگویی نیست.")
            lines.append("")
        for message in messages:
            who = "تو" if message.role == "user" else "دفترچه"
            lines.append(f"**{who}:** {message.content}")
            lines.append("")

        lines.append(_heading(2, "خروجی‌های استودیو"))
        lines.append("")
        if not outputs:
            lines.append("هنوز خروجی‌ای ساخته نشده است.")
            lines.append("")
        for output in outputs:
            label = STUDIO_KIND_LABELS.get(output.kind, output.kind)
            lines.append(_heading(3, f"{label} — {output.title}"))
            lines.append("")
            if output.custom_instruction:
                lines.append(f"دستور دلخواه: {output.custom_instruction}")
                lines.append("")
            lines.append("```json")
            lines.append(
                json.dumps(output.content, ensure_ascii=False, indent=2)
            )
            lines.append("```")
            lines.append("")

        return "\n".join(lines)
