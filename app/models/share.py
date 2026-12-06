"""Share — the recorded sharing role for a notebook.

This is a local single-user app, so sharing is a recorded role
(``viewer`` / ``editor``) plus a full-Markdown export of the notebook
(phase 7) — not real multi-user access.
"""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Share(Base, TimestampMixin):
    __tablename__ = "shares"

    id: Mapped[int] = mapped_column(primary_key=True)
    notebook_id: Mapped[int] = mapped_column(
        ForeignKey("notebooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), default="viewer", nullable=False)

    notebook: Mapped["Notebook"] = relationship(back_populates="shares")
