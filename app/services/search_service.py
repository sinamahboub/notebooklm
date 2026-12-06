"""Global search service (phase 7).

One query searches notebooks (title/description), sources (title and
extracted text) and notes (title and content). The search term is
escaped before it goes into ``LIKE`` so ``%`` and ``_`` in the query
match literally, and every group is capped at 20 hits.
"""

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Note, Notebook, Source

MAX_HITS_PER_GROUP = 20
SNIPPET_RADIUS = 80


def _escape_like(term: str) -> str:
    """Escape LIKE wildcards so the term matches literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _snippet(text: str, term: str, radius: int = SNIPPET_RADIUS) -> str:
    """A short excerpt around the first match of ``term`` in ``text``."""
    if not text:
        return ""
    folded = text.lower()
    pos = folded.find(term.lower())
    if pos < 0:
        excerpt = text[: radius * 2].strip()
        return excerpt + ("…" if len(text) > radius * 2 else "")
    start = max(0, pos - radius)
    end = min(len(text), pos + len(term) + radius)
    excerpt = text[start:end].strip()
    if start > 0:
        excerpt = "…" + excerpt
    if end < len(text):
        excerpt += "…"
    return excerpt


class SearchService:
    def __init__(self, db: Session):
        self.db = db

    def search(self, q: str) -> dict:
        """Search notebooks, sources and notes for ``q`` (already trimmed)."""
        needle = f"%{_escape_like(q)}%"

        notebooks = (
            self.db.query(Notebook)
            .filter(
                or_(
                    Notebook.title.like(needle, escape="\\"),
                    Notebook.description.like(needle, escape="\\"),
                )
            )
            .order_by(Notebook.updated_at.desc(), Notebook.id.desc())
            .limit(MAX_HITS_PER_GROUP)
            .all()
        )
        notebook_hits = []
        for notebook in notebooks:
            matched_in = (
                "title"
                if q.lower() in (notebook.title or "").lower()
                else "description"
            )
            notebook_hits.append(
                {
                    "id": notebook.id,
                    "title": notebook.title,
                    "description": notebook.description,
                    "matched_in": matched_in,
                }
            )

        sources = (
            self.db.query(Source, Notebook.title)
            .join(Notebook, Source.notebook_id == Notebook.id)
            .filter(
                or_(
                    Source.title.like(needle, escape="\\"),
                    Source.content_text.like(needle, escape="\\"),
                )
            )
            .order_by(Source.updated_at.desc(), Source.id.desc())
            .limit(MAX_HITS_PER_GROUP)
            .all()
        )
        source_hits = []
        for source, notebook_title in sources:
            if q.lower() in (source.title or "").lower():
                snippet = source.title
            else:
                snippet = _snippet(source.content_text, q)
            source_hits.append(
                {
                    "id": source.id,
                    "notebook_id": source.notebook_id,
                    "notebook_title": notebook_title,
                    "title": source.title,
                    "kind": source.kind,
                    "snippet": snippet,
                }
            )

        notes = (
            self.db.query(Note, Notebook.title)
            .join(Notebook, Note.notebook_id == Notebook.id)
            .filter(
                or_(
                    Note.title.like(needle, escape="\\"),
                    Note.content.like(needle, escape="\\"),
                )
            )
            .order_by(Note.updated_at.desc(), Note.id.desc())
            .limit(MAX_HITS_PER_GROUP)
            .all()
        )
        note_hits = []
        for note, notebook_title in notes:
            if note.title and q.lower() in note.title.lower():
                snippet = note.title
            else:
                snippet = _snippet(note.content, q)
            note_hits.append(
                {
                    "id": note.id,
                    "notebook_id": note.notebook_id,
                    "notebook_title": notebook_title,
                    "title": note.title,
                    "snippet": snippet,
                }
            )

        return {
            "query": q,
            "notebooks": notebook_hits,
            "sources": source_hits,
            "notes": note_hits,
        }
