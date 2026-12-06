"""Source — one input a notebook answers from.

``kind`` is one of: text, file, web, youtube, image, audio.
``content_text`` always holds the extracted plain text that chat and
Studio read; the original file (if any) lives under ``data/uploads`` and
``file_path`` only stores its relative name — never an absolute path.
"""

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

SOURCE_KINDS = ("text", "file", "web", "youtube", "image", "audio")


class Source(Base, TimestampMixin):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    notebook_id: Mapped[int] = mapped_column(
        ForeignKey("notebooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Only selected sources are used for chat answers.
    selected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    starred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    notebook: Mapped["Notebook"] = relationship(back_populates="sources")
