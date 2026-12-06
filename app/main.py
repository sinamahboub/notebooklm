"""FastAPI entrypoint for NotebookLM.

- ``/health`` reports liveness plus which AI provider is active.
- ``/`` serves the Persian RTL home page (notebook list + create form).
- ``/api/notebooks`` is the notebooks API; ``/api/notebooks/{id}/sources``
  is the sources API (text + file upload, guide, management; phase 4
  adds web, YouTube, image OCR, audio + transcript and discovery).
- ``/api/notebooks/{id}/chat`` is the phase-3 chat API (ask with
  verified citations, history, save-as-note, personalisation).
- ``/api/notebooks/{id}/studio`` is the Studio API (phases 5–6: nine
  basic outputs plus five advanced outputs from the selected sources,
  feedback, flashcard progress and quiz attempts).
- ``/api/search`` is the phase-7 global search (notebooks, sources and
  notes by text). ``/api/notebooks/{id}/shares`` records the sharing
  role (viewer/editor); ``/api/notebooks/{id}/notes`` lists notes and
  converts a note into a source; ``/api/notebooks/{id}/export.md``
  downloads the whole notebook as Markdown.

The lifespan hook creates the ``data`` directory and the tables for a
fresh local database; versioned schema changes are owned by Alembic.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api import chat, notebooks, notes, search, shares, sources, studio
from app.core.config import get_settings
from app.core.database import engine
from app.models import Base
from app.providers import get_provider

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="NotebookLM", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")
app.include_router(notebooks.router)
app.include_router(sources.router)
app.include_router(chat.router)
app.include_router(studio.router)
app.include_router(shares.router)
app.include_router(search.router)
app.include_router(notes.router)


@app.get("/health")
def health():
    settings = get_settings()
    provider = get_provider()
    return {
        "status": "ok",
        "app": settings.app_name,
        "provider": provider.name,
        "provider_available": provider.is_available(),
        "model": settings.ollama_model,
    }


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "index.html", {"title": "NotebookLM"})
