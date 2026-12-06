# NotebookLM

A local research notebook: ask questions and get answers **only from the
sources you provide**, with word-for-word citations to the exact source
sentence. Built with Python, FastAPI and SQLAlchemy, running fully offline
on your own machine with a local Ollama model.

> Phase 1 built the foundation: project scaffold, database models,
> the AI provider abstraction, the notebooks API and a Persian RTL home
> page. Phase 2 adds notebooks CRUD (copy, search, sort, summary),
> file/text sources and the rule-based source guide. Chat, Studio
> outputs and sharing land in phases 3–8.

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
Ollama provider is tested with a mocked HTTP transport. Upload tests
use a temporary uploads directory; sample files for every format are
built inside the tests, so no binary fixtures live in git.

## Phase 2 — notebooks, sources, source guide

- **Notebooks:** create/rename/delete/copy, description, colour, pin,
  search (`?q=`) and sort (`?sort=updated|created|title`), grid/list
  view, and a rule-based notebook summary (`GET /api/notebooks/{id}/summary`).
- **Sources:** pasted text plus file upload for 8 formats — PDF, text,
  Markdown, Word, PowerPoint, Excel, EPUB, CSV — with text extraction
  in `app/extractors/` (EPUB uses the standard library only; the rest
  use pypdf, python-docx, python-pptx and openpyxl). Uploads are capped
  at 20 MB, the extension whitelist is enforced, and PDF/ZIP-based
  files are checked against their magic bytes before any parser runs.
  Uploaded files live under `data/uploads/` with random names; deleting
  a source removes its file, and copying a notebook copies the files.
- **Source guide** (`GET .../sources/{id}/guide`): summary, key points,
  keywords and table of contents — computed from the text by rule, not
  by the 0.5B model, so it works even when Ollama is down. A scanned
  PDF with no text layer stores empty text (OCR lands in phase 4).
- **Source management:** select all/none, star, rename, delete; the
  home page opens a notebook detail view with all of the above.

## Layout

```
app/
  main.py            # FastAPI entrypoint, /health, home page
  core/              # config (.env), database, security helpers
  models/            # Notebook, Source, Note, ChatMessage, Share
  schemas/           # Pydantic request/response models
  api/               # notebooks + sources routers (chat/studio/export follow)
  services/          # notebook, source, source-guide services (business logic)
  providers/         # ai_provider.py (abstract) + ollama_provider.py
  extractors/        # text extractors: pdf, docx, pptx, xlsx, epub, csv, text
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

- Phase 2 — notebooks CRUD + file/text sources + source guide ✅
- Phase 3 — chat with word-for-word citations + notebook personalisation
- Phase 4 — web/YouTube/image/audio sources + web discovery
- Phase 5 — Studio basics (summary, study guide, flashcards, quiz, ...)
- Phase 6 — Studio advanced (slides, video/audio overviews, reports)
- Phase 7 — sharing, search, full Markdown export
- Phase 8 — end-to-end QA + final README
