"""Pydantic schemas for Studio outputs (phases 5–6)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.security import MAX_INSTRUCTION_LENGTH, clean_text
from app.models.studio_output import STUDIO_KINDS

StudioKind = Literal[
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
]


class StudioGenerateRequest(BaseModel):
    kind: StudioKind
    custom_instruction: str | None = Field(
        default=None, max_length=MAX_INSTRUCTION_LENGTH
    )

    @field_validator("custom_instruction")
    @classmethod
    def _clean_instruction(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = clean_text(value, max_length=MAX_INSTRUCTION_LENGTH)
        return value or None


class StudioOutputOut(BaseModel):
    id: int
    notebook_id: int
    kind: str
    title: str
    content: dict
    custom_instruction: str | None = None
    feedback: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class FeedbackRequest(BaseModel):
    feedback: Literal["up", "down"]


class FlashcardProgressRequest(BaseModel):
    known: bool


class FlashcardProgressOut(BaseModel):
    card_index: int
    known: bool
    known_count: int
    total: int
    percent: int


class QuizAttemptRequest(BaseModel):
    answers: list[int] = Field(min_length=1, max_length=50)

    @field_validator("answers")
    @classmethod
    def _check_answers(cls, value: list[int]) -> list[int]:
        if any(answer < 0 or answer > 3 for answer in value):
            raise ValueError("each answer must be an option index 0-3")
        return value


class QuizAttemptOut(BaseModel):
    score: int
    total: int
    best_score: int | None = None
    correct_indices: list[int]
    attempts: int
