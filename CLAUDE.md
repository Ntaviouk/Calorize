# CLAUDE.md

Guidance for AI coding agents working in this repository. Read this first, then `docs/ARCHITECTURE.md`.

## Project

Calorize is a calorie tracker for Ukraine (UI in Ukrainian and English) with an AI assistant, Antonia, that runs on each
user's own Claude or Gemini API key.

- **Backend:** FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL, in `backend/`.
- **Frontend:** React 19 + TypeScript + Vite + Tailwind v4 PWA, in `frontend/`.
- **Production:** one Docker image (FastAPI serves the built SPA) behind Caddy on an Azure VM. See `docs/DEPLOYMENT.md`.

## Sources of truth

- `docs/ARCHITECTURE.md` is the API contract, data model, calculation rules and export format. **When you change an
  endpoint, a response shape, a model or a formula, update this file in the same commit.**
- All plan math (BMR, TDEE, kcal target, macros, BMI, body fat, MET) lives in `backend/app/services/calc.py`. The frontend
  never re-implements it; it reads `GET /api/plan`. The only exception is the live MET preview on the workout form.
- The export file `calorize-data.json` must keep exactly the top-level keys listed in ARCHITECTURE.md. Its shape mirrors
  a third-party app's export, so don't rename keys.
- The design reference is the owner's Figma screenshots in `design/screens/`. The folder is git-ignored because it
  contains personal data. Never commit it.

## Commands

Backend (from `backend/`):

```bash
.venv/Scripts/python.exe -m pytest -q                 # all tests; needs TEST_DATABASE_URL
.venv/Scripts/python.exe -m pytest -q --cov=app       # with coverage (CI floor 95%)
.venv/Scripts/python.exe -m alembic upgrade head      # apply migrations
.venv/Scripts/python.exe -m alembic revision --autogenerate -m "short message"
.venv/Scripts/python.exe -m alembic check             # must print "No new upgrade operations detected"
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

Frontend (from `frontend/`):

```bash
npm run dev       # http://localhost:5173, proxies /api to :8000 (override with VITE_API_TARGET)
npm run lint      # oxlint, must exit 0
npm run build     # tsc -b + vite build, must have zero TypeScript errors
```

E2E (from the repo root, needs `TEST_DATABASE_URL`; `e2e/run.sh` on Linux and in CI):

```powershell
./e2e/run.ps1 -SkipBuild        # Robot Framework suite, results in e2e/results/ (git-ignored)
```

## Rules and gotchas

### Database and migrations
- PostgreSQL only. Every schema change needs an Alembic migration, and `alembic check` must be clean afterwards.
- Tests use `TEST_DATABASE_URL` and empty every user-owned table before each test (the seeded catalog is kept). **Never point tests at `DATABASE_URL`**
  (conftest refuses if the two are equal) and never run destructive SQL against the app database.
- Upserts use `sqlalchemy.dialects.postgresql.insert(...).on_conflict_do_update`. Timestamps are `timestamptz`, and
  `app.models.utcnow()` returns aware datetimes.

### Dates and time zones
- "Today" is always the **user's local day** (`core.user_today(user)`, default `Europe/Kyiv`), never the server clock.
- In tests, compute today with `datetime.now(ZoneInfo("Europe/Kyiv")).date()`, never `date.today()`. CI runs in UTC, so
  `date.today()` made tests fail between 00:00 and 02:00 Kyiv time.

### AI (Antonia)
- Claude uses the official `anthropic` SDK and Gemini uses the official `google-genai` SDK. Never call either with raw
  HTTP. Before changing Claude code, load the `claude-api` skill and follow its patterns (model IDs, tool use, refusal
  handling). For Gemini, check signatures in the installed package source instead of guessing them.
- **Keep a reference to `genai.Client` for the whole request.** A temporary `make_client(key).models.list()` is
  garbage-collected mid-request and fails with "client has been closed".
- Users pick the provider and model themselves; there is no default model. `ai_error: …` is the error-detail prefix
  the frontend understands, together with `no_api_key` and `no_model`.
- Tools are defined once in `app/ai/tools.py` (`TOOL_DEFS`) and converted per provider. Every tool execution must add
  an `Action` (shown as a card in the chat) and a `changed` tag (the frontend uses it to refetch).
- Stored chat history keeps provider-native content blocks **unchanged** and replays them; don't strip or edit them.
- The app's own API keys are never in the repo: user keys are Fernet-encrypted in the database.

### Frontend
- Every UI string goes into **both** `src/i18n/uk.ts` and `src/i18n/en.ts`. A missing key renders as a raw key such as
  `onb.keyLabel` on screen.
- Follow the design tokens in ARCHITECTURE.md (dark green palette, brass highlights, Cormorant Garamond display type). Never
  hard-code colours in components: use the CSS variables / Tailwind token classes from `src/index.css`. Text inputs show focus on their rounded container (`field-focus`
  classes in `index.css`), not with a rectangular outline.
- iOS PWA: keep `apple-mobile-web-app-status-bar-style=black-translucent` and the `safe-area-inset-*` paddings.

### Tests
- Backend: new behaviour needs pytest tests (use `tests/factories.py` and `tests/fakes.py`). CI runs `--cov-fail-under=95`
  (currently 99%) and `alembic check`. Never use the network in tests: Open Food Facts is blocked by an autouse fixture.
- E2E lives in `e2e/` (Robot Framework + Browser Library, mobile Chromium). **Every Robot test name must contain the word
  "should"**; `e2e/scripts/check_test_names.py` enforces it locally and in CI.
- Select elements in Robot tests with `data-testid` (add one to the component when it is missing; it must not change the
  visuals). Keep page-object keywords in `e2e/resources/*.resource` and the scenarios in `e2e/tests/*.robot`.
- The AI is never real in E2E: the fake server in `e2e/mock_ai/server.py` is reached through `ANTHROPIC_BASE_URL` and
  `GOOGLE_GEMINI_BASE_URL`, so no production code has test hooks. Extend its keyword scenarios instead.
- E2E runs against `TEST_DATABASE_URL` only, each test creates its own user and deletes it (`DELETE /api/me`). Reports go to
  `e2e/results/` (`log.html`, `report.html`, screenshots), uploaded by CI as the `e2e-results` artifact.

### Secrets and the repo
- A secret scanner watches this public repo. **No key-shaped strings anywhere**, including tests and fixtures: no
  `sk-ant-…` or `AIza…`. Use neutral placeholders like `fake-placeholder-key`.
- Never commit `.env`, `backend/data/`, `design/`, `*.pem` or anything with personal data. Never print the contents of
  `.env` files.

### Production
- The app must run with **exactly one uvicorn worker**, because APScheduler sends water reminders in-process.
- Deploys are manual: GitHub **Actions → Deploy → Run workflow**, and the owner approves the `production` environment.
  Don't trigger deploys or touch the production server unless the owner asks.
- Rollback restores the previous image but not the database schema, so keep migrations additive where possible.

## Git

- Commit messages are short, imperative and in English (for example "Add barcode lookup fallbacks").
- **Do not add `Co-Authored-By` trailers or any mention of Claude/AI in commits, PRs or code comments.** Commits are
  authored by the repo owner.
- Stage only the files you changed (`git add <paths>`), never `git add -A`.
- Repo docs (README, docs/, CLAUDE.md) are written in English.

## Local Windows environment (owner's machine)

- The shell is PowerShell 5.1. Git and Node aren't on PATH in a fresh shell, so prefix commands with
  `$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User");`
  Git Bash works too.
- The `psycopg-binary` DLL is blocked by Windows Application Control, so psycopg runs in pure-Python mode. That requires
  `LIBPQ_DIR` (PostgreSQL `bin` folder) in `backend/.env`.
- The local venv uses Python 3.15; CI and Docker use Python 3.13. Keep dependency pins installable on both.
- PowerShell adds a BOM when piping text to `ssh`. Copy scripts to the server with `scp` and run them there instead.
