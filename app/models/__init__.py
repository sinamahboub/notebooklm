"""SQLAlchemy models for NotebookLM (phase 1: all five tables).

Notebook is the aggregate root; Source, Note, ChatMessage and Share all
belong to one notebook and are deleted with it (``ondelete="CASCADE"``
plus the ``delete-orphan`` cascade on the relationships).
"""

from app.models.base import Base
from app.models.chat_message import ChatMessage
from app.models.note import Note
from app.models.notebook import Notebook
from app.models.share import Share
from app.models.source import Source
from app.models.studio_output import StudioOutput

__all__ = ["Base", "Notebook", "Source", "Note", "ChatMessage", "Share", "StudioOutput"]
