"""Health endpoint and home page tests."""

import app.main as main_module
from app.providers.offline_provider import OfflineProvider


def test_health_reports_status_and_provider(client, monkeypatch):
    monkeypatch.setattr(main_module, "get_provider", lambda: OfflineProvider())
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "NotebookLM"
    assert data["provider"] == "offline"
    assert data["provider_available"] is True
    assert "model" in data


def test_home_page_is_persian_rtl(client):
    response = client.get("/")
    assert response.status_code == 200
    assert 'dir="rtl"' in response.text
    assert 'lang="fa"' in response.text
    assert "NotebookLM" in response.text
