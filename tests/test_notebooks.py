"""Notebooks API tests: happy path, validation, 404s, update, delete."""

import pytest


def test_create_notebook_returns_201_with_persian_title(client):
    response = client.post(
        "/api/notebooks",
        json={"title": "جزوه‌های حسابداری", "description": "ترم جاری"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "جزوه‌های حسابداری"
    assert data["description"] == "ترم جاری"
    assert data["color"] == "#10B981"
    assert data["pinned"] is False
    assert data["id"]


def test_create_notebook_normalizes_arabic_letters(client):
    response = client.post("/api/notebooks", json={"title": "كتاب يادگيرى"})
    assert response.status_code == 201
    assert response.json()["title"] == "کتاب یادگیری"


def test_create_notebook_rejects_empty_title(client):
    response = client.post("/api/notebooks", json={"title": "   "})
    assert response.status_code == 422


def test_create_notebook_rejects_bad_color(client):
    response = client.post(
        "/api/notebooks", json={"title": "تست", "color": "not-a-color"}
    )
    assert response.status_code == 422


def test_list_notebooks_returns_created_ones(client):
    client.post("/api/notebooks", json={"title": "اول"})
    client.post("/api/notebooks", json={"title": "دوم"})
    response = client.get("/api/notebooks")
    assert response.status_code == 200
    titles = [item["title"] for item in response.json()]
    # Newest first (pinned first, then most recently updated).
    assert titles == ["دوم", "اول"]


def test_get_notebook_404_for_missing_id(client):
    assert client.get("/api/notebooks/999999").status_code == 404


def test_update_notebook_changes_title_and_pin(client):
    created = client.post("/api/notebooks", json={"title": "قبل"}).json()
    response = client.patch(
        f"/api/notebooks/{created['id']}",
        json={"title": "بعد", "pinned": True},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "بعد"
    assert response.json()["pinned"] is True


def test_update_missing_notebook_404(client):
    assert client.patch("/api/notebooks/999999", json={"title": "x"}).status_code == 404


def test_delete_notebook_removes_it(client):
    created = client.post("/api/notebooks", json={"title": "حذف‌شدنی"}).json()
    assert client.delete(f"/api/notebooks/{created['id']}").status_code == 204
    assert client.get(f"/api/notebooks/{created['id']}").status_code == 404


def test_delete_missing_notebook_404(client):
    assert client.delete("/api/notebooks/999999").status_code == 404
