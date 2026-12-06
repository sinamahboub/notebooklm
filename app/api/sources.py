"""Sources API — text/file sources inside one notebook, plus the guide.

Phase 4 adds web pages, YouTube videos, photo notes (OCR), audio files
with a hand-written transcript, and web discovery.

Uploads are read in chunks and rejected above 20 MB before any parser
runs; a file whose bytes do not match its extension is rejected too.
Errors return a status code and a short Persian message, never a
traceback. Validation is a 422 from Pydantic; a missing notebook or
source is a 404.
"""

import functools
import inspect

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import require_editor_role
from app.core.database import get_db
from app.schemas.source import (
    DiscoveredSourceOut,
    SelectAllRequest,
    SourceCopyRequest,
    SourceDiscoverRequest,
    SourceGuideOut,
    SourceOut,
    SourceTextCreate,
    SourceUpdate,
    SourceUrlCreate,
)
from app.services.notebook_service import NotebookNotFoundError
from app.services.source_service import (
    MAX_UPLOAD_BYTES,
    FileTooLargeError,
    InvalidFileError,
    SourceNotFoundError,
    SourceService,
    UnsupportedFileError,
)

router = APIRouter(prefix="/api/notebooks/{notebook_id}/sources", tags=["sources"])


def _service(db: Session = Depends(get_db)) -> SourceService:
    return SourceService(db)


def _handle_errors(func):
    """Map service errors to HTTP for the endpoints below."""

    def _translate(exc: Exception):
        if isinstance(exc, NotebookNotFoundError):
            raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
        if isinstance(exc, SourceNotFoundError):
            raise HTTPException(status_code=404, detail="منبع پیدا نشد")
        if isinstance(exc, UnsupportedFileError):
            raise HTTPException(
                status_code=415, detail="این فرمت فایل پشتیبانی نمی‌شود"
            )
        if isinstance(exc, FileTooLargeError):
            raise HTTPException(
                status_code=413, detail="حجم فایل بیشتر از ۲۰ مگابایت است"
            )
        if isinstance(exc, InvalidFileError):
            raise HTTPException(status_code=422, detail=str(exc) or "فایل معتبر نیست")
        raise exc

    if inspect.iscoroutinefunction(func):

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as exc:
                _translate(exc)

        return async_wrapper

    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            _translate(exc)

    return sync_wrapper


@router.post(
    "/text",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
def create_text_source(
    notebook_id: int,
    data: SourceTextCreate,
    service: SourceService = Depends(_service),
):
    return service.create_text(notebook_id, data.title, data.text)


async def _read_upload_bytes(file: UploadFile) -> bytes:
    """Read an upload in chunks, rejecting it above 20 MB."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413, detail="حجم فایل بیشتر از ۲۰ مگابایت است"
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/web",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
def create_web_source(
    notebook_id: int,
    data: SourceUrlCreate,
    service: SourceService = Depends(_service),
):
    return service.create_web(notebook_id, data.url)


@router.post(
    "/youtube",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
def create_youtube_source(
    notebook_id: int,
    data: SourceUrlCreate,
    service: SourceService = Depends(_service),
):
    return service.create_youtube(notebook_id, data.url)


@router.post(
    "/image",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
async def upload_image_source(
    notebook_id: int,
    file: UploadFile,
    service: SourceService = Depends(_service),
):
    data = await _read_upload_bytes(file)
    if not file.filename:
        raise HTTPException(status_code=422, detail="نام فایل مشخص نیست")
    return service.create_image(notebook_id, file.filename, data)


@router.post(
    "/audio",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
async def upload_audio_source(
    notebook_id: int,
    file: UploadFile,
    transcript: str = Form(...),
    service: SourceService = Depends(_service),
):
    data = await _read_upload_bytes(file)
    if not file.filename:
        raise HTTPException(status_code=422, detail="نام فایل مشخص نیست")
    return service.create_audio(notebook_id, file.filename, data, transcript)


@router.post("/discover", response_model=list[DiscoveredSourceOut])
@_handle_errors
def discover_sources(
    notebook_id: int,
    data: SourceDiscoverRequest,
    service: SourceService = Depends(_service),
):
    return service.discover(notebook_id, data.query, data.depth)


@router.post(
    "/upload",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
async def upload_source(
    notebook_id: int,
    file: UploadFile,
    service: SourceService = Depends(_service),
):
    # Read in chunks so an oversized upload is rejected without loading
    # the whole body into memory first.
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413, detail="حجم فایل بیشتر از ۲۰ مگابایت است"
            )
        chunks.append(chunk)
    if not file.filename:
        raise HTTPException(status_code=422, detail="نام فایل مشخص نیست")
    return service.create_from_bytes(notebook_id, file.filename, b"".join(chunks))


@router.get("", response_model=list[SourceOut])
@_handle_errors
def list_sources(notebook_id: int, service: SourceService = Depends(_service)):
    return service.list_for_notebook(notebook_id)


@router.post("/select-all", dependencies=[Depends(require_editor_role)])
@_handle_errors
def select_all_sources(
    notebook_id: int,
    data: SelectAllRequest,
    service: SourceService = Depends(_service),
):
    updated = service.select_all(notebook_id, data.selected)
    return {"updated": updated, "selected": data.selected}


@router.get("/{source_id}", response_model=SourceOut)
@_handle_errors
def get_source(
    notebook_id: int, source_id: int, service: SourceService = Depends(_service)
):
    return service.get(notebook_id, source_id)


@router.get("/{source_id}/guide", response_model=SourceGuideOut)
@_handle_errors
def get_source_guide(
    notebook_id: int, source_id: int, service: SourceService = Depends(_service)
):
    return service.guide(notebook_id, source_id)


@router.post(
    "/{source_id}/copy",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
def copy_source(
    notebook_id: int,
    source_id: int,
    data: SourceCopyRequest,
    service: SourceService = Depends(_service),
):
    return service.copy_to_notebook(
        notebook_id, source_id, data.target_notebook_id
    )


@router.patch(
    "/{source_id}",
    response_model=SourceOut,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
def update_source(
    notebook_id: int,
    source_id: int,
    data: SourceUpdate,
    service: SourceService = Depends(_service),
):
    return service.update(
        notebook_id,
        source_id,
        title=data.title,
        selected=data.selected,
        starred=data.starred,
    )


@router.delete(
    "/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_editor_role)],
)
@_handle_errors
def delete_source(
    notebook_id: int, source_id: int, service: SourceService = Depends(_service)
):
    service.delete(notebook_id, source_id)
    return None
