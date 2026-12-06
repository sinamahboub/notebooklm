"""StudioOutput — one generated Studio output for a notebook (phase 5).

``kind`` is one of the fourteen Studio kinds: the nine basic kinds
(summary, study_guide, flashcards, quiz, audio_review, mind_map,
timeline, faq, briefing_doc) plus the five advanced kinds of phase 6
(data_table, slide_deck, report, infographic, video_review).

``content`` is a JSON document whose shape depends on ``kind`` (see
``app.services.studio_service``); every sentence inside it is copied
word-for-word from a selected source, never invented. Flashcard
known/not-yet state lives in ``content["cards"][i]["known"]`` and the
quiz best score in ``content["best_score"]`` — both are updated in
place by the flashcard-progress and quiz-attempt endpoints, so the
stored JSON is always the current state. ``feedback`` is the user's
thumbs up/down on the whole output (``"up"`` / ``"down"`` / None).

The video review (phase 6) is slides + narration text only:
``content["video_rendered"]`` is always False — no real video file is
ever rendered, by Sina's decision.
"""

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

STUDIO_KINDS = (
    "summary",
    "study_guide",
    "flashcards",
    "quiz",
    "audio_review",
    "mind_map",
    "timeline",
    "faq",
    "briefing_doc",
    "data_table",
    "slide_deck",
    "report",
    "infographic",
    "video_review",
)

STUDIO_KIND_LABELS = {
    "summary": "خلاصه",
    "study_guide": "راهنمای مطالعه",
    "flashcards": "فلش‌کارت",
    "quiz": "آزمون چهارگزینه‌ای",
    "audio_review": "مرور صوتی",
    "mind_map": "نقشه ذهنی",
    "timeline": "خط زمانی",
    "faq": "پرسش‌های پرتکرار",
    "briefing_doc": "سند توجیهی",
    "data_table": "جدول داده‌ها",
    "slide_deck": "ارائه اسلایدی",
    "report": "گزارش",
    "infographic": "اینفوگرافیک",
    "video_review": "مرور ویدیویی",
}


class StudioOutput(Base, TimestampMixin):
    __tablename__ = "studio_outputs"

    id: Mapped[int] = mapped_column(primary_key=True)
    notebook_id: Mapped[int] = mapped_column(
        ForeignKey("notebooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[dict] = mapped_column(JSON, nullable=False)
    custom_instruction: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback: Mapped[str | None] = mapped_column(String(10), nullable=True)

    notebook: Mapped["Notebook"] = relationship(back_populates="studio_outputs")
