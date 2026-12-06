# NotebookLM

A local research notebook: ask questions and get answers **only from the
sources you provide**, with word-for-word citations to the exact source
sentence. Built with Python, FastAPI and SQLAlchemy, running fully offline
on your own machine with a local Ollama model.

> Phase 1 covers the foundation only: project scaffold, database models,
> the AI provider abstraction, the notebooks API and a Persian RTL home
> page. Sources, chat, Studio outputs and sharing land in phases 2–8.

## Stack

- Python 3.14, FastAPI + Uvicorn, Jinja2 templates (Persian, RTL)
- SQLAlchemy 2.0 + Alembic, SQLite (local single-user database)
- AI through an abstract `AIProvider`; first implementation is
  `OllamaProvider` (local Ollama). The pipeline also works without Ollama:
  an offline provider answers honestly instead of inventing text.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 — the home page lists notebooks and lets you
create one. API docs are at `/docs`.

## Tests

```bash
pytest -q
```

Tests run against a temporary SQLite database only — never against the
real `data/notebooklm.db` and never against a live Ollama model. The
Ollama provider is tested with a mocked HTTP transport.

## Layout

```
app/
  main.py            # FastAPI entrypoint, /health, home page
  core/              # config (.env), database, security helpers
  models/            # Notebook, Source, Note, ChatMessage, Share
  schemas/           # Pydantic request/response models
  api/               # notebooks router (sources/chat/studio/export follow)
  services/          # notebook service (business logic)
  providers/         # ai_provider.py (abstract) + ollama_provider.py
  extractors/        # text extractors (phases 2 and 4)
  templates/ static/ # Persian RTL UI (Jinja2 + plain JS)
alembic/             # migrations (0001 creates all five tables)
tests/               # pytest suite
data/                # SQLite database + uploads (not in git)
```

## Design notes

- **Small model, honest answers.** The only local model is a 0.5B
  instruct model, so prompts are short and structured, and exact
  citations are matched against the source text by rule — never trusted
  to the model output alone.
- **No secrets in code or logs.** Configuration comes from `.env`;
  `.env` itself is never committed.
- **Local only.** No Docker, no cloud, no public push without a
  separate decision. Git history is local.

## Roadmap

- Phase 2 — notebooks CRUD + file/text sources + source guide
- Phase 3 — chat with word-for-word citations + notebook personalisation
- Phase 4 — web/YouTube/image/audio sources + web discovery
- Phase 5 — Studio basics (summary, study guide, flashcards, quiz, ...)
- Phase 6 — Studio advanced (slides, video/audio overviews, reports)
- Phase 7 — sharing, search, full Markdown export
- Phase 8 — end-to-end QA + final README
