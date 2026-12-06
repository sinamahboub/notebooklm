"""Notebook service — business logic for notebooks (phase 1).

The API layer only validates input and maps errors to HTTP; everything
about notebooks lives here, against a plain SQLAlchemy session, so the
same logic is reusable from tests, scripts and later routers.
"""

from sqlalchemy.orm import Session

from app.models import Notebook
from app.schemas.notebook import NotebookCreate, NotebookUpdate


class NotebookNotFoundError(LookupError):
    def __init__(self, notebook_id: int):
        super().__init__(f"Notebook {notebook_id} not found")
        self.notebook_id = notebook_id


class NotebookService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: NotebookCreate) -> Notebook:
        notebook = Notebook(
            title=data.title,
            description=data.description,
            color=data.color,
            pinned=data.pinned,
            custom_instruction=data.custom_instruction,
        )
        self.db.add(notebook)
        self.db.commit()
        self.db.refresh(notebook)
        return notebook

    def list(self) -> list[Notebook]:
        return (
            self.db.query(Notebook)
            .order_by(Notebook.pinned.desc(), Notebook.updated_at.desc(), Notebook.id.desc())
            .all()
        )

    def get(self, notebook_id: int) -> Notebook:
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)
        return notebook

    def update(self, notebook_id: int, data: NotebookUpdate) -> Notebook:
        notebook = self.get(notebook_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(notebook, field, value)
        self.db.commit()
        self.db.refresh(notebook)
        return notebook

    def delete(self, notebook_id: int) -> None:
        notebook = self.get(notebook_id)
        self.db.delete(notebook)
        self.db.commit()
