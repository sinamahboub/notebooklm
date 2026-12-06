"""Source service — business logic for sources (phases 2 + 4).

Covers pasted text and the 8 file formats, plus source management
(rename, star, select, select-all/none, delete). Uploaded files are
stored under ``data/uploads`` with a random name — the original name is
kept only as a label — and are removed from disk when their source is
deleted and no other source references the same file.

Phase 4 adds web pages, YouTube videos (metadata + subtitles only,
never the video file), photo notes via local Tesseract OCR, audio
files with a hand-written transcript, and web discovery (fast/deep
rule-based search whose candidates are added through the web path).
"""

import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    MAX_TEXT_LENGTH,
    clean_content_text,
    clean_text,
    is_safe_filename,
    sanitize_filename,
)
from app.extractors import (
    SUPPORTED_EXTENSIONS,
    ExtractionError,
    UnsupportedFormatError,
    extract_text_from_bytes,
)
from app.extractors.discovery import search_web
from app.extractors.ocr import SUPPORTED_IMAGE_EXTENSIONS, extract_text_from_image
from app.extractors.web import fetch_web_page
from app.extractors.youtube import fetch_youtube
from app.models import Notebook, Source
from app.services.notebook_service import NotebookNotFoundError
from app.services.source_guide import build_guide

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB per file (local app, tight RAM)

# Magic bytes checked before any parser touches the file.
_MAGIC_CHECKS = {
    ".pdf": b"%PDF",
    ".docx": b"PK\x03\x04",
    ".pptx": b"PK\x03\x04",
    ".xlsx": b"PK\x03\x04",
    ".epub": b"PK\x03\x04",
}

SUPPORTED_AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".ogg", ".flac"})


def _is_audio_bytes(suffix: str, data: bytes) -> bool:
    """True when ``data`` looks like the audio format ``suffix`` claims."""
    if suffix == ".mp3":
        return data.startswith(b"ID3") or data[:2] == b"\xff\xfb"
    if suffix == ".wav":
        return data.startswith(b"RIFF") and data[8:12] == b"WAVE"
    if suffix == ".m4a":
        return len(data) > 12 and data[4:8] == b"ftyp"
    if suffix == ".ogg":
        return data.startswith(b"OggS")
    if suffix == ".flac":
        return data.startswith(b"fLaC")
    return False


class SourceNotFoundError(LookupError):
    def __init__(self, source_id: int):
        super().__init__(f"Source {source_id} not found")
        self.source_id = source_id


class UnsupportedFileError(ValueError):
    pass


class FileTooLargeError(ValueError):
    pass


class InvalidFileError(ValueError):
    pass


def default_uploads_dir() -> Path:
    return get_settings().data_dir / "uploads"


class SourceService:
    def __init__(self, db: Session, uploads_dir: Path | None = None):
        self.db = db
        self.uploads_dir = uploads_dir or default_uploads_dir()

    # -- helpers ---------------------------------------------------------
    def _get_notebook(self, notebook_id: int) -> Notebook:
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)
        return notebook

    def _get_source(self, notebook_id: int, source_id: int) -> Source:
        self._get_notebook(notebook_id)
        source = (
            self.db.query(Source)
            .filter(Source.id == source_id, Source.notebook_id == notebook_id)
            .first()
        )
        if source is None:
            raise SourceNotFoundError(source_id)
        return source

    def _save(self, source: Source) -> Source:
        self.db.add(source)
        self.db.commit()
        self.db.refresh(source)
        return source

    def _store_upload(self, suffix: str, data: bytes) -> str:
        """Store ``data`` under a random name; returns the stored name."""
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}{suffix}"
        (self.uploads_dir / stored_name).write_bytes(data)
        return stored_name

    # -- create ----------------------------------------------------------
    def create_text(self, notebook_id: int, title: str, text: str) -> Source:
        """Add pasted text as a source (kind ``text``)."""
        self._get_notebook(notebook_id)
        cleaned = clean_content_text(text)
        if not cleaned:
            raise InvalidFileError("متن منبع خالی است")
        source = Source(
            notebook_id=notebook_id,
            kind="text",
            title=clean_text(title, max_length=200),
            content_text=cleaned,
        )
        return self._save(source)

    def create_from_bytes(
        self, notebook_id: int, filename: str, data: bytes
    ) -> Source:
        """Validate, store and extract one uploaded file (kind ``file``)."""
        self._get_notebook(notebook_id)
        if len(data) > MAX_UPLOAD_BYTES:
            raise FileTooLargeError(
                f"file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB"
            )
        if not is_safe_filename(filename):
            raise InvalidFileError("نام فایل معتبر نیست")
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise UnsupportedFileError(f"unsupported file format: {suffix or filename!r}")
        magic = _MAGIC_CHECKS.get(suffix)
        if magic is not None and not data.startswith(magic):
            raise InvalidFileError("محتوای فایل با پسوند آن همخوانی ندارد")
        try:
            content = extract_text_from_bytes(filename, data)
        except UnsupportedFormatError as exc:
            raise UnsupportedFileError(str(exc)) from exc
        except ExtractionError as exc:
            raise InvalidFileError(str(exc)) from exc
        content = clean_content_text(content)

        stored_name = self._store_upload(suffix, data)
        source = Source(
            notebook_id=notebook_id,
            kind="file",
            title=clean_text(Path(filename).stem, max_length=200) or stored_name,
            content_text=content,
            original_name=sanitize_filename(filename),
            file_path=stored_name,
        )
        return self._save(source)

    def create_web(self, notebook_id: int, url: str) -> Source:
        """Fetch a public web page as a source (kind ``web``)."""
        self._get_notebook(notebook_id)
        try:
            page = fetch_web_page(url)
        except ExtractionError as exc:
            raise InvalidFileError(str(exc)) from exc
        content = clean_content_text(page["text"])
        if not content:
            raise InvalidFileError("متنی در این صفحه پیدا نشد")
        source = Source(
            notebook_id=notebook_id,
            kind="web",
            title=clean_text(page["title"], max_length=200) or page["url"],
            content_text=content,
            original_name=page["url"],
        )
        return self._save(source)

    def create_youtube(self, notebook_id: int, url: str) -> Source:
        """Add a YouTube video as a source (kind ``youtube``).

        Only the title, description and subtitles are stored — the
        video file itself is never downloaded.
        """
        self._get_notebook(notebook_id)
        try:
            video = fetch_youtube(url)
        except ExtractionError as exc:
            raise InvalidFileError(str(exc)) from exc
        content = clean_content_text(video["text"])
        if not content:
            raise InvalidFileError("متنی از این ویدیو به دست نیامد")
        source = Source(
            notebook_id=notebook_id,
            kind="youtube",
            title=clean_text(video["title"], max_length=200) or video["url"],
            content_text=content,
            original_name=video["url"],
        )
        return self._save(source)

    def create_image(
        self, notebook_id: int, filename: str, data: bytes
    ) -> Source:
        """OCR a photo note and store it as a source (kind ``image``)."""
        self._get_notebook(notebook_id)
        if len(data) > MAX_UPLOAD_BYTES:
            raise FileTooLargeError(
                f"file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB"
            )
        if not is_safe_filename(filename):
            raise InvalidFileError("نام فایل معتبر نیست")
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_IMAGE_EXTENSIONS:
            raise UnsupportedFileError(f"unsupported image format: {suffix or filename!r}")
        try:
            content = extract_text_from_image(data)
        except ExtractionError as exc:
            raise InvalidFileError(str(exc)) from exc
        content = clean_content_text(content)
        if not content:
            raise InvalidFileError("متنی در این عکس پیدا نشد")

        stored_name = self._store_upload(suffix, data)
        source = Source(
            notebook_id=notebook_id,
            kind="image",
            title=clean_text(Path(filename).stem, max_length=200) or stored_name,
            content_text=content,
            original_name=sanitize_filename(filename),
            file_path=stored_name,
        )
        return self._save(source)

    def create_audio(
        self, notebook_id: int, filename: str, data: bytes, transcript: str
    ) -> Source:
        """Store an audio file with its hand-written transcript.

        There is no automatic transcription (the 0.5B local model and
        3.2 GB of RAM rule it out) — the transcript the user types is
        the source text, exactly like the Space version.
        """
        self._get_notebook(notebook_id)
        if len(data) > MAX_UPLOAD_BYTES:
            raise FileTooLargeError(
                f"file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB"
            )
        if not is_safe_filename(filename):
            raise InvalidFileError("نام فایل معتبر نیست")
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_AUDIO_EXTENSIONS:
            raise UnsupportedFileError(f"unsupported audio format: {suffix or filename!r}")
        if not _is_audio_bytes(suffix, data):
            raise InvalidFileError("محتوای فایل با پسوند آن همخوانی ندارد")
        content = clean_content_text(transcript)
        if not content:
            raise InvalidFileError("متن پیاده‌شده صوت خالی است")

        stored_name = self._store_upload(suffix, data)
        source = Source(
            notebook_id=notebook_id,
            kind="audio",
            title=clean_text(Path(filename).stem, max_length=200) or stored_name,
            content_text=content,
            original_name=sanitize_filename(filename),
            file_path=stored_name,
        )
        return self._save(source)

    def discover(
        self, notebook_id: int, query: str, depth: str = "fast"
    ) -> list[dict]:
        """Rule-based web discovery; returns candidates, stores nothing."""
        self._get_notebook(notebook_id)
        try:
            return search_web(query, depth=depth)
        except ExtractionError as exc:
            raise InvalidFileError(str(exc)) from exc

    # -- read ------------------------------------------------------------
    def list_for_notebook(self, notebook_id: int) -> list[Source]:
        self._get_notebook(notebook_id)
        return (
            self.db.query(Source)
            .filter(Source.notebook_id == notebook_id)
            .order_by(Source.starred.desc(), Source.updated_at.desc(), Source.id.desc())
            .all()
        )

    def get(self, notebook_id: int, source_id: int) -> Source:
        return self._get_source(notebook_id, source_id)

    def guide(self, notebook_id: int, source_id: int) -> dict:
        """Rule-based source guide: summary, key points, keywords, TOC."""
        source = self._get_source(notebook_id, source_id)
        return build_guide(source.content_text)

    # -- update ----------------------------------------------------------
    def update(
        self,
        notebook_id: int,
        source_id: int,
        title: str | None = None,
        selected: bool | None = None,
        starred: bool | None = None,
    ) -> Source:
        source = self._get_source(notebook_id, source_id)
        if title is not None:
            cleaned = clean_text(title, max_length=200)
            if not cleaned:
                raise InvalidFileError("عنوان منبع خالی است")
            source.title = cleaned
        if selected is not None:
            source.selected = selected
        if starred is not None:
            source.starred = starred
        return self._save(source)

    def select_all(self, notebook_id: int, selected: bool) -> int:
        """Select (or deselect) every source of a notebook; returns count."""
        self._get_notebook(notebook_id)
        count = (
            self.db.query(Source)
            .filter(Source.notebook_id == notebook_id)
            .update({"selected": selected})
        )
        self.db.commit()
        return count

    # -- copy ----------------------------------------------------------
    def copy_to_notebook(
        self, notebook_id: int, source_id: int, target_notebook_id: int
    ) -> Source:
        """Copy a source into another notebook (phase 7).

        An uploaded file is copied to a new random name so deleting the
        source in one notebook never removes the other notebook's file.
        """
        source = self._get_source(notebook_id, source_id)
        self._get_notebook(target_notebook_id)
        stored = source.file_path
        if stored:
            src_path = self.uploads_dir / stored
            if src_path.is_file():
                new_name = f"{uuid.uuid4().hex}{Path(stored).suffix}"
                (self.uploads_dir / new_name).write_bytes(src_path.read_bytes())
                stored = new_name
            else:
                stored = None  # original file gone; keep the text only
        copy = Source(
            notebook_id=target_notebook_id,
            kind=source.kind,
            title=source.title,
            content_text=source.content_text,
            original_name=source.original_name,
            file_path=stored,
            selected=source.selected,
            starred=source.starred,
        )
        return self._save(copy)

    # -- delete ----------------------------------------------------------
    def delete(self, notebook_id: int, source_id: int) -> None:
        source = self._get_source(notebook_id, source_id)
        stored = source.file_path
        self.db.delete(source)
        self.db.commit()
        if stored:
            still_used = (
                self.db.query(Source).filter(Source.file_path == stored).first()
            )
            if still_used is None:
                try:
                    (self.uploads_dir / stored).unlink(missing_ok=True)
                except OSError:
                    pass  # a missing file never blocks the delete
