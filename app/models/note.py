"""Note — a short written note inside a notebook.

``created_from`` records where the note came from: ``manual`` (typed by
the user), ``chat`` (an answer saved as a note) or ``studio``.
"""

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Note(Base, TimestampMixin):
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    notebook_id: Mapped[int] = mapped_column(
        ForeignKey("notebooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_from: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)

    notebook: Mapped["Notebook"] = relationship(back_populates="notes")
