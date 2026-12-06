"""EPUB extractor — standard library only.

An EPUB is a ZIP of XHTML files. The reading order comes from the OPF
spine when it can be parsed; otherwise every ``.xhtml``/``.html`` file
in the archive is read in name order. Tags are stripped with a small
``HTMLParser`` (script/style content is skipped) and entities are
unescaped, so the result is plain readable text.
"""

import io
import re
import zipfile
from html import unescape
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

from app.extractors.errors import ExtractionError

_CONTAINER_NS = "{urn:oasis:names:tc:opendocument:xmlns:container}"
_OPF_NS = "{http://www.idpf.org/2007/opf}"


class _TextExtractor(HTMLParser):
    """Collect visible text; skip script/style, keep block boundaries."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "br"):
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr"):
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip == 0 and data.strip():
            self._parts.append(data)

    def text(self) -> str:
        raw = "".join(self._parts)
        raw = unescape(raw)
        raw = re.sub(r"[ \t]+", " ", raw)
        raw = re.sub(r"\n\s*\n+", "\n\n", raw)
        return raw.strip()


def _spine_order(archive: zipfile.ZipFile) -> list[str]:
    """File names in spine order, or [] when the OPF cannot be parsed."""
    try:
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        rootfile = container.find(f".//{_CONTAINER_NS}rootfile")
        if rootfile is None:
            return []
        opf_path = rootfile.get("full-path", "")
        opf_dir = opf_path.rsplit("/", 1)[0] if "/" in opf_path else ""
        opf = ET.fromstring(archive.read(opf_path))
        manifest = {
            item.get("id", ""): item.get("href", "")
            for item in opf.findall(f"{_OPF_NS}manifest/{_OPF_NS}item")
        }
        ordered: list[str] = []
        for ref in opf.findall(f"{_OPF_NS}spine/{_OPF_NS}itemref"):
            href = manifest.get(ref.get("idref", ""), "")
            if href:
                path = f"{opf_dir}/{href}" if opf_dir else href
                ordered.append(path)
        return ordered
    except (KeyError, ET.ParseError, zipfile.BadZipFile):
        return []


def extract_epub(data: bytes) -> str:
    if not data.startswith(b"PK\x03\x04"):
        raise ExtractionError("not an EPUB file (missing ZIP header)")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ExtractionError(f"not a valid EPUB file: {exc}") from exc
    with archive:
        names = _spine_order(archive)
        if not names:
            names = sorted(
                name
                for name in archive.namelist()
                if name.lower().endswith((".xhtml", ".html", ".htm"))
            )
        chapters: list[str] = []
        for name in names:
            try:
                raw = archive.read(name)
            except KeyError:
                continue
            parser = _TextExtractor()
            try:
                parser.feed(raw.decode("utf-8", errors="replace"))
            except Exception:
                continue
            text = parser.text()
            if text:
                chapters.append(text)
    return "\n\n".join(chapters).strip()
