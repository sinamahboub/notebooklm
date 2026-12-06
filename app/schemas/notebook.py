"""Pydantic schemas for notebooks (request validation + responses)."""

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.security import (
    MAX_DESCRIPTION_LENGTH,
    MAX_INSTRUCTION_LENGTH,
    MAX_TITLE_LENGTH,
    normalize_persian_text,
)

_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class NotebookCreate(BaseModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    color: str = "#10B981"
    pinned: bool = False
    custom_instruction: str | None = Field(default=None, max_length=MAX_INSTRUCTION_LENGTH)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        value = normalize_persian_text(value)
        if not value:
            raise ValueError("title must not be empty")
        return value

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str) -> str:
        if not _COLOR_RE.match(value):
            raise ValueError("color must be a #RRGGBB hex value")
        return value


class NotebookUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE_LENGTH)
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    color: str | None = None
    pinned: bool | None = None
    custom_instruction: str | None = Field(default=None, max_length=MAX_INSTRUCTION_LENGTH)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = normalize_persian_text(value)
        if not value:
            raise ValueError("title must not be empty")
        return value

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _COLOR_RE.match(value):
            raise ValueError("color must be a #RRGGBB hex value")
        return value


class NotebookOut(BaseModel):
    id: int
    title: str
    description: str | None
    color: str
    pinned: bool
    custom_instruction: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class NotebookSummaryOut(BaseModel):
    notebook_id: int
    source_count: int
    selected_source_count: int
    total_words: int
    keywords: list[str]
    summary: str
