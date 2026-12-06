"""Sharing API — record and remove sharing roles (phase 7).

A share is only a recorded role (``viewer`` / ``editor``) for one
notebook; there is no real multi-user access in this local app. Setting
a role is idempotent: recording the same role twice returns the same
row. Changing the sharing itself is a write, so a request acting with
the viewer role gets 403 here too.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_editor_role
from app.core.database import get_db
from app.schemas.share import ShareCreate, ShareOut
from app.services.notebook_service import NotebookNotFoundError
from app.services.share_service import ShareNotFoundError, ShareService

router = APIRouter(prefix="/api/notebooks/{notebook_id}/shares", tags=["shares"])


def _service(db: Session = Depends(get_db)) -> ShareService:
    return ShareService(db)


@router.get("", response_model=list[ShareOut])
def list_shares(notebook_id: int, service: ShareService = Depends(_service)):
    try:
        return service.list_shares(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.post(
    "",
    response_model=ShareOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
def set_share(
    notebook_id: int,
    data: ShareCreate,
    service: ShareService = Depends(_service),
):
    try:
        return service.set_share(notebook_id, data.role)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.delete(
    "/{share_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_editor_role)],
)
def remove_share(
    notebook_id: int,
    share_id: int,
    service: ShareService = Depends(_service),
):
    try:
        service.remove_share(notebook_id, share_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except ShareNotFoundError:
        raise HTTPException(status_code=404, detail="اشتراک پیدا نشد")
    return None
