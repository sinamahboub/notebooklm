"""Office extractors: Word (.docx), PowerPoint (.pptx), Excel (.xlsx).

All three formats are ZIP containers, so a file whose bytes do not
start with the ZIP magic is rejected before any library touches it.
Tables (Word/Excel) are flattened to text rows; slide notes are not
read — only the visible slide text.
"""

import io
import zipfile

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

from app.extractors.errors import ExtractionError


def _check_zip(data: bytes, label: str) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise ExtractionError(f"not a {label} file (missing ZIP header)")
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise ExtractionError(f"not a valid {label} file")


def extract_docx(data: bytes) -> str:
    _check_zip(data, "Word document")
    document = Document(io.BytesIO(data))
    parts: list[str] = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def extract_pptx(data: bytes) -> str:
    _check_zip(data, "PowerPoint file")
    presentation = Presentation(io.BytesIO(data))
    slides: list[str] = []
    for slide in presentation.slides:
        texts: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                text = shape.text_frame.text.strip()
                if text:
                    texts.append(text)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        texts.append(" | ".join(cells))
        if texts:
            slides.append("\n".join(texts))
    return "\n\n".join(slides).strip()


def extract_xlsx(data: bytes) -> str:
    _check_zip(data, "Excel file")
    workbook = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    lines: list[str] = []
    for sheet in workbook.worksheets:
        sheet_lines: list[str] = []
        for row in sheet.iter_rows(values_only=True):
            cells = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
            if cells:
                sheet_lines.append(" | ".join(cells))
        if sheet_lines:
            lines.append(f"[{sheet.title}]")
            lines.extend(sheet_lines)
    return "\n".join(lines).strip()
