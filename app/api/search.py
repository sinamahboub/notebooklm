"""Global search API (phase 7).

``GET /api/search?q=…`` searches notebooks (title/description),
sources (title and extracted text) and notes (title and content) in
one call. An empty query is a 422; each group is capped at 20 hits.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.search import SearchResultsOut
from app.services.search_service import SearchService

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=SearchResultsOut)
def search(
    q: str = Query(min_length=1, max_length=200),
    db: Session = Depends(get_db),
):
    q = q.strip()
    if not q:
        raise HTTPException(status_code=422, detail="عبارت جستجو خالی است")
    return SearchService(db).search(q)
