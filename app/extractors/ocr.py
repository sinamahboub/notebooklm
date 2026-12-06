"""Photo-note OCR extractor (phase 4).

Runs the local ``tesseract`` binary (installed by Sina, v5.5.0 with
``eng`` + ``fas``) on image bytes via stdin — no temporary files, no
network. When the binary is missing the error says so in Persian
instead of failing silently; an image with no readable text is an
error too, so an empty source is never stored.
"""

import shutil
import subprocess

from app.extractors.errors import ExtractionError

SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})


def detect_image_format(data: bytes) -> str | None:
    """Return ``png``/``jpeg``/``webp`` for known image bytes, else None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    return None


def extract_text_from_image(data: bytes, lang: str = "fas+eng") -> str:
    """OCR ``data`` with Tesseract and return the recognised text."""
    if detect_image_format(data) is None:
        raise ExtractionError("فایل عکس معتبر نیست (PNG، JPEG یا WebP)")
    tesseract = shutil.which("tesseract")
    if tesseract is None:
        raise ExtractionError(
            "برنامه Tesseract روی سیستم نصب نیست؛ "
            "برای خواندن عکس جزوه آن را نصب کنید (sudo apt install tesseract-ocr)"
        )
    try:
        proc = subprocess.run(
            [tesseract, "stdin", "stdout", "-l", lang, "--psm", "6"],
            input=data, capture_output=True, timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        raise ExtractionError("خواندن متن عکس بیش از حد طول کشید") from exc
    except OSError as exc:
        raise ExtractionError("اجرای Tesseract ممکن نشد") from exc
    if proc.returncode != 0:
        raise ExtractionError("خواندن متن عکس ممکن نشد")
    text = proc.stdout.decode("utf-8", errors="replace").strip()
    if not text:
        raise ExtractionError("متنی در این عکس پیدا نشد")
    return text
