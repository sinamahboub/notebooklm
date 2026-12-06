"""PDF extractor (pypdf, pure Python).

Only the text layer is read: a scanned PDF with no embedded text
returns an empty string, which the caller stores as-is (OCR lands in
phase 4) instead of failing the upload.
"""

import io

from pypdf import PdfReader

from app.extractors.errors import ExtractionError


def extract_pdf(data: bytes) -> str:
    if not data.startswith(b"%PDF"):
        raise ExtractionError("not a PDF file (missing %PDF header)")
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ExtractionError("encrypted PDFs are not supported")
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text.strip())
    return "\n\n".join(pages).strip()
