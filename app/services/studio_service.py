"""Studio service — the nine basic Studio outputs (phase 5).

Every output is generated **extractively and rule-based on purpose**:
the sentences come from the notebook's selected sources
(``content_text``) and are copied word-for-word; nothing is invented.
The 0.5B local model is never used here — the pipeline works the same
with Ollama down, exactly like chat (phase 3) and the source guide
(phase 2).

A per-generation ``custom_instruction`` is stored on the output and
applied as a focus: its meaningful words boost sentences that contain
them, "خلاصه/مختصر" asks for fewer items and "مفصل/کامل" for more.

Content shapes (all JSON, all source-derived):
- summary: ``{"sentences": [...], "source_ids": [...]}``
- study_guide: ``{"outline": [...], "key_points": [...], "questions": [...]}``
- flashcards: ``{"cards": [{"question", "answer", "known": bool}]}``
- quiz: ``{"questions": [{"question", "options": [4], "correct_index": int}],
  "best_score": int | None, "attempts": int}``
- audio_review: ``{"turns": [{"speaker", "text"}], "note": str}`` — a
  two-speaker dialogue script; playback is the browser's SpeechSynthesis,
  no audio file is ever created.
- mind_map: ``{"root": str, "children": [{"label", "notes": [...]}]}``
- timeline: ``{"events": [{"date": str | None, "event": str}],
  "has_dates": bool, "note": str | None}`` — when no year appears in
  the sources, the key events are listed in source order with an
  honest note instead of invented dates.
- faq: ``{"pairs": [{"question", "answer"}]}``
- briefing_doc: ``{"purpose", "key_findings": [...],
  "open_questions": [...], "next_steps": [...]}``

Honesty rules (all Persian):
- notebook with no sources -> ``empty_notebook``
- sources exist but none selected -> ``no_selected_sources``
- too few sentences for the requested kind -> ``too_little_content``
"""

import re

from sqlalchemy.orm import Session

from app.core.security import MAX_INSTRUCTION_LENGTH, clean_text
from app.models import Notebook, Source, StudioOutput
from app.models.studio_output import STUDIO_KIND_LABELS, STUDIO_KINDS
from app.services.chat_service import _meaningful_words
from app.services.notebook_service import NotebookNotFoundError
from app.services.source_guide import (
    build_key_points,
    build_toc,
    extract_keywords,
    split_sentences,
)

MIN_SENTENCES = 3
MIN_QUIZ_SENTENCES = 4
MAX_ITEMS_DEFAULT = 5
MAX_ITEMS_BRIEF = 3
MAX_ITEMS_DETAILED = 8
MAX_SUMMARY_BRIEF = 2
MAX_SUMMARY_DEFAULT = 3
MAX_SUMMARY_DETAILED = 5

EMPTY_NOTEBOOK = (
    "این دفترچه هنوز منبعی ندارد. اول یک منبع اضافه کن تا خروجی استودیو ساخته شود."
)
NO_SELECTED_SOURCES = (
    "هیچ منبعی انتخاب نشده است. از فهرست منابع، دست‌کم یک منبع را انتخاب کن."
)
TOO_LITTLE_CONTENT = (
    "متن منابع انتخاب‌شده برای ساخت این خروجی کم است. "
    "دست‌کم چند جمله کامل به منبع اضافه کن."
)

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
_YEAR_RE = re.compile(r"(1\d{3}|20\d{2}|13\d{2}|14\d{2})")

SPEAKER_A = "سارا"
SPEAKER_B = "آرش"


class StudioGenerationError(ValueError):
    """Generation refused honestly; ``reason`` is one of the codes above."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class StudioOutputNotFoundError(LookupError):
    def __init__(self, output_id: int):
        super().__init__(f"Studio output {output_id} not found")
        self.output_id = output_id


class FlashcardNotFoundError(LookupError):
    def __init__(self, card_index: int):
        super().__init__(f"Flashcard {card_index} not found")
        self.card_index = card_index


def _digits_to_latin(text: str) -> str:
    return text.translate(_DIGIT_MAP)


def _focus_words(custom_instruction: str | None) -> set[str]:
    return _meaningful_words(custom_instruction or "")


def _instruction_size(custom_instruction: str | None) -> str:
    """'brief' | 'detailed' | 'default', from the custom instruction."""
    instruction = custom_instruction or ""
    if "خلاصه" in instruction or "مختصر" in instruction:
        return "brief"
    if "مفصل" in instruction or "کامل" in instruction:
        return "detailed"
    return "default"


def _score_sentence(
    sentence: str, keywords: set[str], focus: set[str]
) -> int:
    """Keyword overlap, with a strong boost for the instruction's focus words."""
    words = {word.lower() for word in re.findall(r"[\u0600-\u06FFA-Za-z0-9]+", sentence)}
    return len(words & keywords) + 3 * len(words & focus)


class StudioService:
    def __init__(self, db: Session):
        self.db = db

    # -- loading ---------------------------------------------------------
    def _notebook(self, notebook_id: int) -> Notebook:
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)
        return notebook

    def _selected_sources(self, notebook_id: int) -> tuple[Notebook, list[Source]]:
        """Notebook + its selected, non-empty sources, or an honest error."""
        notebook = self._notebook(notebook_id)
        sources = (
            self.db.query(Source)
            .filter(Source.notebook_id == notebook_id)
            .order_by(Source.id.asc())
            .all()
        )
        if not sources:
            raise StudioGenerationError("empty_notebook", EMPTY_NOTEBOOK)
        selected = [s for s in sources if s.selected and s.content_text.strip()]
        if not selected:
            raise StudioGenerationError("no_selected_sources", NO_SELECTED_SOURCES)
        return notebook, selected

    def _sentences(self, sources: list[Source]) -> list[tuple[str, Source]]:
        """All sentences of the selected sources, in source order."""
        out: list[tuple[str, Source]] = []
        for source in sources:
            for sentence in split_sentences(source.content_text):
                out.append((sentence, source))
        return out

    def _picked_sentences(
        self,
        sentences: list[tuple[str, Source]],
        combined_text: str,
        custom_instruction: str | None,
        limit: int,
    ) -> list[tuple[str, Source]]:
        """Top sentences by keyword/focus overlap, kept in original order."""
        keywords = set(extract_keywords(combined_text, limit=20))
        focus = _focus_words(custom_instruction)
        scored = [
            (_score_sentence(sentence, keywords, focus), index, sentence, source)
            for index, (sentence, source) in enumerate(sentences)
        ]
        scored.sort(key=lambda item: (-item[0], item[1]))
        chosen = sorted(scored[:limit], key=lambda item: item[1])
        return [(sentence, source) for _, _, sentence, source in chosen]

    def _check_enough(self, sentences: list, minimum: int) -> None:
        if len(sentences) < minimum:
            raise StudioGenerationError("too_little_content", TOO_LITTLE_CONTENT)

    def _store(self, notebook_id: int, kind: str, content: dict,
               custom_instruction: str | None) -> StudioOutput:
        output = StudioOutput(
            notebook_id=notebook_id,
            kind=kind,
            title=STUDIO_KIND_LABELS[kind],
            content=content,
            custom_instruction=custom_instruction,
            feedback=None,
        )
        self.db.add(output)
        self.db.commit()
        self.db.refresh(output)
        return output

    # -- generate --------------------------------------------------------
    def generate(
        self, notebook_id: int, kind: str, custom_instruction: str | None = None
    ) -> StudioOutput:
        """Generate one Studio output from the selected sources only."""
        if kind not in STUDIO_KINDS:
            raise ValueError(f"unknown studio kind: {kind}")
        cleaned_instruction = None
        if custom_instruction is not None:
            cleaned_instruction = clean_text(
                custom_instruction, max_length=MAX_INSTRUCTION_LENGTH
            ) or None
        notebook, sources = self._selected_sources(notebook_id)
        sentences = self._sentences(sources)
        combined = "\n\n".join(s.content_text for s in sources)
        generator = getattr(self, f"_generate_{kind}")
        content = generator(notebook, sources, sentences, combined, cleaned_instruction)
        return self._store(notebook_id, kind, content, cleaned_instruction)

    # -- one generator per kind ------------------------------------------
    def _generate_summary(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_SENTENCES)
        size = _instruction_size(instruction)
        limit = {
            "brief": MAX_SUMMARY_BRIEF,
            "detailed": MAX_SUMMARY_DETAILED,
        }.get(size, MAX_SUMMARY_DEFAULT)
        picked = self._picked_sentences(sentences, combined, instruction, limit)
        return {
            "sentences": [s for s, _ in picked],
            "source_ids": sorted({source.id for _, source in picked}),
        }

    def _generate_study_guide(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_SENTENCES)
        size = _instruction_size(instruction)
        limit = MAX_ITEMS_BRIEF if size == "brief" else MAX_ITEMS_DEFAULT
        if size == "detailed":
            limit = MAX_ITEMS_DETAILED
        outline = build_toc(combined)
        keywords = extract_keywords(combined, limit=limit)
        if not outline:
            outline = [f"بخش «{keyword}»" for keyword in keywords]
        key_points = build_key_points(combined)[:limit]
        if not key_points:
            key_points = [s for s, _ in self._picked_sentences(
                sentences, combined, instruction, limit)]
        questions = [
            f"«{keyword}» در منابع چه گفته شده است؟" for keyword in keywords[:3]
        ]
        return {"outline": outline, "key_points": key_points, "questions": questions}

    def _question_for(self, sentence: str, combined: str) -> str:
        """A question about a sentence, from its most frequent keyword."""
        keywords = extract_keywords(combined, limit=20)
        words = {w.lower() for w in re.findall(r"[\u0600-\u06FFA-Za-z0-9]+", sentence)}
        for keyword in keywords:
            if keyword in words:
                return f"«{keyword}» در منابع چه گفته شده است؟"
        return "این جمله در منابع چه می‌گوید؟"

    def _generate_flashcards(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_QUIZ_SENTENCES)
        size = _instruction_size(instruction)
        limit = MAX_ITEMS_BRIEF if size == "brief" else MAX_ITEMS_DEFAULT
        picked = self._picked_sentences(sentences, combined, instruction, limit)
        cards = [
            {
                "question": self._question_for(sentence, combined),
                "answer": sentence,
                "known": False,
            }
            for sentence, _ in picked
        ]
        return {"cards": cards}

    def _generate_quiz(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_QUIZ_SENTENCES)
        size = _instruction_size(instruction)
        limit = MAX_ITEMS_BRIEF if size == "brief" else MAX_ITEMS_DEFAULT
        picked = self._picked_sentences(sentences, combined, instruction, limit)
        all_sentences = [s for s, _ in sentences]
        questions = []
        for index, (sentence, _source) in enumerate(picked):
            distractors = [s for s in all_sentences if s != sentence][:3]
            if len(distractors) < 3:
                raise StudioGenerationError("too_little_content", TOO_LITTLE_CONTENT)
            correct_index = index % 4
            options = list(distractors)
            options.insert(correct_index, sentence)
            questions.append(
                {
                    "question": self._question_for(sentence, combined),
                    "options": options,
                    "correct_index": correct_index,
                }
            )
        return {"questions": questions, "best_score": None, "attempts": 0}

    def _generate_audio_review(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_SENTENCES)
        size = _instruction_size(instruction)
        limit = MAX_ITEMS_BRIEF if size == "brief" else MAX_ITEMS_DEFAULT
        picked = self._picked_sentences(sentences, combined, instruction, limit)
        turns = [
            {
                "speaker": SPEAKER_A,
                "text": "به مرور صوتی این دفترچه خوش آمدید. امروز مهم‌ترین نکته‌های منابع را با هم مرور می‌کنیم.",
            }
        ]
        for index, (sentence, _source) in enumerate(picked):
            speaker = SPEAKER_B if index % 2 == 0 else SPEAKER_A
            lead = "نکته بعدی این است که" if index else "اولین نکته این است که"
            turns.append({"speaker": speaker, "text": f"{lead} {sentence}"})
        turns.append(
            {
                "speaker": SPEAKER_A,
                "text": "این بود مرور صوتی منابع این دفترچه. برای جزئیات بیشتر، به خود منابع برگرد.",
            }
        )
        return {
            "turns": turns,
            "note": "پخش با صدای مرورگر انجام می‌شود؛ فایل صوتی ساخته نمی‌شود.",
        }

    def _generate_mind_map(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_SENTENCES)
        keywords = extract_keywords(combined, limit=5)
        children = []
        for keyword in keywords:
            notes = [
                sentence
                for sentence, _ in sentences
                if keyword in {w.lower() for w in re.findall(r"[\u0600-\u06FFA-Za-z0-9]+", sentence)}
            ][:2]
            children.append({"label": keyword, "notes": notes})
        if not children:
            children = [
                {"label": "نکته‌های کلیدی", "notes": [s for s, _ in sentences[:3]]}
            ]
        return {"root": notebook.title, "children": children}

    def _generate_timeline(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_SENTENCES)
        dated: list[tuple[int, int, str, str]] = []
        for index, (sentence, _source) in enumerate(sentences):
            match = _YEAR_RE.search(_digits_to_latin(sentence))
            if match:
                dated.append((int(match.group(1)), index, match.group(1), sentence))
        if dated:
            dated.sort(key=lambda item: (item[0], item[1]))
            return {
                "events": [
                    {"date": year, "event": sentence}
                    for _year_int, _index, year, sentence in dated
                ],
                "has_dates": True,
                "note": None,
            }
        picked = self._picked_sentences(sentences, combined, instruction, MAX_ITEMS_DEFAULT)
        return {
            "events": [{"date": None, "event": s} for s, _ in picked],
            "has_dates": False,
            "note": "در منابع تاریخی یافت نشد؛ رویدادها به ترتیب متن آمده‌اند.",
        }

    def _generate_faq(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_SENTENCES)
        size = _instruction_size(instruction)
        limit = MAX_ITEMS_BRIEF if size == "brief" else MAX_ITEMS_DEFAULT
        keywords = extract_keywords(combined, limit=limit)
        pairs = []
        used: set[str] = set()
        for keyword in keywords:
            for sentence, _ in sentences:
                words = {w.lower() for w in re.findall(r"[\u0600-\u06FFA-Za-z0-9]+", sentence)}
                if keyword in words and sentence not in used:
                    pairs.append(
                        {
                            "question": f"«{keyword}» در منابع چه گفته شده است؟",
                            "answer": sentence,
                        }
                    )
                    used.add(sentence)
                    break
        return {"pairs": pairs}

    def _generate_briefing_doc(self, notebook, sources, sentences, combined, instruction):
        self._check_enough(sentences, MIN_SENTENCES)
        size = _instruction_size(instruction)
        limit = MAX_ITEMS_BRIEF if size == "brief" else MAX_ITEMS_DEFAULT
        if size == "detailed":
            limit = MAX_ITEMS_DETAILED
        picked = self._picked_sentences(sentences, combined, instruction, limit)
        keywords = extract_keywords(combined, limit=3)
        open_questions = [
            f"«{keyword}» در منابع چه گفته شده است؟" for keyword in keywords
        ]
        next_steps = [
            f"برای کامل‌تر شدن این سند، منبع بیشتری درباره «{keyword}» اضافه کن."
            for keyword in keywords[:2]
        ]
        next_steps.append("خروجی‌های دیگر استودیو را هم بساز و با این سند مقایسه کن.")
        return {
            "purpose": f"سند توجیهی بر اساس منابع انتخاب‌شده دفترچه «{notebook.title}».",
            "key_findings": [s for s, _ in picked],
            "open_questions": open_questions,
            "next_steps": next_steps,
        }

    # -- read / delete -----------------------------------------------------
    def list_outputs(self, notebook_id: int) -> list[StudioOutput]:
        self._notebook(notebook_id)
        return (
            self.db.query(StudioOutput)
            .filter(StudioOutput.notebook_id == notebook_id)
            .order_by(StudioOutput.id.desc())
            .all()
        )

    def get_output(self, notebook_id: int, output_id: int) -> StudioOutput:
        self._notebook(notebook_id)
        output = self.db.get(StudioOutput, output_id)
        if output is None or output.notebook_id != notebook_id:
            raise StudioOutputNotFoundError(output_id)
        return output

    def delete_output(self, notebook_id: int, output_id: int) -> None:
        output = self.get_output(notebook_id, output_id)
        self.db.delete(output)
        self.db.commit()

    # -- feedback ----------------------------------------------------------
    def set_feedback(
        self, notebook_id: int, output_id: int, feedback: str
    ) -> StudioOutput:
        output = self.get_output(notebook_id, output_id)
        output.feedback = feedback
        self.db.commit()
        self.db.refresh(output)
        return output

    # -- flashcards ----------------------------------------------------------
    def set_flashcard_known(
        self, notebook_id: int, output_id: int, card_index: int, known: bool
    ) -> dict:
        output = self.get_output(notebook_id, output_id)
        if output.kind != "flashcards":
            raise ValueError("only a flashcards output has cards")
        cards = output.content.get("cards", [])
        if card_index < 0 or card_index >= len(cards):
            raise FlashcardNotFoundError(card_index)
        content = dict(output.content)
        new_cards = [dict(card) for card in cards]
        new_cards[card_index]["known"] = bool(known)
        content["cards"] = new_cards
        output.content = content
        self.db.commit()
        known_count = sum(1 for card in new_cards if card.get("known"))
        total = len(new_cards)
        return {
            "card_index": card_index,
            "known": bool(known),
            "known_count": known_count,
            "total": total,
            "percent": round(100 * known_count / total) if total else 0,
        }

    # -- quiz ----------------------------------------------------------------
    def quiz_attempt(
        self, notebook_id: int, output_id: int, answers: list[int]
    ) -> dict:
        output = self.get_output(notebook_id, output_id)
        if output.kind != "quiz":
            raise ValueError("only a quiz output can be attempted")
        questions = output.content.get("questions", [])
        if len(answers) != len(questions):
            raise ValueError("answers must match the number of questions")
        correct_indices = [q["correct_index"] for q in questions]
        score = sum(
            1 for answer, correct in zip(answers, correct_indices) if answer == correct
        )
        content = dict(output.content)
        best = content.get("best_score")
        if best is None or score > best:
            content["best_score"] = score
        content["attempts"] = content.get("attempts", 0) + 1
        output.content = content
        self.db.commit()
        return {
            "score": score,
            "total": len(questions),
            "best_score": content["best_score"],
            "correct_indices": correct_indices,
            "attempts": content["attempts"],
        }
