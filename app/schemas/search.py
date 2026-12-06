"""Pydantic schemas for global search (phase 7).

One query searches notebooks (title/description), sources (title and
extracted text) and notes (title and content); every hit carries a
short snippet so the UI can show why it matched.
"""

from pydantic import BaseModel


class SearchNotebookHit(BaseModel):
    id: int
    title: str
    description: str | None
    matched_in: str  # "title" | "description"


class SearchSourceHit(BaseModel):
    id: int
    notebook_id: int
    notebook_title: str
    title: str
    kind: str
    snippet: str


class SearchNoteHit(BaseModel):
    id: int
    notebook_id: int
    notebook_title: str
    title: str | None
    snippet: str


class SearchResultsOut(BaseModel):
    query: str
    notebooks: list[SearchNotebookHit]
    sources: list[SearchSourceHit]
    notes: list[SearchNoteHit]
