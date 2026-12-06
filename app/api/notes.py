"""Notes API — list notes and convert a note into a source (phase 7).

Notes are created from chat answers (phase 3). Converting a note
creates a citable text source from it and removes the note itself.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_editor_role
from app.core.database import get_db
from app.schemas.chat import NoteOut
from app.schemas.source import SourceOut
from app.services.note_service import NoteNotFoundError, NoteService
from app.services.notebook_service import NotebookNotFoundError

router = APIRouter(prefix="/api/notebooks/{notebook_id}/notes", tags=["notes"])


def _service(db: Session = Depends(get_db)) -> NoteService:
    return NoteService(db)


@router.get("", response_model=list[NoteOut])
def list_notes(notebook_id: int, service: NoteService = Depends(_service)):
    try:
        return service.list_notes(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.post(
    "/{note_id}/to-source",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
def convert_note_to_source(
    notebook_id: int,
    note_id: int,
    service: NoteService = Depends(_service),
):
    try:
        return service.convert_to_source(notebook_id, note_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except NoteNotFoundError:
        raise HTTPException(status_code=404, detail="یادداشت پیدا نشد")
