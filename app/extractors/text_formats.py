"""Plain-text extractors: .txt / .md (raw text) and .csv (table rows)."""

import csv
import io


def extract_plain_text(data: bytes) -> str:
    """Decode bytes as UTF-8 (BOM-tolerant) and normalise line endings."""
    text = data.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def extract_csv(data: bytes) -> str:
    """Render a CSV file as plain text: one row per line, cells joined.

    The dialect is sniffed from the first bytes; an undecodable or
    malformed file falls back to plain-text decoding so the source is
    still readable instead of failing the whole upload.
    """
    text = data.decode("utf-8-sig", errors="replace")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    lines: list[str] = []
    for row in csv.reader(io.StringIO(text), dialect=dialect):
        cells = [cell.strip() for cell in row]
        if any(cells):
            lines.append(" | ".join(cells))
    return "\n".join(lines).strip()
