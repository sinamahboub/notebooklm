"""Extractor tests: every supported format returns its text.

Sample files are built inside the tests (no binary fixtures in git):
a hand-rolled minimal PDF, python-docx / python-pptx / openpyxl
documents, and a hand-zipped EPUB.
"""

import io
import zipfile

import pytest
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

from app.extractors import (
    ExtractionError,
    UnsupportedFormatError,
    extract_text_from_bytes,
)


def _minimal_pdf(*lines: str) -> bytes:
    """A valid one-page PDF with the given Latin lines as text."""
    content = "\n".join(
        ["BT /F1 14 Tf 72 720 Td"]
        + [f"({line}) Tj 0 -20 Td" for line in lines]
        + ["ET"]
    ).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode()
    return bytes(out)


def _docx_bytes() -> bytes:
    doc = Document()
    doc.add_paragraph("متن سند ورد.")
    doc.add_paragraph("پاراگراف دوم سند.")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "سلول یک"
    table.rows[0].cells[1].text = "سلول دو"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _pptx_bytes() -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
    box.text_frame.text = "عنوان اسلاید"
    box2 = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(5), Inches(1))
    box2.text_frame.text = "متن اسلاید دوم."
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "برگ اول"
    ws.append(["نام", "مقدار"])
    ws.append(["سیب", 3])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _epub_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        zf.writestr(
            "OEBPS/content.opf",
            '<?xml version="1.0"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:title>Test</dc:title></metadata>'
            '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
            '</manifest><spine><itemref idref="c1"/></spine></package>',
        )
        zf.writestr(
            "OEBPS/ch1.xhtml",
            '<?xml version="1.0" encoding="utf-8"?>'
            '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>فصل</title></head>'
            '<body><h1>فصل اول کتاب</h1><p>متن فصل اول کتاب الکترونیکی.</p>'
            '<p>پاراگراف دوم فصل.</p></body></html>',
        )
    return buf.getvalue()


def test_txt_and_md_are_plain_text():
    assert extract_text_from_bytes("a.txt", "سلام دنیا\nخط دوم".encode()) == "سلام دنیا\nخط دوم"
    assert extract_text_from_bytes("a.md", b"# Title\n\nBody text") == "# Title\n\nBody text"


def test_csv_rows_become_lines():
    text = extract_text_from_bytes("a.csv", "نام,مقدار\nسیب,3\nگلابی,5\n".encode())
    assert "نام | مقدار" in text
    assert "سیب | 3" in text


def test_pdf_text_is_extracted():
    text = extract_text_from_bytes(
        "a.pdf", _minimal_pdf("Hello PDF world.", "Second sentence here.")
    )
    assert "Hello PDF world" in text
    assert "Second sentence here" in text


def test_pdf_with_bad_magic_is_rejected():
    with pytest.raises(ExtractionError):
        extract_text_from_bytes("a.pdf", b"not a pdf at all")


def test_docx_paragraphs_and_table():
    text = extract_text_from_bytes("a.docx", _docx_bytes())
    assert "متن سند ورد" in text
    assert "پاراگراف دوم سند" in text
    assert "سلول یک | سلول دو" in text


def test_pptx_slides():
    text = extract_text_from_bytes("a.pptx", _pptx_bytes())
    assert "عنوان اسلاید" in text
    assert "متن اسلاید دوم" in text


def test_xlsx_sheets_and_rows():
    text = extract_text_from_bytes("a.xlsx", _xlsx_bytes())
    assert "برگ اول" in text
    assert "نام | مقدار" in text
    assert "سیب | 3" in text


def test_epub_chapters_in_spine_order():
    text = extract_text_from_bytes("a.epub", _epub_bytes())
    assert "فصل اول کتاب" in text
    assert "متن فصل اول کتاب الکترونیکی" in text


def test_unsupported_format_raises():
    with pytest.raises(UnsupportedFormatError):
        extract_text_from_bytes("a.exe", b"MZ...")
