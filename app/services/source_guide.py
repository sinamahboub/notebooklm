"""Rule-based source guide (phase 2).

No model is involved on purpose: the local model is a 0.5B instruct
model, so summary, key points, keywords and the table of contents are
computed from the text itself — deterministic, testable, and working
even when Ollama is down (see the phase-0 report). The guide is built
from ``content_text`` only; nothing is sent anywhere.
"""

import re
from collections import Counter

# Frequent Persian words that carry no topic meaning.
STOPWORDS = frozenset(
    {
        "و", "در", "به", "از", "که", "این", "آن", "است", "می", "را", "با",
        "برای", "تا", "یا", "هم", "نه", "اگر", "اما", "چون", "چه", "همه",
        "هر", "یک", "دو", "سه", "بود", "شد", "کرد", "شود", "کنند", "های",
        "ها", "تر", "ترین", "روی", "زیر", "بین", "بعد", "قبل", "درباره",
        "مانند", "یعنی", "بنابراین", "همچنین", "ولی", "پس", "خیلی",
        "بسیار", "دیگر", "آنها", "ایشان", "خود", "شما", "ما", "من", "تو",
        "او", "the", "and", "for", "with", "that", "this", "from", "are",
        "was", "have", "has", "will", "would", "can", "not", "but",
    }
)

_WORD_RE = re.compile(r"[\u0600-\u06FFA-Za-z0-9]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!؟])\s+|\n+")
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_NUMBERED_HEADING_RE = re.compile(r"^\s*(?:\d+|[۰-۹]+)[.)]\s+(\S.{0,80})$")

MAX_SUMMARY_CHARS = 600
MAX_SUMMARY_SENTENCES = 3
MAX_KEY_POINTS = 5
MAX_KEYWORDS = 10
MIN_WORD_LENGTH = 3


def split_sentences(text: str) -> list[str]:
    """Split text into sentences on . ! ؟ and line breaks.

    Markdown heading lines are not sentences — they belong to the
    table of contents, not to the summary or the key points.
    """
    parts = _SENTENCE_SPLIT_RE.split(text)
    return [
        part.strip()
        for part in parts
        if part.strip() and not part.strip().startswith("#")
    ]


def count_words(text: str) -> int:
    return len(_WORD_RE.findall(text))


def extract_keywords(text: str, limit: int = MAX_KEYWORDS) -> list[str]:
    """Most frequent meaningful words (len >= 3, stopwords removed)."""
    words = [
        word.lower()
        for word in _WORD_RE.findall(text)
        if len(word) >= MIN_WORD_LENGTH and word.lower() not in STOPWORDS
    ]
    return [word for word, _ in Counter(words).most_common(limit)]


def build_summary(text: str) -> str:
    """First sentences of the text, capped — the honest extractive summary."""
    sentences = split_sentences(text)
    summary = " ".join(sentences[:MAX_SUMMARY_SENTENCES])
    return summary[:MAX_SUMMARY_CHARS].strip()


def build_key_points(text: str) -> list[str]:
    """Top sentences by keyword overlap, kept in original order."""
    sentences = split_sentences(text)
    if len(sentences) <= MAX_SUMMARY_SENTENCES:
        return []
    keywords = set(extract_keywords(text, limit=20))
    scored: list[tuple[int, int, str]] = []
    for index, sentence in enumerate(sentences):
        words = {word.lower() for word in _WORD_RE.findall(sentence)}
        score = len(words & keywords)
        if score:
            scored.append((score, index, sentence))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(scored[:MAX_KEY_POINTS], key=lambda item: item[1])
    return [sentence for _, _, sentence in chosen]


def build_toc(text: str) -> list[str]:
    """Headings: Markdown (# ...) and numbered headings (1. ... / ۱. ...)."""
    toc: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        md = _MD_HEADING_RE.match(line)
        if md:
            toc.append(md.group(2).strip())
            continue
        numbered = _NUMBERED_HEADING_RE.match(line)
        if numbered:
            toc.append(numbered.group(1).strip())
    return toc


def build_guide(content_text: str) -> dict:
    """Full source guide for one source's extracted text."""
    text = content_text or ""
    return {
        "summary": build_summary(text),
        "key_points": build_key_points(text),
        "keywords": extract_keywords(text),
        "toc": build_toc(text),
        "word_count": count_words(text),
    }
