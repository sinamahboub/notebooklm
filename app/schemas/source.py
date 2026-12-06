"""Pydantic schemas for sources (request validation + responses)."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.security import (
    MAX_TEXT_LENGTH,
    MAX_TITLE_LENGTH,
    clean_content_text,
    normalize_persian_text,
)


class SourceTextCreate(BaseModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    text: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        value = normalize_persian_text(value)
        if not value:
            raise ValueError("must not be empty")
        return value

    @field_validator("text")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        # Keep line breaks: Markdown headings feed the guide's TOC.
        value = clean_content_text(value)
        if not value:
            raise ValueError("must not be empty")
        return value


class SourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE_LENGTH)
    selected: bool | None = None
    starred: bool | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = normalize_persian_text(value)
        if not value:
            raise ValueError("title must not be empty")
        return value


class SelectAllRequest(BaseModel):
    selected: bool


class SourceOut(BaseModel):
    id: int
    notebook_id: int
    kind: str
    title: str
    content_text: str
    original_name: str | None
    file_path: str | None
    selected: bool
    starred: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SourceGuideOut(BaseModel):
    summary: str
    key_points: list[str]
    keywords: list[str]
    toc: list[str]
    word_count: int
