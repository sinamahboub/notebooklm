"""Pydantic schemas for chat (phase 3)."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.security import (
    MAX_INSTRUCTION_LENGTH,
    clean_text,
    normalize_persian_text,
)
from app.services.chat_service import MAX_QUESTION_LENGTH


class ChatAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)

    @field_validator("question")
    @classmethod
    def _clean_question(cls, value: str) -> str:
        value = clean_text(value, max_length=MAX_QUESTION_LENGTH)
        if not value:
            raise ValueError("question must not be empty")
        return value


class ChatCitationOut(BaseModel):
    index: int
    source_id: int
    source_title: str
    quote: str
    sentence_index: int


class ChatAnswerOut(BaseModel):
    answer: str
    found: bool
    reason: str | None = None
    citations: list[ChatCitationOut] = []
    suggested_questions: list[str] = []
    message_id: int
    custom_instruction_applied: bool = False


class StoredCitationOut(BaseModel):
    source_id: int
    quote: str
    source_title: str | None = None


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    citations: list[StoredCitationOut] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class CustomInstructionRequest(BaseModel):
    custom_instruction: str | None = Field(
        default=None, max_length=MAX_INSTRUCTION_LENGTH
    )

    @field_validator("custom_instruction")
    @classmethod
    def _clean_instruction(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = normalize_persian_text(value)
        return value or None


class CustomInstructionOut(BaseModel):
    notebook_id: int
    custom_instruction: str | None


class NoteOut(BaseModel):
    id: int
    notebook_id: int
    title: str | None
    content: str
    created_from: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
