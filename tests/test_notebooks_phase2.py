"""Phase-2 notebook tests: copy, search/sort, summary."""

from tests.test_sources import _notebook


def test_delete_notebook_removes_uploaded_files(client, uploads_dir):
    nb = _notebook(client, "حذف‌شدنی")
    uploaded = client.post(
        f"/api/notebooks/{nb['id']}/sources/upload",
        files={"file": ("note.txt", "متن فایل".encode(), "application/octet-stream")},
    ).json()
    assert (uploads_dir / uploaded["file_path"]).is_file()
    res = client.delete(f"/api/notebooks/{nb['id']}")
    assert res.status_code == 204
    assert not (uploads_dir / uploaded["file_path"]).exists()


def test_copy_notebook_duplicates_sources_and_files(client, uploads_dir):
    nb = _notebook(client, "اصلی")
    client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "متن", "text": "متن منبع"},
    )
    uploaded = client.post(
        f"/api/notebooks/{nb['id']}/sources/upload",
        files={"file": ("note.txt", "متن فایل".encode(), "application/octet-stream")},
    ).json()
    res = client.post(f"/api/notebooks/{nb['id']}/copy")
    assert res.status_code == 201
    clone = res.json()
    assert clone["id"] != nb["id"]
    assert clone["title"] == "اصلی (کپی)"
    assert clone["pinned"] is False
    sources = client.get(f"/api/notebooks/{clone['id']}/sources").json()
    assert len(sources) == 2
    file_sources = [s for s in sources if s["kind"] == "file"]
    assert len(file_sources) == 1
    assert file_sources[0]["file_path"] != uploaded["file_path"]
    assert (uploads_dir / file_sources[0]["file_path"]).is_file()
    assert (uploads_dir / uploaded["file_path"]).is_file()


def test_copy_missing_notebook_404(client):
    assert client.post("/api/notebooks/999999/copy").status_code == 404


def test_list_search_filters_title_and_description(client):
    _notebook(client, "حسابداری شرکت‌ها")
    client.post(
        "/api/notebooks", json={"title": "آمار", "description": "حسابداری مقدماتی"}
    )
    _notebook(client, "زبان انگلیسی")
    res = client.get("/api/notebooks", params={"q": "حسابداری"})
    assert res.status_code == 200
    titles = [item["title"] for item in res.json()]
    assert titles == ["آمار", "حسابداری شرکت‌ها"]  # newest first
    res = client.get("/api/notebooks", params={"q": "زبان"})
    assert [item["title"] for item in res.json()] == ["زبان انگلیسی"]


def test_list_sort_by_title(client):
    _notebook(client, "ب")
    _notebook(client, "الف")
    _notebook(client, "ج")
    res = client.get("/api/notebooks", params={"sort": "title"})
    assert [item["title"] for item in res.json()] == ["الف", "ب", "ج"]


def test_notebook_summary_counts_and_keywords(client):
    nb = _notebook(client, "جزوه‌ها")
    client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={
            "title": "یک",
            "text": "حسابداری زبان تجارت است. حسابداری اطلاعات مالی را ثبت می‌کند.",
        },
    )
    client.post(
        f"/api/notebooks/{nb['id']}/sources/text",
        json={"title": "دو", "text": "ترازنامه وضعیت مالی را نشان می‌دهد."},
    )
    res = client.get(f"/api/notebooks/{nb['id']}/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["source_count"] == 2
    assert data["selected_source_count"] == 2
    assert data["total_words"] > 10
    assert "حسابداری" in data["keywords"]
    assert "حسابداری زبان تجارت است" in data["summary"]


def test_notebook_summary_empty_notebook(client):
    nb = _notebook(client, "خالی")
    res = client.get(f"/api/notebooks/{nb['id']}/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["source_count"] == 0
    assert data["summary"] == ""
