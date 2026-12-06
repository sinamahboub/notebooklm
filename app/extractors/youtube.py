"""YouTube source extractor (phase 4).

Only metadata is fetched — the video itself is never downloaded.
``yt-dlp --dump-single-json`` gives the title, description and the
subtitle-track URLs; the best Persian (then English) track is fetched
and its timestamps stripped. When no subtitle track exists, the title
plus description is the source text and that is stated in the text.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from app.extractors.errors import ExtractionError

_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_TIMESTAMP_RE = re.compile(
    r"^\d{2}:\d{2}:\d{2}[.,]\d{3}\s+-->\s+\d{2}:\d{2}:\d{2}[.,]\d{3}.*$"
)
_TAG_RE = re.compile(r"<[^>]+>")
_SUBTITLE_LANGS = ("fa", "en")


def _find_ytdlp() -> str | None:
    """Find the yt-dlp binary: next to the running interpreter first.

    yt-dlp is a project dependency installed in the venv, which is not
    on PATH when the server starts without activating it.
    """
    venv_ytdlp = Path(sys.executable).parent / "yt-dlp"
    if venv_ytdlp.is_file() and os.access(venv_ytdlp, os.X_OK):
        return str(venv_ytdlp)
    return shutil.which("yt-dlp")


def _resolve_proxy(explicit: str | None = None) -> str | None:
    """Return the proxy URL for YouTube, if one is configured.

    ``YOUTUBE_PROXY`` wins, then the standard ``HTTPS_PROXY`` /
    ``HTTP_PROXY`` variables. YouTube is unreachable without a proxy
    from networks where it is filtered.
    """
    for value in (
        explicit,
        os.environ.get("YOUTUBE_PROXY"),
        os.environ.get("HTTPS_PROXY"),
        os.environ.get("HTTP_PROXY"),
    ):
        if value and value.strip():
            return value.strip()
    return None


def extract_video_id(raw_url: str) -> str:
    """Return the 11-char video id for a YouTube URL, else raise."""
    url = (raw_url or "").strip()
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in _YOUTUBE_HOSTS:
        raise ExtractionError("فقط لینک یوتیوب پذیرفته می‌شود")
    video_id = ""
    if host in ("youtu.be", "www.youtu.be"):
        video_id = parsed.path.strip("/").split("/")[0]
    elif parsed.path.startswith("/shorts/"):
        parts = parsed.path.split("/")
        video_id = parts[2] if len(parts) > 2 else ""
    elif parsed.path.startswith(("/embed/", "/live/", "/v/")):
        parts = parsed.path.split("/")
        video_id = parts[2] if len(parts) > 2 else ""
    else:
        video_id = parse_qs(parsed.query).get("v", [""])[0]
    if not _VIDEO_ID_RE.match(video_id or ""):
        raise ExtractionError("شناسه ویدیوی یوتیوب در لینک پیدا نشد")
    return video_id


def clean_vtt(vtt_text: str) -> str:
    """Strip timestamps, tags and cue numbers from WebVTT text."""
    lines: list[str] = []
    for raw in vtt_text.splitlines():
        line = raw.strip()
        if not line or line.upper().startswith("WEBVTT"):
            continue
        if line.upper().startswith(("NOTE", "STYLE", "REGION")):
            continue
        if _TIMESTAMP_RE.match(line) or line.isdigit():
            continue
        line = _TAG_RE.sub("", line)
        line = " ".join(line.split())
        if not line:
            continue
        if not lines or lines[-1] != line:
            lines.append(line)
    return "\n".join(lines)


def _clean_json3(payload: dict) -> str:
    """Extract plain text from a YouTube json3 subtitle payload."""
    lines: list[str] = []
    for event in payload.get("events", []):
        parts = []
        for seg in event.get("segs", []):
            text = (seg.get("utf8") or "").strip()
            if text:
                parts.append(text)
        line = " ".join(" ".join(parts).split())
        if line and (not lines or lines[-1] != line):
            lines.append(line)
    return "\n".join(lines)


def _pick_subtitle_url(info: dict) -> tuple[str, str] | None:
    """Pick (lang, url) for the best subtitle track, fa first then en."""
    for key in ("subtitles", "automatic_captions"):
        tracks = info.get(key) or {}
        for lang in _SUBTITLE_LANGS:
            formats = tracks.get(lang) or []
            for fmt in formats:
                if fmt.get("ext") in ("vtt", "json3", "srv3", "srv2", "srv1", "ttml"):
                    url = fmt.get("url")
                    if url:
                        return lang, url
    return None


def fetch_youtube(
    url: str,
    client: httpx.Client | None = None,
    proxy: str | None = None,
) -> dict:
    """Fetch a YouTube video title, description and subtitles.

    Returns a dict with url, video_id, title, text, subtitle_lang and
    has_subtitles. The video file is never downloaded. ``proxy`` is an
    optional proxy URL (``YOUTUBE_PROXY`` / ``HTTPS_PROXY`` are used
    when it is not given).
    """
    video_id = extract_video_id(url)
    proxy = _resolve_proxy(proxy)
    ytdlp = _find_ytdlp()
    if ytdlp is None:
        raise ExtractionError(
            "ابزار yt-dlp روی سیستم نصب نیست؛ برای منبع یوتیوب آن را نصب کنید"
        )
    cmd = [ytdlp, "--dump-single-json", "--skip-download", "--no-playlist",
           "--no-warnings"]
    if proxy:
        cmd += ["--proxy", proxy]
    cmd.append(url)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True, text=True, timeout=90,
        )
    except subprocess.TimeoutExpired as exc:
        raise ExtractionError("دریافت اطلاعات ویدیو بیش از حد طول کشید") from exc
    except OSError as exc:
        raise ExtractionError("اجرای yt-dlp ممکن نشد") from exc
    if proc.returncode != 0:
        raise ExtractionError("دریافت اطلاعات ویدیو ممکن نشد؛ لینک را بررسی کنید")
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ExtractionError("پاسخ yt-dlp خوانا نبود") from exc
    title = (info.get("title") or "").strip() or f"YouTube {video_id}"
    description = (info.get("description") or "").strip()
    subtitle_text = ""
    subtitle_lang: str | None = None
    picked = _pick_subtitle_url(info)
    if picked is not None:
        subtitle_lang, sub_url = picked
        own_client = client is None
        client = client or httpx.Client(
            timeout=httpx.Timeout(20.0), proxy=proxy
        )
        try:
            try:
                resp = client.get(sub_url)
                resp.raise_for_status()
                if "json3" in sub_url:
                    subtitle_text = _clean_json3(resp.json())
                else:
                    subtitle_text = clean_vtt(resp.text)
            except (httpx.HTTPError, ValueError, json.JSONDecodeError):
                subtitle_text = ""
                subtitle_lang = None
        finally:
            if own_client:
                client.close()
    parts = []
    if subtitle_text:
        parts.append(subtitle_text)
    else:
        parts.append("زیرنویس برای این ویدیو در دسترس نیست؛ متن زیر توضیحات ویدیو است.")
    if description:
        parts.append(description)
    return {
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "video_id": video_id,
        "title": title,
        "text": "\n\n".join(parts),
        "subtitle_lang": subtitle_lang,
        "has_subtitles": bool(subtitle_text),
    }
