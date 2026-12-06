"""Phase 7 tests: sharing roles, global search, Markdown export,
copy-source and note-to-source.

Sharing is a recorded role (viewer/editor), not real multi-user
access: a request acting with the viewer role (``X-Share-Role:
viewer``) gets 403 on every write endpoint but can still read, and the
UI hides the edit controls in viewer mode. The export must contain the
whole notebook: sources with full text, notes, chat history and Studio
outputs.
"""

import pytest

SOURCE_TEXT = (
    "فتوسنتز فرآیندی است که گیاهان با آن نور خورشید را به انرژی تبدیل می‌کنند. "
    "در فتوسنتز، گیاه دی‌اکسید کربن و آب را به گلوکز و اکسیژن تبدیل می‌کند. "
    "کلروفیل رنگدانه‌ای است که نور خورشید را جذب می‌کند. "
    "فتوسنتز در برگ گیاه و در اندامکی به نام کلروپلاست انجام می‌شود. "
    "در سال ۱۷۷۹، جان اینگنهوس نشان داد که نور خورشید برای تولید اکسیژن در گیاهان لازم است. "
    "گلوکز تولیدشده در فتوسنتز منبع انرژی گیاه است و در رشد آن مصرف می‌شود."
)

QUESTION = "فتوسنتز چیست؟"
VIEWER = {"X-Share-Role": "viewer"}
BAD_ROLE = {"X-Share-Role": "admin"}


def _make_notebook(client, title="دفتر فاز ۷"):
    res = client.post("/api/notebooks", json={"title": title})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _add_text_source(client, notebook_id, text=SOURCE_TEXT, title="منبع فتوسنتز"):
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/text",
        json={"title": title, "text": text},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _notebook_with_source(client, title="دفتر فاز ۷"):
    notebook_id = _make_notebook(client, title=title)
    source = _add_text_source(client, notebook_id)
    return notebook_id, source


def _save_answer_as_note(client, notebook_id):
    res = client.post(
        f"/api/notebooks/{notebook_id}/chat", json={"question": QUESTION}
    )
    assert res.status_code == 200, res.text
    assert res.json()["found"] is True
    message_id = res.json()["message_id"]
    res = client.post(
        f"/api/notebooks/{notebook_id}/chat/{message_id}/save-note"
    )
    assert res.status_code == 201, res.text
    return res.json(), message_id


def _generate_studio(client, notebook_id, kind="summary"):
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio", json={"kind": kind}
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------------------------------------------------------------------------
# sharing roles


def test_share_set_list_remove(client):
    notebook_id = _make_notebook(client)

    res = client.get(f"/api/notebooks/{notebook_id}/shares")
    assert res.status_code == 200
    assert res.json() == []

    res = client.post(
        f"/api/notebooks/{notebook_id}/shares", json={"role": "viewer"}
    )
    assert res.status_code == 201, res.text
    share = res.json()
    assert share["notebook_id"] == notebook_id
    assert share["role"] == "viewer"

    # Setting the same role again is idempotent — same row, no duplicate.
    res = client.post(
        f"/api/notebooks/{notebook_id}/shares", json={"role": "viewer"}
    )
    assert res.status_code == 201
    assert res.json()["id"] == share["id"]

    res = client.post(
        f"/api/notebooks/{notebook_id}/shares", json={"role": "editor"}
    )
    assert res.status_code == 201
    assert res.json()["role"] == "editor"

    res = client.get(f"/api/notebooks/{notebook_id}/shares")
    assert res.status_code == 200
    assert {s["role"] for s in res.json()} == {"viewer", "editor"}

    res = client.delete(f"/api/notebooks/{notebook_id}/shares/{share['id']}")
    assert res.status_code == 204
    res = client.get(f"/api/notebooks/{notebook_id}/shares")
    assert [s["role"] for s in res.json()] == ["editor"]


def test_share_validation_and_404s(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/shares", json={"role": "owner"}
    )
    assert res.status_code == 422
    res = client.post("/api/notebooks/999999/shares", json={"role": "viewer"})
    assert res.status_code == 404
    assert client.get("/api/notebooks/999999/shares").status_code == 404
    res = client.delete(f"/api/notebooks/{notebook_id}/shares/999999")
    assert res.status_code == 404


@pytest.mark.parametrize(
    "method,url,kwargs",
    [
        ("patch", "/api/notebooks/{nb}", {"json": {"title": "تازه"}}),
        ("delete", "/api/notebooks/{nb}", {}),
        ("post", "/api/notebooks/{nb}/copy", {}),
        ("post", "/api/notebooks/{nb}/sources/text", {"json": {"title": "t", "text": "متن منبع تازه"}}),
        ("post", "/api/notebooks/{nb}/sources/select-all", {"json": {"selected": False}}),
        ("post", "/api/notebooks/{nb}/chat", {"json": {"question": QUESTION}}),
        ("delete", "/api/notebooks/{nb}/chat", {}),
        ("put", "/api/notebooks/{nb}/chat/customization", {"json": {"custom_instruction": "خلاصه جواب بده"}}),
        ("post", "/api/notebooks/{nb}/studio", {"json": {"kind": "summary"}}),
        ("post", "/api/notebooks/{nb}/shares", {"json": {"role": "viewer"}}),
    ],
)
def test_viewer_role_cannot_write(client, method, url, kwargs):
    notebook_id, source = _notebook_with_source(client)
    target = url.format(nb=notebook_id)
    res = getattr(client, method)(target, headers=VIEWER, **kwargs)
    assert res.status_code == 403, (method, target, res.text)
    assert "بیننده" in res.json()["detail"]


def test_viewer_role_cannot_write_source_and_studio_rows(client):
    notebook_id, source = _notebook_with_source(client)
    output = _generate_studio(client, notebook_id)
    note, message_id = _save_answer_as_note(client, notebook_id)

    cases = [
        ("patch", f"/api/notebooks/{notebook_id}/sources/{source['id']}", {"json": {"title": "تازه"}}),
        ("delete", f"/api/notebooks/{notebook_id}/sources/{source['id']}", {}),
        ("post", f"/api/notebooks/{notebook_id}/sources/{source['id']}/copy", {"json": {"target_notebook_id": notebook_id}}),
        ("post", f"/api/notebooks/{notebook_id}/chat/{message_id}/save-note", {}),
        ("delete", f"/api/notebooks/{notebook_id}/studio/{output['id']}", {}),
        ("post", f"/api/notebooks/{notebook_id}/studio/{output['id']}/feedback", {"json": {"feedback": "up"}}),
        ("post", f"/api/notebooks/{notebook_id}/notes/{note['id']}/to-source", {}),
        ("delete", f"/api/notebooks/{notebook_id}/shares/1", {}),
    ]
    for method, target, kwargs in cases:
        res = getattr(client, method)(target, headers=VIEWER, **kwargs)
        assert res.status_code == 403, (method, target, res.text)


def test_viewer_role_can_still_read_and_export(client):
    notebook_id, source = _notebook_with_source(client)
    for target in [
        f"/api/notebooks/{notebook_id}",
        f"/api/notebooks/{notebook_id}/sources",
        f"/api/notebooks/{notebook_id}/sources/{source['id']}",
        f"/api/notebooks/{notebook_id}/chat",
        f"/api/notebooks/{notebook_id}/studio",
        f"/api/notebooks/{notebook_id}/notes",
        f"/api/notebooks/{notebook_id}/shares",
        f"/api/notebooks/{notebook_id}/export.md",
        "/api/search?q=فتوسنتز",
    ]:
        res = client.get(target, headers=VIEWER)
        assert res.status_code == 200, (target, res.text)


def test_unknown_share_role_header_is_rejected(client):
    notebook_id = _make_notebook(client)
    res = client.patch(
        f"/api/notebooks/{notebook_id}",
        json={"title": "تازه"},
        headers=BAD_ROLE,
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# global search


def test_search_finds_notebooks_sources_and_notes(client):
    notebook_id, source = _notebook_with_source(client, title="دفتر فتوسنتز")
    note, _ = _save_answer_as_note(client, notebook_id)
    _generate_studio(client, notebook_id)

    res = client.get("/api/search", params={"q": "فتوسنتز"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["query"] == "فتوسنتز"
    assert [nb["id"] for nb in data["notebooks"]] == [notebook_id]
    assert data["notebooks"][0]["matched_in"] == "title"
    assert [s["id"] for s in data["sources"]] == [source["id"]]
    assert data["sources"][0]["notebook_title"] == "دفتر فتوسنتز"
    assert data["sources"][0]["kind"] == "text"
    assert "فتوسنتز" in data["sources"][0]["snippet"]
    assert [n["id"] for n in data["notes"]] == [note["id"]]
    assert "فتوسنتز" in data["notes"][0]["snippet"]


def test_search_matches_notebook_description(client):
    notebook_id = _make_notebook(client)
    res = client.patch(
        f"/api/notebooks/{notebook_id}",
        json={"description": "یادداشت‌های کلروفیل و گیاه‌شناسی"},
    )
    assert res.status_code == 200
    res = client.get("/api/search", params={"q": "کلروفیل"})
    assert res.status_code == 200
    data = res.json()
    assert [nb["id"] for nb in data["notebooks"]] == [notebook_id]
    assert data["notebooks"][0]["matched_in"] == "description"
    assert data["sources"] == []
    assert data["notes"] == []


def test_search_no_match_and_empty_query(client):
    _notebook_with_source(client)
    res = client.get("/api/search", params={"q": "چیزناموجود"})
    assert res.status_code == 200
    assert res.json() == {
        "query": "چیزناموجود",
        "notebooks": [],
        "sources": [],
        "notes": [],
    }
    res = client.get("/api/search", params={"q": "   "})
    assert res.status_code == 422
    res = client.get("/api/search")
    assert res.status_code == 422


def test_search_like_wildcards_match_literally(client):
    notebook_id = _make_notebook(client, title="دفتر ۱۰۰٪ گیاهی")
    res = client.get("/api/search", params={"q": "۱۰۰٪"})
    assert res.status_code == 200
    assert [nb["id"] for nb in res.json()["notebooks"]] == [notebook_id]
    # "%" alone must not match every notebook.
    res = client.get("/api/search", params={"q": "%"})
    assert res.status_code == 200
    assert res.json()["notebooks"] == []


# ---------------------------------------------------------------------------
# Markdown export


def test_export_markdown_is_complete(client):
    notebook_id, source = _notebook_with_source(client, title="دفتر فتوسنتز")
    note, message_id = _save_answer_as_note(client, notebook_id)
    output = _generate_studio(client, notebook_id)

    res = client.get(f"/api/notebooks/{notebook_id}/export.md")
    assert res.status_code == 200, res.text
    assert "text/markdown" in res.headers["content-type"]
    assert "attachment" in res.headers["content-disposition"]
    assert f"notebook-{notebook_id}.md" in res.headers["content-disposition"]
    md = res.text
    assert "# دفتر فتوسنتز" in md
    assert "## منابع" in md
    assert "منبع فتوسنتز" in md
    assert "کلروفیل رنگدانه‌ای است" in md  # full source text, not a summary
    assert "## یادداشت‌ها" in md
    assert note["content"][:40] in md
    assert "## تاریخچه چت" in md
    assert QUESTION in md
    assert "## خروجی‌های استودیو" in md
    assert output["title"] in md
    assert "```json" in md


def test_export_empty_notebook_and_404(client):
    notebook_id = _make_notebook(client)
    res = client.get(f"/api/notebooks/{notebook_id}/export.md")
    assert res.status_code == 200
    md = res.text
    assert "# دفتر فاز ۷" in md
    assert "هنوز منبعی اضافه نشده است." in md
    assert "هنوز یادداشتی نیست." in md
    assert "هنوز گفت‌وگویی نیست." in md
    assert "هنوز خروجی‌ای ساخته نشده است." in md
    assert client.get("/api/notebooks/999999/export.md").status_code == 404


# ---------------------------------------------------------------------------
# copy source to another notebook


def test_copy_text_source_to_another_notebook(client):
    notebook_id, source = _notebook_with_source(client)
    target_id = _make_notebook(client, title="دفتر مقصد")

    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/{source['id']}/copy",
        json={"target_notebook_id": target_id},
    )
    assert res.status_code == 201, res.text
    copy = res.json()
    assert copy["notebook_id"] == target_id
    assert copy["id"] != source["id"]
    assert copy["title"] == source["title"]
    assert copy["content_text"] == source["content_text"]
    assert copy["kind"] == "text"

    res = client.get(f"/api/notebooks/{target_id}/sources")
    assert [s["id"] for s in res.json()] == [copy["id"]]
    # The original is untouched.
    res = client.get(f"/api/notebooks/{notebook_id}/sources")
    assert [s["id"] for s in res.json()] == [source["id"]]


def test_copy_file_source_copies_the_file(client, uploads_dir):
    notebook_id = _make_notebook(client)
    target_id = _make_notebook(client, title="دفتر مقصد")
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/upload",
        files={"file": ("note.txt", "متن فایل برای کپی".encode(), "text/plain")},
    )
    assert res.status_code == 201, res.text
    source = res.json()
    assert source["file_path"]

    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/{source['id']}/copy",
        json={"target_notebook_id": target_id},
    )
    assert res.status_code == 201, res.text
    copy = res.json()
    assert copy["file_path"] != source["file_path"]
    assert (uploads_dir / copy["file_path"]).read_bytes() == (
        uploads_dir / source["file_path"]
    ).read_bytes()
    # Deleting the copy must not remove the original's file.
    res = client.delete(
        f"/api/notebooks/{target_id}/sources/{copy['id']}"
    )
    assert res.status_code == 204
    assert (uploads_dir / source["file_path"]).is_file()


def test_copy_source_404s(client):
    notebook_id, source = _notebook_with_source(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/999999/copy",
        json={"target_notebook_id": notebook_id},
    )
    assert res.status_code == 404
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/{source['id']}/copy",
        json={"target_notebook_id": 999999},
    )
    assert res.status_code == 404
    res = client.post(
        f"/api/notebooks/999999/sources/{source['id']}/copy",
        json={"target_notebook_id": notebook_id},
    )
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# notes: list + convert to source


def test_list_notes_and_convert_to_source(client):
    notebook_id, source = _notebook_with_source(client)
    note, _ = _save_answer_as_note(client, notebook_id)

    res = client.get(f"/api/notebooks/{notebook_id}/notes")
    assert res.status_code == 200
    assert [n["id"] for n in res.json()] == [note["id"]]
    assert res.json()[0]["created_from"] == "chat"

    res = client.post(
        f"/api/notebooks/{notebook_id}/notes/{note['id']}/to-source"
    )
    assert res.status_code == 201, res.text
    created = res.json()
    assert created["kind"] == "text"
    assert created["notebook_id"] == notebook_id
    assert created["content_text"] == note["content"]
    assert created["title"]

    # The note is gone; the new source is listed.
    res = client.get(f"/api/notebooks/{notebook_id}/notes")
    assert res.json() == []
    res = client.get(f"/api/notebooks/{notebook_id}/sources")
    assert created["id"] in [s["id"] for s in res.json()]

    # Converting the same note again is a 404 now.
    res = client.post(
        f"/api/notebooks/{notebook_id}/notes/{note['id']}/to-source"
    )
    assert res.status_code == 404


def test_convert_note_404s(client):
    notebook_id, source = _notebook_with_source(client)
    res = client.post(f"/api/notebooks/{notebook_id}/notes/999999/to-source")
    assert res.status_code == 404
    assert client.get("/api/notebooks/999999/notes").status_code == 404
