"""Source discovery (phase 4) — fast and deep web research.

Rule-based, like the Space version: no external API key. Search goes
through Bing's public HTML results page (DuckDuckGo's HTML endpoint
answers Python HTTP clients with a 202 challenge page on this network,
while Bing answers 200 — verified live 2026-12-02) and result links
are parsed with the standard library. Fast mode runs one query; deep
mode runs a follow-up query built from the most frequent content words
of the first results, then merges and de-duplicates. Discovery only
returns candidates — adding one as a source goes through the web
extractor, so every stored source is a real fetched page.
"""

import base64
import binascii
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

import httpx

from app.extractors.errors import ExtractionError

SEARCH_URL = "https://www.bing.com/search"
USER_AGENT = "NotebookLM/0.1 (+local research notebook)"
FAST_LIMIT = 5
DEEP_LIMIT = 8

_STOPWORDS = frozenset(
    """
    the a an and or of to in on for with from by at as is are was were be
    been this that these those it its you your he she we they them his her
    our their not no do does did have has had will would can could should
    about into over under after before between through during each other
    more most some any all only own same so than too very just also
    و در به از با که را این آن یا برای بر تا است هست بود شود می کند کنند
    شده شده‌اند اگر اما چون وقتی همه هیچ چیز کار
    """.split()
)


def _unwrap_bing_url(href: str) -> str:
    """Bing wraps results in /ck/a?...&u=a1<base64-url>; unwrap it."""
    parsed = urlparse(href)
    if "bing.com" in (parsed.hostname or "") and parsed.path.startswith("/ck/"):
        encoded = parse_qs(parsed.query).get("u", [""])[0]
        for candidate in (encoded, encoded[2:]):
            try:
                padded = candidate + "=" * (-len(candidate) % 4)
                target = base64.urlsafe_b64decode(padded).decode("utf-8")
            except (binascii.Error, UnicodeDecodeError, ValueError):
                continue
            if target.startswith(("http://", "https://")):
                return target
        return ""
    return href


class _BingParser(HTMLParser):
    """Parses Bing HTML results: one ``li.b_algo`` per result.

    The title link is the ``<a>`` inside ``<h2>``; the snippet is the
    first ``<p>`` inside ``<div class="b_caption">`` (its trailing
    "read more" link is skipped).
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict] = []
        self._current: dict | None = None
        self._depth = 0
        self._in_h2 = False
        self._in_title_link = False
        self._in_caption = False
        self._in_snippet = False
        self._skip_link = False

    # Void elements never emit an end tag, so they must not move depth.
    _VOID = frozenset(
        {"area", "base", "br", "col", "embed", "hr", "img", "input",
         "link", "meta", "param", "source", "track", "wbr"}
    )

    def handle_starttag(self, tag: str, attrs: list) -> None:
        attrs_dict = dict(attrs)
        classes = (attrs_dict.get("class") or "").split()
        if tag == "li" and "b_algo" in classes and self._current is None:
            self._current = {"url": "", "title": "", "snippet": ""}
            self._depth = 1
            return
        if self._current is None or tag in self._VOID:
            return
        self._depth += 1
        if tag == "h2":
            self._in_h2 = True
        elif tag == "a" and self._in_h2 and not self._current["url"]:
            self._current["url"] = _unwrap_bing_url(attrs_dict.get("href") or "")
            self._in_title_link = True
        elif tag == "div" and "b_caption" in classes:
            self._in_caption = True
        elif tag == "p" and self._in_caption and not self._current["snippet"]:
            self._in_snippet = True
        elif tag == "a" and self._in_snippet:
            self._skip_link = True

    def handle_endtag(self, tag: str) -> None:
        if self._current is None or tag in self._VOID:
            return
        if tag == "li":
            self._depth -= 1
            if self._depth <= 0:
                item = self._current
                self._current = None
                self._in_h2 = self._in_title_link = False
                self._in_caption = self._in_snippet = self._skip_link = False
                title = " ".join(item["title"].split())
                snippet = " ".join(item["snippet"].split())
                url = item["url"].strip()
                if title and url:
                    self.results.append(
                        {"title": title, "url": url, "snippet": snippet}
                    )
                return
        self._depth -= 1
        if tag == "h2":
            self._in_h2 = False
        elif tag == "a" and self._in_title_link:
            self._in_title_link = False
        elif tag == "div" and self._in_caption:
            self._in_caption = False
        elif tag == "p" and self._in_snippet:
            self._in_snippet = False
        elif tag == "a" and self._skip_link:
            self._skip_link = False

    def handle_data(self, data: str) -> None:
        if self._current is None:
            return
        if self._in_title_link:
            self._current["title"] += data
        elif self._in_snippet and not self._skip_link:
            self._current["snippet"] += data


def parse_bing_html(html: str) -> list[dict]:
    """Return ``[{title, url, snippet}]`` for a Bing results page."""
    parser = _BingParser()
    parser.feed(html)
    parser.close()
    return parser.results


def _follow_up_terms(results: list[dict], limit: int = 3) -> list[str]:
    """Most frequent content words of the first results' titles."""
    counts: dict[str, int] = {}
    for item in results[:3]:
        for word in re.findall(r"[\w\u0600-\u06FF]{4,}", item["title"].lower()):
            if word in _STOPWORDS:
                continue
            counts[word] = counts.get(word, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [word for word, _ in ranked[:limit]]


def search_web(
    query: str,
    depth: str = "fast",
    http_get=None,
) -> list[dict]:
    """Search the web; ``depth`` is ``fast`` (one query) or ``deep``.

    ``http_get`` is injectable for tests (a callable taking the query
    and returning the raw HTML); otherwise httpx is used.
    """
    query = (query or "").strip()
    if not query:
        raise ExtractionError("موضوع پژوهش خالی است")
    if len(query) > 200:
        raise ExtractionError("موضوع پژوهش خیلی طولانی است")
    if depth not in ("fast", "deep"):
        raise ExtractionError("عمق پژوهش معتبر نیست")

    def _run(q: str) -> list[dict]:
        if http_get is not None:
            html = http_get(q)
        else:
            try:
                with httpx.Client(
                    timeout=httpx.Timeout(20.0),
                    headers={"User-Agent": USER_AGENT},
                    follow_redirects=True,
                ) as client:
                    resp = client.get(SEARCH_URL, params={"q": q})
                    resp.raise_for_status()
                    html = resp.text
            except httpx.HTTPError as exc:
                raise ExtractionError("جستجوی وب ممکن نشد") from exc
        return parse_bing_html(html)

    results = _run(query)
    limit = FAST_LIMIT
    if depth == "deep":
        limit = DEEP_LIMIT
        terms = _follow_up_terms(results)
        if terms:
            follow_up = f"{query} {' '.join(terms)}"
            if follow_up != query:
                results = results + _run(follow_up)
    seen: set[str] = set()
    merged: list[dict] = []
    for item in results:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        merged.append(item)
        if len(merged) >= limit:
            break
    if not merged:
        raise ExtractionError("برای این موضوع نتیجه‌ای در وب پیدا نشد")
    return merged
