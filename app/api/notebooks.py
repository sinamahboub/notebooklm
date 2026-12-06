"""Notebooks API — create/list/get/update/delete/copy, plus summary.

List supports ``q`` (search in title/description) and ``sort``
(updated/created/title). Errors return a status code and a short
Persian message, never a traceback. Validation (empty title, bad
colour) is a 422 from Pydantic; a missing notebook is a 404.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import require_editor_role
from app.core.database import get_db
from app.schemas.notebook import (
    NotebookCreate,
    NotebookOut,
    NotebookSummaryOut,
    NotebookUpdate,
)
from app.services.export_service import ExportService
from app.services.notebook_service import NotebookNotFoundError, NotebookService

router = APIRouter(prefix="/api/notebooks", tags=["notebooks"])


def _service(db: Session = Depends(get_db)) -> NotebookService:
    return NotebookService(db)


@router.post("", response_model=NotebookOut, status_code=status.HTTP_201_CREATED)
def create_notebook(
    data: NotebookCreate, service: NotebookService = Depends(_service)
):
    return service.create(data)


@router.get("", response_model=list[NotebookOut])
def list_notebooks(
    q: str | None = Query(default=None, max_length=200),
    sort: str = Query(default="updated", pattern="^(updated|created|title)$"),
    service: NotebookService = Depends(_service),
):
    return service.list(q=q, sort=sort)


@router.get("/{notebook_id}", response_model=NotebookOut)
def get_notebook(notebook_id: int, service: NotebookService = Depends(_service)):
    try:
        return service.get(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.get("/{notebook_id}/summary", response_model=NotebookSummaryOut)
def get_notebook_summary(
    notebook_id: int, service: NotebookService = Depends(_service)
):
    try:
        return service.summary(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.get("/{notebook_id}/export.md")
def export_notebook_markdown(
    notebook_id: int, db: Session = Depends(get_db)
):
    """Download the whole notebook (sources, notes, chat, Studio) as Markdown."""
    try:
        markdown = ExportService(db).render_markdown(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="notebook-{notebook_id}.md"'
            )
        },
    )


@router.post(
    "/{notebook_id}/copy",
    response_model=NotebookOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
def copy_notebook(notebook_id: int, service: NotebookService = Depends(_service)):
    try:
        return service.copy(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.patch(
    "/{notebook_id}",
    response_model=NotebookOut,
    dependencies=[Depends(require_editor_role)],
)
def update_notebook(
    notebook_id: int,
    data: NotebookUpdate,
    service: NotebookService = Depends(_service),
):
    try:
        return service.update(notebook_id, data)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.delete(
    "/{notebook_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_editor_role)],
)
def delete_notebook(notebook_id: int, service: NotebookService = Depends(_service)):
    try:
        service.delete(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    return None
