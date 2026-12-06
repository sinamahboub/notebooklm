"""Notebook service — business logic for notebooks (phases 1–2).

The API layer only validates input and maps errors to HTTP; everything
about notebooks lives here, against a plain SQLAlchemy session, so the
same logic is reusable from tests, scripts and later routers.
"""

import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Notebook, Source
from app.schemas.notebook import NotebookCreate, NotebookUpdate
from app.services.source_guide import build_summary, count_words, extract_keywords


class NotebookNotFoundError(LookupError):
    def __init__(self, notebook_id: int):
        super().__init__(f"Notebook {notebook_id} not found")
        self.notebook_id = notebook_id


def default_uploads_dir() -> Path:
    return get_settings().data_dir / "uploads"


class NotebookService:
    def __init__(self, db: Session, uploads_dir: Path | None = None):
        self.db = db
        self.uploads_dir = uploads_dir or default_uploads_dir()

    def create(self, data: NotebookCreate) -> Notebook:
        notebook = Notebook(
            title=data.title,
            description=data.description,
            color=data.color,
            pinned=data.pinned,
            custom_instruction=data.custom_instruction,
        )
        self.db.add(notebook)
        self.db.commit()
        self.db.refresh(notebook)
        return notebook

    def list(self, q: str | None = None, sort: str = "updated") -> list[Notebook]:
        """List notebooks, optionally filtered by text and sorted.

        ``q`` matches title or description; ``sort`` is one of
        ``updated`` (default), ``created`` or ``title``. Pinned
        notebooks always come first.
        """
        query = self.db.query(Notebook)
        if q:
            needle = f"%{q.strip()}%"
            query = query.filter(
                Notebook.title.like(needle) | Notebook.description.like(needle)
            )
        if sort == "title":
            query = query.order_by(
                Notebook.pinned.desc(), Notebook.title.asc(), Notebook.id.desc()
            )
        elif sort == "created":
            query = query.order_by(
                Notebook.pinned.desc(), Notebook.created_at.desc(), Notebook.id.desc()
            )
        else:
            query = query.order_by(
                Notebook.pinned.desc(), Notebook.updated_at.desc(), Notebook.id.desc()
            )
        return query.all()

    def get(self, notebook_id: int) -> Notebook:
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)
        return notebook

    def update(self, notebook_id: int, data: NotebookUpdate) -> Notebook:
        notebook = self.get(notebook_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(notebook, field, value)
        self.db.commit()
        self.db.refresh(notebook)
        return notebook

    def delete(self, notebook_id: int) -> None:
        notebook = self.get(notebook_id)
        # Collect uploaded files first: the cascade deletes the rows,
        # so afterwards no source references these files any more.
        stored_files = [s.file_path for s in notebook.sources if s.file_path]
        self.db.delete(notebook)
        self.db.commit()
        for stored in stored_files:
            still_used = (
                self.db.query(Source).filter(Source.file_path == stored).first()
            )
            if still_used is None:
                try:
                    (self.uploads_dir / stored).unlink(missing_ok=True)
                except OSError:
                    pass  # a missing file never blocks the delete

    def copy(self, notebook_id: int) -> Notebook:
        """Duplicate a notebook with all its sources (phase 2).

        Uploaded files are copied to new random names so deleting a
        source in one copy never removes the other copy's file.
        """
        original = self.get(notebook_id)
        clone = Notebook(
            title=f"{original.title} (کپی)",
            description=original.description,
            color=original.color,
            pinned=False,
            custom_instruction=original.custom_instruction,
        )
        self.db.add(clone)
        self.db.flush()  # assign clone.id before copying sources
        for source in original.sources:
            stored = source.file_path
            if stored:
                src_path = self.uploads_dir / stored
                if src_path.is_file():
                    new_name = f"{uuid.uuid4().hex}{Path(stored).suffix}"
                    (self.uploads_dir / new_name).write_bytes(src_path.read_bytes())
                    stored = new_name
                else:
                    stored = None  # original file gone; keep the text only
            self.db.add(
                Source(
                    notebook_id=clone.id,
                    kind=source.kind,
                    title=source.title,
                    content_text=source.content_text,
                    original_name=source.original_name,
                    file_path=stored,
                    selected=source.selected,
                    starred=source.starred,
                )
            )
        self.db.commit()
        self.db.refresh(clone)
        return clone

    def summary(self, notebook_id: int) -> dict:
        """Rule-based notebook summary from its selected sources.

        Counts sources and words, merges the top keywords, and takes
        the first sentences of the selected sources — no model call.
        """
        notebook = self.get(notebook_id)
        sources = (
            self.db.query(Source)
            .filter(Source.notebook_id == notebook_id)
            .order_by(Source.starred.desc(), Source.id.asc())
            .all()
        )
        selected = [s for s in sources if s.selected]
        combined = "\n\n".join(s.content_text for s in selected)
        return {
            "notebook_id": notebook.id,
            "source_count": len(sources),
            "selected_source_count": len(selected),
            "total_words": count_words(combined),
            "keywords": extract_keywords(combined),
            "summary": build_summary(combined) if combined.strip() else "",
        }
