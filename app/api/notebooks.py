"""Notebooks API — create/list/get/update/delete.

Errors return a status code and a short Persian message, never a
traceback. Validation (empty title, bad colour) is a 422 from Pydantic;
a missing notebook is a 404.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.notebook import NotebookCreate, NotebookOut, NotebookUpdate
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
def list_notebooks(service: NotebookService = Depends(_service)):
    return service.list()


@router.get("/{notebook_id}", response_model=NotebookOut)
def get_notebook(notebook_id: int, service: NotebookService = Depends(_service)):
    try:
        return service.get(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.patch("/{notebook_id}", response_model=NotebookOut)
def update_notebook(
    notebook_id: int,
    data: NotebookUpdate,
    service: NotebookService = Depends(_service),
):
    try:
        return service.update(notebook_id, data)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.delete("/{notebook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notebook(notebook_id: int, service: NotebookService = Depends(_service)):
    try:
        service.delete(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    return None
