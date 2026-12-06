"""Small security helpers shared by the API and services.

Phase 1 only needs input hygiene: length caps, safe file names and
Persian text normalisation (Arabic Yeh/Kaf → Persian, collapsed
whitespace) so later comparisons and searches behave the same for every
spelling of the same word.
"""

import re
from pathlib import PurePosixPath

MAX_TITLE_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 2000
MAX_INSTRUCTION_LENGTH = 2000
MAX_TEXT_LENGTH = 200_000

_ARABIC_YEH = "\u064a"  # ي
_PERSIAN_YEH = "\u06cc"  # ی
_ARABIC_KAF = "\u0643"  # ك
_PERSIAN_KAF = "\u06a9"  # ک
_ALEF_MAKSURA = "\u0649"  # ى — written as ی in Persian


def normalize_persian_text(text: str) -> str:
    """Normalise Persian text for storage and comparison."""
    if not text:
        return ""
    text = (
        text.replace(_ARABIC_YEH, _PERSIAN_YEH)
        .replace(_ALEF_MAKSURA, _PERSIAN_YEH)
        .replace(_ARABIC_KAF, _PERSIAN_KAF)
    )
    return re.sub(r"\s+", " ", text).strip()


def clean_text(text: str, max_length: int = MAX_TEXT_LENGTH) -> str:
    """Trim, normalise and cap a free-text field."""
    return normalize_persian_text(text)[:max_length]


def clean_content_text(text: str, max_length: int = MAX_TEXT_LENGTH) -> str:
    """Clean extracted/pasted source content, keeping line structure.

    Unlike :func:`clean_text` (which collapses all whitespace, newlines
    included — right for titles), this keeps newlines so Markdown
    headings and the source guide's table of contents survive: Persian
    letters are normalised per line, runs of spaces collapse, and runs
    of more than two blank lines collapse to two.
    """
    if not text:
        return ""
    text = (
        text.replace(_ARABIC_YEH, _PERSIAN_YEH)
        .replace(_ALEF_MAKSURA, _PERSIAN_YEH)
        .replace(_ARABIC_KAF, _PERSIAN_KAF)
    )
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    cleaned: list[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 2:
                cleaned.append("")
            continue
        blank_run = 0
        cleaned.append(line)
    return "\n".join(cleaned).strip("\n")[:max_length]


def is_safe_filename(name: str) -> bool:
    """True when ``name`` is a plain file name, not a path escape."""
    if not name or name in (".", ".."):
        return False
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        return False
    return "/" not in name and "\\" not in name and "\x00" not in name


def sanitize_filename(name: str) -> str:
    """Make an uploaded file name safe to join under the uploads dir."""
    base = PurePosixPath(name).name
    base = re.sub(r"[^A-Za-z0-9._\- \u0600-\u06FF]", "_", base).strip(" .")
    return base or "file"
