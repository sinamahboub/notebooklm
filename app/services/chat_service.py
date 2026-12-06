"""Chat service — answers only from the notebook's selected sources (phase 3).

The local model is a 0.5B instruct model, so the answer itself is
**extractive and rule-based on purpose**: sentences are scored against
the question by meaningful-word overlap, the top sentences are quoted
word-for-word, and every citation is verified by a text match against
its source before it is returned. The model is never asked to produce
citations, and the pipeline works the same with Ollama down.

Honesty rules (all Persian, all stored in the chat history):
- notebook with no sources -> ``empty_notebook``
- sources exist but none selected -> ``no_selected_sources``
- no sentence shares a meaningful word with the question ->
  ``not_in_sources`` ("in the sources" is never invented)

A notebook's ``custom_instruction`` changes the chat tone: a short
instruction caps the citations, a detailed one allows more, and a
"simple language" instruction rewords the framing line.
"""

from sqlalchemy.orm import Session

from app.core.security import MAX_INSTRUCTION_LENGTH, clean_text, normalize_persian_text
from app.models import ChatMessage, Note, Notebook, Source
from app.services.notebook_service import NotebookNotFoundError
from app.services.source_guide import (
    STOPWORDS,
    _WORD_RE,
    extract_keywords,
    split_sentences,
)

MAX_QUESTION_LENGTH = 2000
MAX_CITATIONS = 5
MAX_CITATIONS_SHORT = 2
MAX_SUGGESTED_QUESTIONS = 3

NOT_IN_SOURCES = "در منابع نیست. جواب این سؤال در منابع انتخاب‌شده پیدا نشد."
EMPTY_NOTEBOOK = (
    "این دفترچه هنوز منبعی ندارد. اول یک منبع اضافه کن تا بتوانم از روی آن جواب بدهم."
)
NO_SELECTED_SOURCES = (
    "هیچ منبعی برای چت انتخاب نشده است. از فهرست منابع، دست‌کم یک منبع را انتخاب کن."
)

# Question words carry no topic meaning and must not score a sentence.
QUESTION_WORDS = frozenset(
    {
        "چیست", "چی", "چه", "چرا", "چگونه", "چطور", "کجاست", "کجا", "کی",
        "کدام", "کدامیک", "آیا", "چند", "چقدر", "بگو", "بگویید", "توضیح",
        "بده", "بدهید", "است", "هست", "بود", "می", "را", "در", "به", "از",
        "که", "این", "آن", "با", "برای", "تا", "یا", "هم", "نه", "اگر",
    }
)


class ChatMessageNotFoundError(LookupError):
    def __init__(self, message_id: int):
        super().__init__(f"Chat message {message_id} not found")
        self.message_id = message_id


def _meaningful_words(text: str) -> set[str]:
    """Lower-cased topic words: length >= 3, no stopwords, no question words."""
    words = {
        word.lower()
        for word in _WORD_RE.findall(text)
        if len(word) >= 3
        and word.lower() not in STOPWORDS
        and word.lower() not in QUESTION_WORDS
    }
    return words


def _score_sentence(question_words: set[str], sentence: str) -> int:
    """Overlap of meaningful words between question and sentence."""
    words = _meaningful_words(sentence)
    return len(question_words & words)


def _sentence_in_source(sentence: str, content_text: str) -> bool:
    """Verify a citation: the exact sentence must occur in the source text."""
    normalised_source = normalize_persian_text(content_text)
    return normalize_persian_text(sentence) in normalised_source


def _framing_and_limit(custom_instruction: str | None) -> tuple[str, int]:
    """Tone from the notebook's custom instruction (phase 3 personalisation)."""
    instruction = (custom_instruction or "").strip()
    if "خلاصه" in instruction or "مختصر" in instruction:
        framing = "خلاصه، بر اساس منابع:"
        limit = MAX_CITATIONS_SHORT
    elif "مفصل" in instruction or "کامل" in instruction:
        framing = "بر اساس منابع انتخاب‌شده:"
        limit = MAX_CITATIONS
    else:
        framing = "بر اساس منابع انتخاب‌شده:"
        limit = 3
    if "ساده" in instruction:
        framing = "به زبان ساده، " + framing[0].lower() + framing[1:]
    return framing, limit


def _suggested_questions(combined_text: str) -> list[str]:
    """Follow-up questions from the sources' own keywords (rule-based)."""
    keywords = extract_keywords(combined_text, limit=MAX_SUGGESTED_QUESTIONS)
    return [f"«{keyword}» در منابع چه گفته شده است؟" for keyword in keywords]


class ChatService:
    def __init__(self, db: Session):
        self.db = db

    def _notebook(self, notebook_id: int) -> Notebook:
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)
        return notebook

    def ask(self, notebook_id: int, question: str) -> dict:
        """Answer one question; user + assistant turns are stored."""
        notebook = self._notebook(notebook_id)
        question = clean_text(question, max_length=MAX_QUESTION_LENGTH)

        sources = (
            self.db.query(Source)
            .filter(Source.notebook_id == notebook_id)
            .order_by(Source.starred.desc(), Source.id.asc())
            .all()
        )
        selected = [s for s in sources if s.selected and s.content_text.strip()]

        user_message = ChatMessage(
            notebook_id=notebook_id, role="user", content=question, citations=None
        )
        self.db.add(user_message)
        self.db.flush()

        if not sources:
            answer, reason, citations, suggested = EMPTY_NOTEBOOK, "empty_notebook", [], []
        elif not selected:
            answer, reason, citations, suggested = (
                NO_SELECTED_SOURCES, "no_selected_sources", [], []
            )
        else:
            answer, reason, citations, suggested = self._answer_from_sources(
                notebook, selected, question
            )

        assistant_message = ChatMessage(
            notebook_id=notebook_id,
            role="assistant",
            content=answer,
            citations=[
                {"source_id": c["source_id"], "quote": c["quote"]} for c in citations
            ] or None,
        )
        self.db.add(assistant_message)
        self.db.commit()
        self.db.refresh(assistant_message)
        return {
            "answer": answer,
            "found": reason is None,
            "reason": reason,
            "citations": citations,
            "suggested_questions": suggested,
            "message_id": assistant_message.id,
            "custom_instruction_applied": bool(
                (notebook.custom_instruction or "").strip()
            ),
        }

    def _answer_from_sources(
        self, notebook: Notebook, sources: list[Source], question: str
    ) -> tuple[str, str | None, list[dict], list[str]]:
        """Score every sentence of the selected sources and quote the best."""
        question_words = _meaningful_words(question)
        scored: list[tuple[int, int, int, str, Source]] = []
        for source in sources:
            for index, sentence in enumerate(split_sentences(source.content_text)):
                score = _score_sentence(question_words, sentence)
                if score:
                    scored.append((score, source.id, index, sentence, source))
        combined = "\n\n".join(s.content_text for s in sources)
        suggested = _suggested_questions(combined)
        if not scored:
            return NOT_IN_SOURCES, "not_in_sources", [], suggested

        framing, limit = _framing_and_limit(notebook.custom_instruction)
        scored.sort(key=lambda item: (-item[0], item[1], item[2]))
        chosen: list[dict] = []
        seen_sources: set[int] = set()
        for score, _source_id, index, sentence, source in scored:
            if len(chosen) >= limit:
                break
            # One sentence per source first, so citations stay diverse.
            if source.id in seen_sources and len(chosen) + 1 < limit:
                continue
            if not _sentence_in_source(sentence, source.content_text):
                continue  # never return an unverified citation
            seen_sources.add(source.id)
            chosen.append(
                {
                    "index": len(chosen) + 1,
                    "source_id": source.id,
                    "source_title": source.title,
                    "quote": sentence,
                    "sentence_index": index,
                }
            )
        # If diversity left gaps, fill with the next best verified sentences.
        if len(chosen) < limit:
            for score, _source_id, index, sentence, source in scored:
                if len(chosen) >= limit:
                    break
                if any(c["quote"] == sentence for c in chosen):
                    continue
                if not _sentence_in_source(sentence, source.content_text):
                    continue
                chosen.append(
                    {
                        "index": len(chosen) + 1,
                        "source_id": source.id,
                        "source_title": source.title,
                        "quote": sentence,
                        "sentence_index": index,
                    }
                )
        if not chosen:
            return NOT_IN_SOURCES, "not_in_sources", [], suggested

        lines = [framing]
        for citation in chosen:
            lines.append(
                f"[{citation['index']}] {citation['quote']} "
                f"(منبع: {citation['source_title']})"
            )
        return "\n".join(lines), None, chosen, suggested

    def history(self, notebook_id: int) -> list[ChatMessage]:
        self._notebook(notebook_id)
        return (
            self.db.query(ChatMessage)
            .filter(ChatMessage.notebook_id == notebook_id)
            .order_by(ChatMessage.id.asc())
            .all()
        )

    def clear_history(self, notebook_id: int) -> int:
        self._notebook(notebook_id)
        deleted = (
            self.db.query(ChatMessage)
            .filter(ChatMessage.notebook_id == notebook_id)
            .delete(synchronize_session=False)
        )
        self.db.commit()
        return deleted

    def save_answer_as_note(self, notebook_id: int, message_id: int) -> Note:
        """Save an assistant answer as a note (conversion to a source is phase 4)."""
        self._notebook(notebook_id)
        message = self.db.get(ChatMessage, message_id)
        if message is None or message.notebook_id != notebook_id:
            raise ChatMessageNotFoundError(message_id)
        if message.role != "assistant":
            raise ValueError("only an assistant answer can be saved as a note")
        question = (
            self.db.query(ChatMessage)
            .filter(
                ChatMessage.notebook_id == notebook_id,
                ChatMessage.role == "user",
                ChatMessage.id < message_id,
            )
            .order_by(ChatMessage.id.desc())
            .first()
        )
        title = "پاسخ چت"
        if question is not None:
            title = f"پاسخ چت: {question.content[:60]}"
        content = message.content
        if message.citations:
            lines = ["", "", "استنادها:"]
            for index, citation in enumerate(message.citations, start=1):
                lines.append(f"[{index}] {citation.get('quote', '')}")
            content = content + "\n".join(lines)
        note = Note(
            notebook_id=notebook_id,
            title=title[:200],
            content=content,
            created_from="chat",
        )
        self.db.add(note)
        self.db.commit()
        self.db.refresh(note)
        return note

    def set_custom_instruction(
        self, notebook_id: int, custom_instruction: str | None
    ) -> Notebook:
        """Store the notebook's custom instruction (None clears it)."""
        notebook = self._notebook(notebook_id)
        cleaned = None
        if custom_instruction is not None:
            cleaned = clean_text(custom_instruction, max_length=MAX_INSTRUCTION_LENGTH)
            cleaned = cleaned or None
        notebook.custom_instruction = cleaned
        self.db.commit()
        self.db.refresh(notebook)
        return notebook
