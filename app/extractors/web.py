"""Web-page source extractor (phase 4).

Fetches a public web page and returns its title plus visible text.
Security (agent 10 review scope): only http/https, no userinfo in the
URL, and the resolved host must be a globally routable address — SSRF
against localhost / private networks is rejected before any request,
including on every redirect hop. Bodies are capped at 5 MB and only
``text/html`` is accepted. Parsing is standard-library only.
"""

import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from app.extractors.errors import ExtractionError

MAX_WEB_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
USER_AGENT = "NotebookLM/0.1 (+local research notebook)"


def validate_public_url(raw_url: str) -> str:
    """Validate the URL shape and that its host resolves to public IPs.

    Returns the cleaned URL. Raises :class:`ExtractionError` with a
    Persian message for anything unsafe or unresolvable.
    """
    url = (raw_url or "").strip()
    if not url:
        raise ExtractionError("نشانی صفحه خالی است")
    if len(url) > 2000:
        raise ExtractionError("نشانی صفحه خیلی طولانی است")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ExtractionError("فقط نشانی‌های http و https پذیرفته می‌شوند")
    if parsed.username or parsed.password:
        raise ExtractionError("نشانی نباید نام کاربری یا رمز داشته باشد")
    host = parsed.hostname
    if not host:
        raise ExtractionError("نشانی صفحه معتبر نیست")
    try:
        port = parsed.port or 443
    except ValueError as exc:
        raise ExtractionError("نشانی صفحه معتبر نیست") from exc
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as exc:
        raise ExtractionError(f"میزبان صفحه پیدا نشد: {host}") from exc
    if not infos:
        raise ExtractionError(f"میزبان صفحه پیدا نشد: {host}")
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError as exc:
            raise ExtractionError("نشانی میزبان معتبر نیست") from exc
        if not ip.is_global:
            raise ExtractionError(
                "نشانی‌های داخلی و محلی (localhost و شبکه خصوصی) پذیرفته نمی‌شوند"
            )
    return url


class _VisibleTextParser(HTMLParser):
    """Collects <title> and visible body text, skipping non-content tags."""

    _SKIP = {"script", "style", "noscript", "template", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self._in_title = False
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "title":
            self._in_title = True
        elif tag in self._SKIP:
            self._skip_depth += 1
        elif tag in ("p", "div", "article", "section", "li", "h1", "h2", "h3",
                     "h4", "h5", "h6", "br", "tr"):
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag in self._SKIP and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in ("p", "div", "article", "section", "li"):
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.text_parts.append(data)


def extract_html_text(html: str) -> tuple[str, str]:
    """Return ``(title, visible_text)`` for an HTML document."""
    parser = _VisibleTextParser()
    parser.feed(html)
    parser.close()
    title = " ".join("".join(parser.title_parts).split())
    lines = []
    for line in "".join(parser.text_parts).split("\n"):
        line = " ".join(line.split())
        if line:
            lines.append(line)
    return title, "\n".join(lines)


def fetch_web_page(url: str, client: httpx.Client | None = None) -> dict:
    """Fetch ``url`` and return ``{"url", "title", "text"}``.

    ``client`` is injectable for tests; otherwise a short-lived client
    is created. Redirects are followed manually so every hop is
    re-validated with :func:`validate_public_url`.
    """
    current = validate_public_url(url)
    own_client = client is None
    client = client or httpx.Client(
        timeout=httpx.Timeout(15.0), headers={"User-Agent": USER_AGENT}
    )
    try:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                response = client.get(current, follow_redirects=False)
            except httpx.HTTPError as exc:
                raise ExtractionError(
                    f"دریافت صفحه ممکن نشد: {type(exc).__name__}"
                ) from exc
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    raise ExtractionError("تغییرمسیر صفحه نشانی ندارد")
                current = validate_public_url(str(httpx.URL(current).join(location)))
                continue
            if response.status_code != 200:
                raise ExtractionError(
                    f"صفحه در دسترس نیست (وضعیت {response.status_code})"
                )
            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type.lower():
                raise ExtractionError("فقط صفحه‌های وب (HTML) پذیرفته می‌شوند")
            size = 0
            chunks: list[bytes] = []
            for chunk in response.iter_bytes(64 * 1024):
                size += len(chunk)
                if size > MAX_WEB_BYTES:
                    raise ExtractionError("حجم صفحه بیشتر از ۵ مگابایت است")
                chunks.append(chunk)
            html = b"".join(chunks).decode(
                response.encoding or "utf-8", errors="replace"
            )
            title, text = extract_html_text(html)
            if not text:
                raise ExtractionError("متنی در این صفحه پیدا نشد")
            return {
                "url": current,
                "title": title or current,
                "text": text,
            }
        raise ExtractionError("تغییرمسیر صفحه بیش از حد مجاز است")
    finally:
        if own_client:
            client.close()
