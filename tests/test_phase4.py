"""Phase 4 tests: web/YouTube/OCR/audio sources + web discovery.

Network is never touched for real in the unit tests: fetchers are
monkeypatched or fed an httpx MockTransport. The only live external
call is Tesseract itself (installed locally, eng + fas) for the OCR
test — and that test renders its own image, so no fixture files live
in git.
"""

import io
import json
import socket
import wave

import httpx
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.extractors.discovery import (
    _follow_up_terms,
    parse_bing_html,
    search_web,
)
from app.extractors.errors import ExtractionError
from app.extractors.ocr import detect_image_format, extract_text_from_image
from app.extractors.web import extract_html_text, fetch_web_page, validate_public_url
from app.extractors.youtube import (
    _clean_json3,
    clean_vtt,
    extract_video_id,
    fetch_youtube,
)

# ---------------------------------------------------------------------------
# helpers


def _fake_getaddrinfo(monkeypatch):
    """Resolve example.com to a public IP, internal hosts to private ones."""

    def fake(host, port, proto=0, *args, **kwargs):
        mapping = {
            "example.com": "93.184.216.34",
            "localhost": "127.0.0.1",
            "internal.lan": "10.0.0.5",
        }
        ip = mapping.get(host, host)  # IP-literal hosts resolve to themselves
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    monkeypatch.setattr("app.extractors.web.socket.getaddrinfo", fake)


def _png_bytes(text="HELLO"):
    img = Image.new("RGB", (400, 120), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=64)
    except TypeError:  # very old Pillow without a size argument
        font = ImageFont.load_default()
    draw.text((10, 20), text, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _wav_bytes():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * 800)
    return buf.getvalue()


def _make_notebook(client):
    res = client.post("/api/notebooks", json={"title": "دفتر آزمایشی"})
    assert res.status_code == 201, res.text
    return res.json()["id"]


# ---------------------------------------------------------------------------
# web extractor


def test_extract_html_text_skips_scripts_and_styles():
    html = (
        "<html><head><title>عنوان صفحه</title><style>.x{}</style></head>"
        "<body><p>سلام دنیا</p><script>var x = 1;</script>"
        "<p>خط دوم</p></body></html>"
    )
    title, text = extract_html_text(html)
    assert title == "عنوان صفحه"
    assert text == "سلام دنیا\nخط دوم"
    assert "var x" not in text


def test_validate_public_url_rejects_private_and_bad_schemes(monkeypatch):
    _fake_getaddrinfo(monkeypatch)
    assert (
        validate_public_url("https://example.com/page")
        == "https://example.com/page"
    )
    for bad in (
        "http://localhost:8000/admin",
        "http://10.0.0.5/secret",
        "http://192.168.1.1/",
        "ftp://example.com/x",
        "https://example.com:bad/",
        "",
    ):
        with pytest.raises(ExtractionError):
            validate_public_url(bad)


def test_fetch_web_page_parses_title_and_text(monkeypatch):
    _fake_getaddrinfo(monkeypatch)

    def handler(request):
        assert request.url.host == "example.com"
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text="<html><head><title>Example</title></head>"
            "<body><p>Hello web</p></body></html>",
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    page = fetch_web_page("https://example.com/", client=client)
    assert page["title"] == "Example"
    assert page["text"] == "Hello web"
    assert page["url"] == "https://example.com/"


def test_fetch_web_page_rejects_redirect_to_private(monkeypatch):
    _fake_getaddrinfo(monkeypatch)

    def handler(request):
        if request.url.host == "example.com":
            return httpx.Response(
                301, headers={"location": "http://127.0.0.1/secret"}
            )
        return httpx.Response(200, text="secret")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ExtractionError, match="داخلی"):
        fetch_web_page("https://example.com/", client=client)


def test_fetch_web_page_rejects_non_html(monkeypatch):
    _fake_getaddrinfo(monkeypatch)

    def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/pdf"},
            content=b"%PDF-1.4",
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ExtractionError):
        fetch_web_page("https://example.com/file.pdf", client=client)


# ---------------------------------------------------------------------------
# youtube extractor


@pytest.mark.parametrize(
    "url, video_id",
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42s", "dQw4w9WgXcQ"),
    ],
)
def test_extract_video_id(url, video_id):
    assert extract_video_id(url) == video_id


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/watch?v=short",
        "https://www.youtube.com/watch",
        "not a url",
    ],
)
def test_extract_video_id_rejects_bad_urls(url):
    with pytest.raises(ExtractionError):
        extract_video_id(url)


def test_clean_vtt_strips_timestamps_and_tags():
    vtt = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:04.000\n"
        "Hello <b>world</b>\n\n"
        "00:00:04.000 --> 00:00:06.000\n"
        "Hello world\n\n"
        "00:00:06.000 --> 00:00:08.000\n"
        "Second line\n"
    )
    assert clean_vtt(vtt) == "Hello world\nSecond line"


def test_clean_json3_extracts_segments():
    payload = {
        "events": [
            {"segs": [{"utf8": "Hello "}, {"utf8": "there"}]},
            {"segs": [{"utf8": "Hello there"}]},
            {"segs": [{"utf8": "Next"}]},
        ]
    }
    assert _clean_json3(payload) == "Hello there\nNext"


def test_fetch_youtube_uses_subtitles_when_available(monkeypatch):
    info = {
        "title": "Test video",
        "description": "About the video",
        "subtitles": {
            "fa": [{"ext": "vtt", "url": "https://example.com/subs.vtt"}],
        },
    }

    class Proc:
        returncode = 0
        stdout = json.dumps(info)

    monkeypatch.setattr("app.extractors.youtube.shutil.which", lambda name: "/usr/bin/yt-dlp")
    monkeypatch.setattr(
        "app.extractors.youtube.subprocess.run", lambda *a, **k: Proc()
    )

    def handler(request):
        return httpx.Response(
            200, text="WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nمتن زیرنویس\n"
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    video = fetch_youtube("https://youtu.be/dQw4w9WgXcQ", client=client)
    assert video["video_id"] == "dQw4w9WgXcQ"
    assert video["title"] == "Test video"
    assert video["has_subtitles"] is True
    assert video["subtitle_lang"] == "fa"
    assert "متن زیرنویس" in video["text"]


def test_fetch_youtube_without_subtitles_uses_description(monkeypatch):
    info = {"title": "No subs", "description": "Just a description"}

    class Proc:
        returncode = 0
        stdout = json.dumps(info)

    monkeypatch.setattr("app.extractors.youtube.shutil.which", lambda name: "/usr/bin/yt-dlp")
    monkeypatch.setattr(
        "app.extractors.youtube.subprocess.run", lambda *a, **k: Proc()
    )
    video = fetch_youtube("https://youtu.be/dQw4w9WgXcQ")
    assert video["has_subtitles"] is False
    assert "زیرنویس" in video["text"]
    assert "Just a description" in video["text"]


def test_fetch_youtube_without_ytdlp_errors(monkeypatch):
    # Phase 8: yt-dlp is resolved next to the interpreter first, so the
    # missing-binary case is mocked at _find_ytdlp, not at shutil.which.
    monkeypatch.setattr("app.extractors.youtube._find_ytdlp", lambda: None)
    with pytest.raises(ExtractionError, match="yt-dlp"):
        fetch_youtube("https://youtu.be/dQw4w9WgXcQ")


# ---------------------------------------------------------------------------
# OCR extractor


def test_detect_image_format():
    assert detect_image_format(b"\x89PNG\r\n\x1a\nxxxx") == "png"
    assert detect_image_format(b"\xff\xd8\xff\xe0xxxx") == "jpeg"
    assert detect_image_format(b"RIFF\x00\x00\x00\x00WEBPxxxx") == "webp"
    assert detect_image_format(b"not an image") is None


def test_ocr_reads_rendered_text():
    text = extract_text_from_image(_png_bytes("HELLO"), lang="eng")
    assert "HELLO" in text.upper()


def test_ocr_missing_binary_errors(monkeypatch):
    monkeypatch.setattr("app.extractors.ocr.shutil.which", lambda name: None)
    with pytest.raises(ExtractionError, match="Tesseract"):
        extract_text_from_image(_png_bytes("HELLO"))


def test_ocr_rejects_non_image_bytes():
    with pytest.raises(ExtractionError):
        extract_text_from_image(b"this is not an image")


# ---------------------------------------------------------------------------
# discovery


_BING_HTML = """
<html><body><ol id="b_results">
<li class="b_algo"><link rel="stylesheet" href="https://r.bing.com/x.css" type="text/css"/><h2><a target="_blank" href="https://www.bing.com/ck/a?!&amp;&amp;p=x&amp;u=a1aHR0cHM6Ly9leGFtcGxlLmNvbS9maXJzdA==&amp;ntb=1">First result</a></h2><div class="b_caption"><p><span>First snippet text</span><a class="b_algoReadMore" href="#">more</a></p></div></li>
<li class="b_algo"><h2><a target="_blank" href="https://example.com/second">Second result</a></h2><div class="b_caption"><p><span>Second snippet</span></p></div></li>
</ol></body></html>
"""


def test_parse_bing_html_unwraps_redirect_links():
    results = parse_bing_html(_BING_HTML)
    assert len(results) == 2
    assert results[0] == {
        "title": "First result",
        "url": "https://example.com/first",
        "snippet": "First snippet text",
    }
    assert results[1]["url"] == "https://example.com/second"


def test_follow_up_terms_pick_frequent_content_words():
    results = [
        {"title": "Python programming tutorial"},
        {"title": "Python programming guide"},
        {"title": "Cooking recipes"},
    ]
    terms = _follow_up_terms(results)
    assert "python" in terms
    assert "programming" in terms


def test_search_web_fast_and_deep_merge(monkeypatch):
    calls = []

    def fake_get(query):
        calls.append(query)
        return _BING_HTML

    fast = search_web("python", depth="fast", http_get=fake_get)
    assert len(fast) == 2
    assert calls == ["python"]

    calls.clear()
    deep = search_web("python programming", depth="deep", http_get=fake_get)
    assert len(deep) == 2  # same two URLs, de-duplicated
    assert len(calls) == 2
    assert calls[0] == "python programming"
    assert calls[1].startswith("python programming ")


def test_search_web_empty_results_errors():
    with pytest.raises(ExtractionError):
        search_web("nothing", http_get=lambda q: "<html></html>")


# ---------------------------------------------------------------------------
# sources API (phase 4 endpoints)


def test_create_web_source(client, monkeypatch):
    notebook_id = _make_notebook(client)
    monkeypatch.setattr(
        "app.services.source_service.fetch_web_page",
        lambda url: {"url": url, "title": "Example page", "text": "متن صفحه وب"},
    )
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/web",
        json={"url": "https://example.com/page"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["kind"] == "web"
    assert body["title"] == "Example page"
    assert body["content_text"] == "متن صفحه وب"
    assert body["original_name"] == "https://example.com/page"
    assert body["selected"] is True


def test_create_web_source_rejects_bad_url(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/web",
        json={"url": "not a url"},
    )
    assert res.status_code == 422


def test_create_web_source_fetch_failure_is_422(client, monkeypatch):
    notebook_id = _make_notebook(client)

    def _fail(url):
        raise ExtractionError("صفحه در دسترس نیست")

    monkeypatch.setattr("app.services.source_service.fetch_web_page", _fail)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/web",
        json={"url": "https://example.com/page"},
    )
    assert res.status_code == 422
    assert "صفحه" in res.json()["detail"]


def test_create_youtube_source(client, monkeypatch):
    notebook_id = _make_notebook(client)
    monkeypatch.setattr(
        "app.services.source_service.fetch_youtube",
        lambda url: {
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "video_id": "dQw4w9WgXcQ",
            "title": "Video title",
            "text": "subtitle text",
            "subtitle_lang": "en",
            "has_subtitles": True,
        },
    )
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/youtube",
        json={"url": "https://youtu.be/dQw4w9WgXcQ"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "youtube"
    assert res.json()["content_text"] == "subtitle text"


def test_create_youtube_source_rejects_non_youtube(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/youtube",
        json={"url": "https://example.com/watch?v=dQw4w9WgXcQ"},
    )
    assert res.status_code == 422


def test_upload_image_source_uses_ocr(client, monkeypatch, uploads_dir):
    notebook_id = _make_notebook(client)
    monkeypatch.setattr(
        "app.services.source_service.extract_text_from_image",
        lambda data: "متن خوانده‌شده از عکس",
    )
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/image",
        files={"file": ("note.png", _png_bytes("HELLO"), "image/png")},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["kind"] == "image"
    assert body["content_text"] == "متن خوانده‌شده از عکس"
    assert body["file_path"] is not None
    assert (uploads_dir / body["file_path"]).exists()


def test_upload_image_source_rejects_non_image(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/image",
        files={"file": ("note.png", b"not an image", "image/png")},
    )
    assert res.status_code == 422


def test_upload_image_source_rejects_wrong_extension(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/image",
        files={"file": ("note.txt", b"hello", "text/plain")},
    )
    assert res.status_code == 415


def test_upload_audio_source_with_transcript(client, uploads_dir):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/audio",
        files={"file": ("talk.wav", _wav_bytes(), "audio/wav")},
        data={"transcript": "متن پیاده‌شده سخنرانی"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["kind"] == "audio"
    assert body["content_text"] == "متن پیاده‌شده سخنرانی"
    assert (uploads_dir / body["file_path"]).exists()


def test_upload_audio_source_requires_transcript(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/audio",
        files={"file": ("talk.wav", _wav_bytes(), "audio/wav")},
        data={"transcript": "   "},
    )
    assert res.status_code == 422


def test_upload_audio_source_rejects_wrong_format(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/audio",
        files={"file": ("talk.txt", b"hello", "text/plain")},
        data={"transcript": "متن"},
    )
    assert res.status_code == 415


def test_discover_returns_candidates_without_storing(client, monkeypatch):
    notebook_id = _make_notebook(client)
    candidates = [
        {"title": "Found page", "url": "https://example.com/found", "snippet": "snip"},
    ]
    monkeypatch.setattr(
        "app.services.source_service.search_web",
        lambda query, depth="fast": candidates,
    )
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/discover",
        json={"query": "python", "depth": "fast"},
    )
    assert res.status_code == 200, res.text
    assert res.json() == candidates
    # Nothing was stored as a source.
    listed = client.get(f"/api/notebooks/{notebook_id}/sources")
    assert listed.json() == []


def test_discover_validates_depth(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/discover",
        json={"query": "python", "depth": "sideways"},
    )
    assert res.status_code == 422


def test_web_source_is_readable_by_guide_and_chat(client, monkeypatch):
    notebook_id = _make_notebook(client)
    monkeypatch.setattr(
        "app.services.source_service.fetch_web_page",
        lambda url: {
            "url": url,
            "title": "Python guide",
            "text": "پایتون یک زبان برنامه‌نویسی است.\nپایتون برای داده و وب کاربرد دارد.",
        },
    )
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/web",
        json={"url": "https://example.com/python"},
    )
    source_id = res.json()["id"]
    guide = client.get(
        f"/api/notebooks/{notebook_id}/sources/{source_id}/guide"
    )
    assert guide.status_code == 200
    assert guide.json()["word_count"] > 0
    answer = client.post(
        f"/api/notebooks/{notebook_id}/chat",
        json={"question": "پایتون چیست؟"},
    )
    assert answer.status_code == 200, answer.text
    assert answer.json()["found"] is True
    assert answer.json()["citations"]
