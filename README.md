# NotebookLM

A local research notebook: ask questions and get answers **only from the
sources you provide**, with word-for-word citations to the exact source
sentence. Built with Python, FastAPI and SQLAlchemy, running fully offline
on your own machine with a local Ollama model.

> Phase 1 built the foundation: project scaffold, database models,
> the AI provider abstraction, the notebooks API and a Persian RTL home
> page. Phase 2 adds notebooks CRUD (copy, search, sort, summary),
> file/text sources and the rule-based source guide. Phase 3 adds chat
> with word-for-word citations, history, save-as-note and notebook
> personalisation. Studio outputs land in phases 5–6, sharing in phase 7.
> Phase 8 closes the project with end-to-end QA on real data and
> this final README.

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

## Configuration

All settings come from the environment (`.env`, see `.env.example`):

- `DATABASE_URL` — SQLite path (default `sqlite:///./data/notebooklm.db`).
- `OLLAMA_BASE_URL` / `OLLAMA_MODEL` / `OLLAMA_TIMEOUT_SECONDS` — local Ollama.
- `YOUTUBE_PROXY` — optional proxy for YouTube sources, e.g.
  `socks5://127.0.0.1:10808`. YouTube is filtered in Iran, so without a
  proxy the YouTube source fails with a network error; `HTTPS_PROXY` /
  `HTTP_PROXY` are used as a fallback when `YOUTUBE_PROXY` is not set.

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

## Phase 3 — chat with citations + personalisation

- **Chat** (`POST /api/notebooks/{id}/chat`): answers only from the
  notebook's selected sources. Sentences are scored against the
  question by meaningful-word overlap and quoted word-for-word; every
  citation is verified by a text match against its own source before it
  is returned, so a citation can never point at the wrong sentence.
  The 0.5B model is deliberately not used to produce citations.
- **Honest refusals:** an empty notebook, no selected sources, or a
  question the sources do not answer all get a short Persian reply
  ("not in the sources") instead of an invented answer — and the
  refusal is stored in the chat history like any other turn.
- **Follow-ups, copy, save-as-note:** each answer carries suggested
  questions drawn from the sources' keywords; the UI can copy the
  answer or save it as a note (`created_from="chat"`; turning a note
  into a source needs a notes API first and lands in a later phase).
- **History** (`GET`/`DELETE .../chat`): every turn is stored per
  notebook and can be cleared. **Personalisation**
  (`GET`/`PUT .../chat/customization`): a custom instruction changes
  the chat tone — a short instruction caps the citations, a detailed
  one allows more, a "simple language" one rewords the framing line.
- **UI:** the notebook detail view gains a chat panel with clickable
  citations (clicking one scrolls to and highlights its source),
  suggested-question chips, history, and the custom-instruction form.
  All server data is inserted with `textContent` only.

## Phase 4 — web/YouTube/image/audio sources + discovery

- **Web** (`POST .../sources/web`): fetches a public page and stores its
  title + visible text. SSRF-guarded: only http/https, no userinfo, and
  the resolved host must be globally routable — localhost and private
  networks are rejected, including on redirect hops. Bodies are capped
  at 5 MB and only `text/html` is accepted; parsing is standard-library
  only.
- **YouTube** (`POST .../sources/youtube`): stores the title, description
  and subtitles (Persian first, then English) via `yt-dlp
  --dump-single-json` — the video file itself is never downloaded. When
  no subtitle track exists, the description is the source text and the
  text says so. `yt-dlp` is resolved next to the running Python
  interpreter first (it lives in the project venv, not on system PATH),
  and an optional proxy (`YOUTUBE_PROXY`, else `HTTPS_PROXY` /
  `HTTP_PROXY`) is passed to both `yt-dlp` and the subtitle download —
  YouTube is unreachable from Iran without one.
- **Photo notes** (`POST .../sources/image`): PNG/JPEG/WebP, OCR with the
  local Tesseract binary (`fas+eng`, installed by Sina, v5.5.0). A missing
  binary or an image with no readable text is a clear Persian error, so
  an empty source is never stored.
- **Audio** (`POST .../sources/audio`): MP3/WAV/M4A/OGG/FLAC with a
  hand-written transcript — there is no automatic transcription (the 0.5B
  local model and 3.2 GB of RAM rule it out), exactly like the Space
  version. The transcript is the source text.
- **Discovery** (`POST .../sources/discover`): rule-based fast/deep web
  search through Bing's public HTML results page, no API key (DuckDuckGo's
  HTML endpoint answers Python HTTP clients with a 202 challenge page on
  this network, while Bing answers 200). Fast runs one query; deep runs a
  follow-up query built from the first results' frequent words and merges
  the two. Discovery only returns candidates — adding one stores it
  through the web path, so every stored source is a real fetched page.
- **UI:** the notebook detail view gains forms for web, YouTube, photo
  and audio sources plus a discovery box (fast/deep) whose results each
  carry an "add as source" button. Web and YouTube sources are readable
  by the source guide and by chat, like every other source.

## Phase 5 — Studio basics (nine outputs)

- **Outputs** (`POST /api/notebooks/{id}/studio`, `kind` + optional
  `custom_instruction`): summary, study guide, flashcards, quiz,
  audio review, mind map, timeline, FAQ and briefing doc — all
  generated only from the notebook's selected sources. Generation is
  extractive and rule-based (top sentences by keyword overlap, verified
  word-for-word against their source), so no content is invented and
  the pipeline works with Ollama down. A custom instruction is stored
  on the output and applied as a focus (its words boost matching
  sentences; "خلاصه/مختصر" asks for fewer items, "مفصل/کامل" for more).
- **Honest refusals:** an empty notebook, no selected sources, or too
  little text for the kind all return a short Persian 422 instead of
  a made-up output. The timeline finds years in the sources; when no
  date exists it lists the key events in source order and says so.
- **Feedback** (`POST .../studio/{id}/feedback`): thumbs up/down per
  output, stored on the row. **Flashcards** (`POST
  .../studio/{id}/flashcards/{index}`): known/not-yet per card with a
  progress bar, stored in the output JSON. **Quiz** (`POST
  .../studio/{id}/quiz/attempt`): four options per question, one
  correct answer from the sources; each attempt returns the score and
  the best score is kept only when beaten.
- **Audio review:** a two-speaker dialogue script (سارا and آرش) built
  from the sources' key sentences; the UI plays it with the browser's
  SpeechSynthesis (two voices when available). No audio file is ever
  created — a real TTS voice is out of scope for the local setup.
- **UI:** the notebook detail view gains a Studio section with a kind
  picker, a custom-instruction box, and per-kind rendering (flashcard
  flip + «بلدم / هنوز نه» + progress bar, quiz options + score +
  best score, audio play/stop, expandable mind map, timeline, FAQ
  accordion, briefing doc). All server data is inserted with
  `textContent` only.

## Phase 6 — Studio advanced (five outputs)

- **Outputs** (same `POST /api/notebooks/{id}/studio`, same
  `custom_instruction` and feedback): data table, slide deck, report,
  infographic and video review — all generated only from the
  notebook's selected sources, extractive and rule-based like phase 5,
  so no content is invented and the pipeline works with Ollama down.
  No new database migration and no new dependency: the five kinds
  extend the same `StudioOutput` model and the same API.
- **Data table:** one row per key topic (topic, verbatim sentence,
  source title), plus the same table as CSV and Markdown text for
  copying. **Slide deck:** one slide per source heading (or key
  topic when the sources have no headings), each with up to three
  verbatim bullets and a speaker note. **Report:** research style by
  default, blog-article style when the instruction says "وبلاگ" or
  "مقاله" — introduction, sections from the source headings, a
  conclusion and the list of source titles. **Infographic:** stats
  counted from the selected sources (sources, sentences, words, years
  mentioned) plus one key sentence per topic; the note says plainly
  that every number was counted, none invented.
- **Video review:** slides + narration text only. No real video is
  rendered and no video file is created — by Sina's decision, recorded
  in the output itself (`video_rendered: false`) and in its note. The
  UI plays the narration with the browser's SpeechSynthesis, like the
  audio review. The open decision "real video render" is recorded in
  the phase report and proposal, not built.
- **UI:** the Studio kind picker gains the five kinds; per-kind
  rendering (table + CSV/Markdown details, slide viewer with
  previous/next + speaker notes, report sections, infographic stat
  tiles, video-review slides + narration + play/stop). All server
  data is inserted with `textContent` only.

## Phase 7 — sharing, search, full Markdown export

- **Sharing:** a share is only a recorded role — `viewer` or `editor`
  — for one notebook (`GET/POST /api/notebooks/{id}/shares`,
  `DELETE /api/notebooks/{id}/shares/{share_id}`; setting the same
  role twice returns the same row). There is no real multi-user access
  in this local app. The role is enforced: a request acting with the
  viewer role (`X-Share-Role: viewer` header) gets 403 on every write
  endpoint — notebook edits, sources, chat, Studio, shares, notes —
  while reads and the Markdown export still work. The UI has a
  sharing section per notebook and a "view as viewer" toggle that
  hides the edit controls and sends the header, so viewer mode is
  enforced on both sides. No new migration: the `shares` table already
  exists since phase 1.
- **Global search:** `GET /api/search?q=…` searches notebooks
  (title/description), sources (title and extracted text) and notes
  (title and content) in one call, with a short snippet per hit; the
  term is escaped before `LIKE` so `%` and `_` match literally. The
  home page has a global-search section on top of the existing
  notebook search and sort.
- **Markdown export:** `GET /api/notebooks/{id}/export.md` downloads
  the whole notebook as one Markdown file — full source texts, notes,
  chat history and every Studio output (as fenced JSON, so nothing is
  lost). The UI has a "دانلود Markdown" button in the notebook
  actions.
- **Copy source:** `POST /api/notebooks/{id}/sources/{source_id}/copy`
  with `{"target_notebook_id": …}` copies a source into another
  notebook; an uploaded file is copied to a new random name, so
  deleting the copy never removes the original's file. The UI offers
  it per source ("کپی به دفترچه دیگر").
- **Notes:** `GET /api/notebooks/{id}/notes` lists the notes (saved
  from chat answers in phase 3); `POST
  /api/notebooks/{id}/notes/{note_id}/to-source` turns a note into a
  citable text source and removes the note itself. The UI lists notes
  under the chat history with a "تبدیل به منبع" button per note.

## Phase 8 — end-to-end QA + final README

- **Tests:** 185 pytest tests, all passing (178 from phases 0–7 plus 7
  new phase-8 tests for the YouTube fixes). Tests run against a
  temporary SQLite database only — never against the real
  `data/notebooklm.db` and never against a live Ollama model.
- **Proved with real data:** OCR was run on a real page of a Persian
  lecture notebook (300 dpi render): 730 Persian characters read
  correctly by the real extractor. A real YouTube video was added as a
  source end-to-end and its real subtitles were fetched (4,443
  characters). The fixes this proved necessary: yt-dlp is resolved
  next to the interpreter (it is only installed in the venv, not on
  system PATH), an optional `YOUTUBE_PROXY` is supported, and
  `httpx[socks]` is a dependency so SOCKS proxies work.
- **End-to-end scenarios:** 43 checks against a live server with real
  data — notebook CRUD/copy/search/sort/summary, all six source kinds
  (text, PDF, image OCR, YouTube, web, audio + manual transcript),
  source guide, global search, chat with verified citations from the
  real 0.5B Ollama model, save-as-note + note-to-source, all 14 Studio
  outputs, viewer-role enforcement (403 on write), Markdown export —
  all passing.
- **Security review:** no `eval`/`exec`/`pickle`/`shell=True`; the two
  `subprocess.run` calls use fixed argument lists. SSRF guard on web
  sources (public IPs only, no userinfo, 5 MB cap). Uploads capped at
  20 MB with an extension whitelist, magic-byte checks and random
  stored names. No secrets in code or logs; `.env` is never committed.
- **Honest limits:** the 0.5B model gives short, structured answers
  and citations are matched by rule, never trusted to the model.
  Audio/video reviews are slides + narration only — no real audio or
  video file is ever rendered. There is no automatic audio
  transcription. YouTube sources need a proxy where YouTube is
  filtered. OCR misreads some Persian digits in some fonts.
- **No public push:** the repository stays local; pushing to GitHub
  needs a separate decision from Sina.

## Layout

```
app/
  main.py            # FastAPI entrypoint, /health, home page
  core/              # config (.env), database, security helpers
  models/           # Notebook, Source, Note, ChatMessage, Share, StudioOutput
  schemas/           # Pydantic request/response models
  api/               # notebooks + sources + chat + studio + shares/search/notes routers
  services/          # notebook, source, source-guide, studio, chat, search, export, share, note services (business logic)
  providers/         # ai_provider.py (abstract) + ollama_provider.py
  extractors/        # text extractors: pdf, docx, pptx, xlsx, epub, csv, text
  templates/ static/ # Persian RTL UI (Jinja2 + plain JS)
alembic/             # migrations (0001 creates five tables, 0002 adds studio_outputs)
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
- Phase 3 — chat with word-for-word citations + notebook personalisation ✅
- Phase 4 — web/YouTube/image/audio sources + web discovery ✅
- Phase 5 — Studio basics (summary, study guide, flashcards, quiz, audio review, mind map, timeline, FAQ, briefing doc) ✅
- Phase 6 — Studio advanced (data table, slide deck, video review as slides + narration only, report, infographic) ✅
- Phase 7 — sharing, search, full Markdown export ✅
- Phase 8 — end-to-end QA + final README ✅
