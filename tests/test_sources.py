"""Sources API tests: text + file upload, guide, management, errors."""

import pytest

from tests.test_extractors import (
    _docx_bytes,
    _epub_bytes,
    _minimal_pdf,
    _pptx_bytes,
    _xlsx_bytes,
)


def _notebook(client, title="دفترچه تست"):
    return client.post("/api/notebooks", json={"title": title}).json()


def test_create_text_source(client):
    nb = _notebook(client)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "متن چسبانده‌شده", "text": "این یک متن نمونه است. جمله دوم."},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["kind"] == "text"
    assert data["title"] == "متن چسبانده‌شده"
    assert "متن نمونه" in data["content_text"]
    assert data["selected"] is True
    assert data["starred"] is False


def test_create_text_source_empty_text_422(client):
    nb = _notebook(client)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "خالی", "text": "   "},
    )
    assert res.status_code == 422


def test_create_text_source_missing_notebook_404(client):
    res = client.post(
        "/api/notebooks/999999/sources/text",
        json={"title": "x", "text": "متن"},
    )
    assert res.status_code == 404


@pytest.mark.parametrize(
    "filename,content,marker",
    [
        ("note.txt", "متن فایل متنی ساده.".encode(), "متن فایل متنی"),
        ("note.md", "# سربرگ\n\nمتن مارک‌داون.".encode(), "سربرگ"),
        ("data.csv", "نام,مقدار\nسیب,3\n".encode(), "سیب | 3"),
        ("doc.pdf", _minimal_pdf("Hello PDF world."), "Hello PDF world"),
        ("doc.docx", _docx_bytes(), "متن سند ورد"),
        ("deck.pptx", _pptx_bytes(), "عنوان اسلاید"),
        ("sheet.xlsx", _xlsx_bytes(), "سیب | 3"),
        ("book.epub", _epub_bytes(), "فصل اول کتاب"),
    ],
)
def test_upload_each_format(client, filename, content, marker):
    nb = _notebook(client)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/upload",
        files={"file": (filename, content, "application/octet-stream")},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["kind"] == "file"
    assert marker in data["content_text"]
    assert data["original_name"] == filename
    assert data["file_path"]


def test_upload_unsupported_format_415(client):
    nb = _notebook(client)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/upload",
        files={"file": ("a.exe", b"MZ...", "application/octet-stream")},
    )
    assert res.status_code == 415


def test_upload_pdf_with_wrong_magic_422(client):
    nb = _notebook(client)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/upload",
        files={"file": ("a.pdf", b"this is not a pdf", "application/octet-stream")},
    )
    assert res.status_code == 422


def test_upload_too_large_413(client, monkeypatch):
    monkeypatch.setattr("app.api.sources.MAX_UPLOAD_BYTES", 10)
    nb = _notebook(client)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/upload",
        files={"file": ("a.txt", b"x" * 20, "application/octet-stream")},
    )
    assert res.status_code == 413


def test_list_sources_starred_first(client):
    nb = _notebook(client)
    first = client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "اول", "text": "متن اول"},
    ).json()
    client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "دوم", "text": "متن دوم"},
    )
    client.patch(
        f"/api/notebooks/{nb['id']}/sources/{first['id']}", json={"starred": True}
    )
    res = client.get(f"/api/notebooks/{nb['id']}/sources")
    assert res.status_code == 200
    assert [item["title"] for item in res.json()] == ["اول", "دوم"]


def test_update_source_rename_star_select(client):
    nb = _notebook(client)
    src = client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "قبل", "text": "متن"},
    ).json()
    res = client.patch(
        f"/api/notebooks/{nb['id']}/sources/{src['id']}",
        json={"title": "بعد", "starred": True, "selected": False},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "بعد"
    assert data["starred"] is True
    assert data["selected"] is False


def test_select_all_and_none(client):
    nb = _notebook(client)
    for i in range(2):
        client.post(
            f"/api/notebooks/{nb['id']}/sources/text",
            json={"title": f"متن {i}", "text": "متن"},
        )
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/select-all", json={"selected": False}
    )
    assert res.json() == {"updated": 2, "selected": False}
    items = client.get(f"/api/notebooks/{nb['id']}/sources").json()
    assert all(not item["selected"] for item in items)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/select-all", json={"selected": True}
    )
    assert res.json()["updated"] == 2
    items = client.get(f"/api/notebooks/{nb['id']}/sources").json()
    assert all(item["selected"] for item in items)


def test_text_source_keeps_markdown_line_structure(client):
    nb = _notebook(client)
    res = client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "جزوه", "text": "# فصل اول\n\nمتن فصل."},
    )
    assert res.status_code == 201
    assert res.json()["content_text"] == "# فصل اول\n\nمتن فصل."


def test_source_guide_from_known_text(client):
    nb = _notebook(client)
    text = (
        "# فصل حسابداری\n\n"
        "حسابداری زبان تجارت است. حسابداری اطلاعات مالی را ثبت می‌کند. "
        "حسابداری به مدیران کمک می‌کند تصمیم بگیرند. "
        "ترازنامه وضعیت مالی را نشان می‌دهد. "
        "سود و زیان عملکرد دوره را گزارش می‌کند."
    )
    src = client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "جزوه", "text": text},
    ).json()
    res = client.get(f"/api/notebooks/{nb['id']}/sources/{src['id']}/guide")
    assert res.status_code == 200
    guide = res.json()
    assert "حسابداری زبان تجارت است" in guide["summary"]
    assert "حسابداری" in guide["keywords"]
    assert guide["toc"] == ["فصل حسابداری"]
    assert guide["word_count"] > 20
    assert guide["key_points"]  # top sentences by keyword overlap


def test_source_guide_missing_source_404(client):
    nb = _notebook(client)
    assert (
        client.get(f"/api/notebooks/{nb['id']}/sources/999999/guide").status_code
        == 404
    )


def test_delete_source_removes_uploaded_file(client, uploads_dir):
    nb = _notebook(client)
    src = client.post(
        f"/api/notebooks/{nb['id']}/sources/upload",
        files={"file": ("note.txt", "متن فایل".encode(), "application/octet-stream")},
    ).json()
    stored = uploads_dir / src["file_path"]
    assert stored.is_file()
    res = client.delete(f"/api/notebooks/{nb['id']}/sources/{src['id']}")
    assert res.status_code == 204
    assert not stored.exists()
    assert client.get(f"/api/notebooks/{nb['id']}/sources/{src['id']}").status_code == 404


def test_delete_missing_source_404(client):
    nb = _notebook(client)
    assert (
        client.delete(f"/api/notebooks/{nb['id']}/sources/999999").status_code == 404
    )
