"""Pydantic schemas for sources (request validation + responses)."""

from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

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


class SourceUrlCreate(BaseModel):
    """A web or YouTube URL to add as a source."""

    url: str = Field(min_length=1, max_length=2000)

    @field_validator("url")
    @classmethod
    def _clean_url(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be empty")
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("must be an http(s) URL with a host")
        return value


class SourceDiscoverRequest(BaseModel):
    """A discovery query: fast (one search) or deep (follow-up search)."""

    query: str = Field(min_length=1, max_length=200)
    depth: Literal["fast", "deep"] = "fast"

    @field_validator("query")
    @classmethod
    def _clean_query(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be empty")
        return value


class DiscoveredSourceOut(BaseModel):
    title: str
    url: str
    snippet: str = ""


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


class SourceCopyRequest(BaseModel):
    """Copy a source into another notebook (phase 7)."""

    target_notebook_id: int = Field(gt=0)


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
