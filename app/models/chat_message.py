"""ChatMessage — one turn of a notebook chat.

``citations`` is a JSON list of ``{"source_id": int, "quote": str}`` —
the exact source sentence each claim rests on. Citations are matched
against the source text by rule, never trusted to the model alone.
"""

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class ChatMessage(Base, TimestampMixin):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    notebook_id: Mapped[int] = mapped_column(
        ForeignKey("notebooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list | None] = mapped_column(JSON, nullable=True)

    notebook: Mapped["Notebook"] = relationship(back_populates="chat_messages")
