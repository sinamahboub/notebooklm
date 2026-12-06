"""Phase 8 tests: YouTube extractor fixes (venv yt-dlp, proxy, SOCKS).

Proves the three phase-8 bugs are fixed, with fakes only (no network).
"""
import json
import sys

import httpx
import pytest

from app.extractors.errors import ExtractionError
from app.extractors.youtube import (
    _find_ytdlp,
    _resolve_proxy,
    fetch_youtube,
)


def _clear_proxy_env(monkeypatch):
    for name in ("YOUTUBE_PROXY", "HTTPS_PROXY", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)


def test_find_ytdlp_prefers_venv_binary(tmp_path, monkeypatch):
    fake_bin = tmp_path / "yt-dlp"
    fake_bin.write_text("#!/bin/sh\n")
    fake_bin.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    monkeypatch.setattr("app.extractors.youtube.shutil.which", lambda name: None)
    assert _find_ytdlp() == str(fake_bin)


def test_find_ytdlp_falls_back_to_path(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    monkeypatch.setattr(
        "app.extractors.youtube.shutil.which", lambda name: "/usr/bin/yt-dlp"
    )
    assert _find_ytdlp() == "/usr/bin/yt-dlp"


def test_find_ytdlp_returns_none_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    monkeypatch.setattr("app.extractors.youtube.shutil.which", lambda name: None)
    assert _find_ytdlp() is None


def test_resolve_proxy_prefers_explicit_and_env(monkeypatch):
    _clear_proxy_env(monkeypatch)
    assert _resolve_proxy() is None
    monkeypatch.setenv("HTTP_PROXY", "http://proxy:8080")
    assert _resolve_proxy() == "http://proxy:8080"
    monkeypatch.setenv("HTTPS_PROXY", "https://proxy:8443")
    assert _resolve_proxy() == "https://proxy:8443"
    monkeypatch.setenv("YOUTUBE_PROXY", "socks5://127.0.0.1:10808")
    assert _resolve_proxy() == "socks5://127.0.0.1:10808"
    assert _resolve_proxy("socks5://127.0.0.1:9999") == "socks5://127.0.0.1:9999"


def _fake_proc(info):
    class Proc:
        returncode = 0
        stdout = json.dumps(info)

    return Proc()


def test_fetch_youtube_passes_proxy_to_ytdlp_and_httpx(monkeypatch):
    _clear_proxy_env(monkeypatch)
    info = {
        "title": "Test video",
        "description": "About the video",
        "subtitles": {"fa": [{"ext": "vtt", "url": "https://example.com/subs.vtt"}]},
    }
    seen_cmd = {}

    def fake_run(cmd, **kwargs):
        seen_cmd["cmd"] = cmd
        return _fake_proc(info)

    monkeypatch.setattr("app.extractors.youtube.subprocess.run", fake_run)
    monkeypatch.setattr(
        "app.extractors.youtube._find_ytdlp", lambda: "/usr/bin/yt-dlp"
    )

    seen_client = {}

    def handler(request):
        return httpx.Response(
            200, text="WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nمتن زیرنویس\n"
        )

    class RecordingClient(httpx.Client):
        def __init__(self, *args, **kwargs):
            seen_client.update(kwargs)
            super().__init__(
                transport=httpx.MockTransport(handler),
                timeout=kwargs.get("timeout"),
            )

    monkeypatch.setattr("app.extractors.youtube.httpx.Client", RecordingClient)

    video = fetch_youtube(
        "https://youtu.be/dQw4w9WgXcQ", proxy="socks5://127.0.0.1:10808"
    )
    assert seen_cmd["cmd"][:5] == [
        "/usr/bin/yt-dlp",
        "--dump-single-json",
        "--skip-download",
        "--no-playlist",
        "--no-warnings",
    ]
    assert seen_cmd["cmd"][5:7] == ["--proxy", "socks5://127.0.0.1:10808"]
    assert seen_cmd["cmd"][7] == "https://youtu.be/dQw4w9WgXcQ"
    assert seen_client.get("proxy") == "socks5://127.0.0.1:10808"
    assert video["has_subtitles"] is True
    assert "متن زیرنویس" in video["text"]


def test_fetch_youtube_skips_client_when_no_subtitles(monkeypatch):
    _clear_proxy_env(monkeypatch)
    info = {"title": "No subs", "description": "Just a description"}
    monkeypatch.setattr(
        "app.extractors.youtube.subprocess.run",
        lambda *a, **k: _fake_proc(info),
    )
    monkeypatch.setattr(
        "app.extractors.youtube._find_ytdlp", lambda: "/usr/bin/yt-dlp"
    )

    def boom(*args, **kwargs):
        raise AssertionError("httpx.Client must not be created without subtitles")

    monkeypatch.setattr("app.extractors.youtube.httpx.Client", boom)
    video = fetch_youtube("https://youtu.be/dQw4w9WgXcQ")
    assert video["has_subtitles"] is False
    assert "Just a description" in video["text"]


def test_fetch_youtube_without_ytdlp_errors(monkeypatch):
    _clear_proxy_env(monkeypatch)
    monkeypatch.setattr("app.extractors.youtube._find_ytdlp", lambda: None)
    with pytest.raises(ExtractionError, match="yt-dlp"):
        fetch_youtube("https://youtu.be/dQw4w9WgXcQ")
