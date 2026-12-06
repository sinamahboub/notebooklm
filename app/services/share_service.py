"""Share service — record and remove sharing roles (phase 7).

One row per (notebook, role): setting the same role twice returns the
existing row instead of duplicating it. Removing a share only removes
the recorded role; it never touches the notebook or its content.
"""

from sqlalchemy.orm import Session

from app.models import Notebook, Share
from app.services.notebook_service import NotebookNotFoundError

SHARE_ROLES = ("viewer", "editor")


class ShareNotFoundError(LookupError):
    def __init__(self, share_id: int):
        super().__init__(f"Share {share_id} not found")
        self.share_id = share_id


class ShareService:
    def __init__(self, db: Session):
        self.db = db

    def _get_notebook(self, notebook_id: int) -> Notebook:
        notebook = self.db.get(Notebook, notebook_id)
        if notebook is None:
            raise NotebookNotFoundError(notebook_id)
        return notebook

    def list_shares(self, notebook_id: int) -> list[Share]:
        self._get_notebook(notebook_id)
        return (
            self.db.query(Share)
            .filter(Share.notebook_id == notebook_id)
            .order_by(Share.role.asc(), Share.id.asc())
            .all()
        )

    def set_share(self, notebook_id: int, role: str) -> Share:
        """Record ``role`` for the notebook (idempotent per role)."""
        self._get_notebook(notebook_id)
        existing = (
            self.db.query(Share)
            .filter(Share.notebook_id == notebook_id, Share.role == role)
            .first()
        )
        if existing is not None:
            return existing
        share = Share(notebook_id=notebook_id, role=role)
        self.db.add(share)
        self.db.commit()
        self.db.refresh(share)
        return share

    def remove_share(self, notebook_id: int, share_id: int) -> None:
        self._get_notebook(notebook_id)
        share = (
            self.db.query(Share)
            .filter(Share.id == share_id, Share.notebook_id == notebook_id)
            .first()
        )
        if share is None:
            raise ShareNotFoundError(share_id)
        self.db.delete(share)
        self.db.commit()
