"""Note service — list notes and convert a note into a source (phase 7).

Notes are written by the user or saved from a chat answer (phase 3).
Converting a note turns it into a citable text source: a new source is
created from the note's title and content and the note itself is
removed, so the same text does not live in two places.
"""

from sqlalchemy.orm import Session

from app.core.security import clean_content_text, clean_text
from app.models import Note, Notebook, Source
from app.services.notebook_service import NotebookNotFoundError


class NoteNotFoundError(LookupError):
    def __init__(self, note_id: int):
        super().__init__(f"Note {note_id} not found")
        self.note_id = note_id


class NoteService:
    def __init__(self, db: Session):
        self.db = db

    def _get_notebook(self, notebook_id: int) -> Notebook:
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)
        return notebook

    def _get_note(self, notebook_id: int, note_id: int) -> Note:
        self._get_notebook(notebook_id)
        note = (
            self.db.query(Note)
            .filter(Note.id == note_id, Note.notebook_id == notebook_id)
            .first()
        )
        if note is None:
            raise NoteNotFoundError(note_id)
        return note

    def list_notes(self, notebook_id: int) -> list[Note]:
        self._get_notebook(notebook_id)
        return (
            self.db.query(Note)
            .filter(Note.notebook_id == notebook_id)
            .order_by(Note.updated_at.desc(), Note.id.desc())
            .all()
        )

    def convert_to_source(self, notebook_id: int, note_id: int) -> Source:
        """Turn a note into a text source and remove the note."""
        note = self._get_note(notebook_id, note_id)
        title = clean_text(note.title or "", max_length=200)
        if not title:
            first_line = (note.content or "").split("\n", 1)[0].strip()
            title = clean_text(first_line[:200], max_length=200) or "یادداشت"
        source = Source(
            notebook_id=notebook_id,
            kind="text",
            title=title,
            content_text=clean_content_text(note.content),
        )
        self.db.add(source)
        self.db.delete(note)
        self.db.commit()
        self.db.refresh(source)
        return source
