"""Text extractors for file sources (phase 2).

Every extractor takes raw bytes and returns plain text. The registry in
this module is the only entry point: callers pass the original file name
and the bytes, and the extension decides the extractor. EPUB is parsed
with the standard library only (a zip of XHTML); the other binary
formats use small pure-Python libraries (pypdf, python-docx,
python-pptx, openpyxl).
"""

from pathlib import Path

from app.extractors.epub import extract_epub
from app.extractors.errors import ExtractionError, UnsupportedFormatError
from app.extractors.office import extract_docx, extract_pptx, extract_xlsx
from app.extractors.pdf import extract_pdf
from app.extractors.text_formats import extract_csv, extract_plain_text

__all__ = [
    "ExtractionError",
    "SUPPORTED_EXTENSIONS",
    "UnsupportedFormatError",
    "extract_text_from_bytes",
    "extract_text_from_file",
]


SUPPORTED_EXTENSIONS = frozenset(
    {".pdf", ".txt", ".md", ".docx", ".pptx", ".xlsx", ".epub", ".csv"}
)

_EXTRACTORS = {
    ".txt": extract_plain_text,
    ".md": extract_plain_text,
    ".csv": extract_csv,
    ".pdf": extract_pdf,
    ".docx": extract_docx,
    ".pptx": extract_pptx,
    ".xlsx": extract_xlsx,
    ".epub": extract_epub,
}


def extract_text_from_bytes(filename: str, data: bytes) -> str:
    """Extract plain text from ``data`` using the extractor for its suffix."""
    suffix = Path(filename).suffix.lower()
    extractor = _EXTRACTORS.get(suffix)
    if extractor is None:
        raise UnsupportedFormatError(f"unsupported file format: {suffix or filename!r}")
    try:
        return extractor(data)
    except UnsupportedFormatError:
        raise
    except ExtractionError:
        raise
    except Exception as exc:  # corrupt file, bad zip, encrypted PDF, ...
        raise ExtractionError(f"could not extract text from {filename!r}: {exc}") from exc


def extract_text_from_file(path: Path) -> str:
    """Read ``path`` and extract its text (same registry as bytes)."""
    return extract_text_from_bytes(path.name, path.read_bytes())
