<div align="center">

<img src="frontend/public/favicon.svg" alt="Calorize logo" width="96" height="96" />

# Calorize

**A calorie and nutrition tracker for Ukraine, with an AI assistant that logs your meals for you.**

Tell Antonia (Antonia AI) what you ate, snap a photo of your plate or scan a barcode, and Calorize fills in your diary.

[![CI](https://github.com/Ntaviouk/Calorize/actions/workflows/ci.yml/badge.svg)](https://github.com/Ntaviouk/Calorize/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-19-4169E1?logo=postgresql&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-installable-5A0FC8?logo=pwa&logoColor=white)

**[Open Calorize → calorize.ntaviouk.xyz](https://calorize.ntaviouk.xyz)**

Ukrainian 🇺🇦 · English 🇬🇧

</div>

---

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Testing](#testing)
- [Project structure](#project-structure)
- [CI/CD and deployment](#cicd-and-deployment)
- [Your data](#your-data)
- [Documentation](#documentation)
- [Author](#author)

## Features

### Antonia, the AI assistant
- **Log food in plain language.** Write "two eggs and a toast for breakfast" and Antonia finds the products in the catalog, works out the portions and adds them to the right meal.
- **Photo recognition.** Send a picture of a dish and Antonia estimates what is on the plate and how much, and tells you that the portion is an estimate.
- **Photo with a comment.** A photo is attached to the message box first, so you can add details ("ate a third", "fried in oil") before sending.
- **Full-screen chat.** Expand the chat from the bottom sheet or the message box to read and write on the full screen.
- **More than food.** Antonia also logs water, weight, workouts and body measurements, and answers questions about your own numbers ("why did my weight go up this week?").
- **Bring your own key.** Each user connects their own **Anthropic Claude** or **Google Gemini** key and picks the model. Gemini has a free tier. Keys are stored encrypted and never shown in full again.
- **Realistic nutrition values.** When a product is missing from the catalog, Antonia creates it with per-100 g (per-100 ml for drinks) values, sanity-checks the portion total, and states the assumption when an ingredient is ambiguous (for example syrup with or without sugar).
- **Stays on topic.** Antonia only does Calorize things and politely declines everything else. It does not give medical diagnoses.

### Tracking
- **Food diary.** Breakfast, lunch, dinner and snacks, with calories, protein, fat, carbs, fiber, sugar, sodium and saturated fat for every entry.
- **Barcode scanner.** Uses the phone camera and looks products up in a local catalog of common Ukrainian foods and then in [Open Food Facts](https://world.openfoodfacts.org) (filtered to Ukraine). If both come up empty (or Open Food Facts has no nutrition data), the AI searches the web for the barcode using your own key (Claude web search or Gemini Google Search grounding) and flags the result as an estimate. Otherwise you can photograph the nutrition label and the AI reads it.
- **Water.** One-tap portions, a daily goal and **push reminders** throughout the day (Web Push, also on iPhone home-screen apps).
- **Workouts.** 16 activity types with calorie burn from MET values (`MET × kg × 3.5 / 200 × minutes`), or manual entry.
- **Weight and body measurements.** Weight history, 10 body measurements, and body-fat estimate (US Navy method).
- **Statistics.** 7/30/90-day charts for calories against the goal, macros, weight and water.
- **GLP-1 / peptide log.** A simple dose diary.

### Personal plan
- Daily calorie target from **Mifflin–St Jeor BMR × activity level**, adjusted for your goal: lose, maintain, gain weight or gain muscle.
- Three paces (calm, confident, fast) with expected kg per month and an estimated goal date.
- Macro targets per kg of body weight, BMI, BMR and TDEE explained in plain words.
- You can override the calorie target by hand and reset it to the calculated value at any time.

### App
- **Installable PWA.** Add it to the home screen on iPhone or Android and it runs full screen like a native app.
- **Ukrainian and English** interface. Dark green "old money" theme by default (ivory text, brass accents, Cormorant Garamond display type and Manrope body text, a wheat-sprig logo), plus a light "cream paper" theme.
- **Native-feeling overlays.** Bottom sheets close with a swipe down, the browser, iOS and Android Back gestures close the topmost sheet or dialog instead of leaving the page, and background scrolling is locked while one is open.
- **Sign in** with email and password or with Google.
- **Export and import** of all your data as `calorize-data.json`.

## How it works

```mermaid
flowchart LR
    U["📱 Browser / PWA<br/>React + TypeScript"] -->|"HTTPS · /api"| C["Caddy<br/>auto TLS"]
    C --> A["FastAPI app<br/>+ APScheduler"]
    A --> DB[("PostgreSQL")]
    A -->|"user's own key"| AI["Claude API<br/>or Gemini API"]
    A -->|"barcode lookup"| OFF["Open Food Facts"]
    A -->|"water reminders"| WP["Web Push<br/>(VAPID)"]
    WP -.-> U
```

- **One service.** FastAPI serves both the REST API under `/api` and the built React app, so production is a single container behind a reverse proxy.
- **Antonia** runs a tool-use loop on the server. The model can call 14 tools (search products, create a product, add, edit or delete diary entries, log water, weight, workouts and measurements, read stats and the plan, remember facts about you). Each tool call becomes a confirmation card in the chat ("Dinner +1 · Show in diary").
- **Calculations** live in one place, `backend/app/services/calc.py`. The frontend never recomputes the plan.
- **"Today"** always means the user's local day in their time zone (Europe/Kyiv by default), not the server's.

The full API contract, data model and calculation rules are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, React Router, i18next, Recharts, ZXing (barcodes), vite-plugin-pwa |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, APScheduler |
| Database | PostgreSQL (the only supported database), psycopg 3 |
| AI | Anthropic Python SDK (Claude), Google Gen AI SDK (Gemini) |
| Auth | Argon2 password hashing, Google Identity Services, JWT in an httpOnly cookie (30 days) |
| Notifications | Web Push with VAPID (pywebpush) |
| Infrastructure | Docker, Docker Compose, Caddy, GitHub Actions, GitHub Container Registry |

## Getting started

### Prerequisites

- Python 3.13 (CI and Docker use 3.13)
- Node.js LTS
- PostgreSQL 14+

### 1. Create the databases

```sql
CREATE ROLE calorize LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE calorize OWNER calorize;
CREATE DATABASE calorize_test OWNER calorize;  -- used only by the test suite, wiped on every run
```

### 2. Run the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then set DATABASE_URL, TEST_DATABASE_URL and SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

The product catalog is seeded automatically on first start.

### 3. Run the frontend

```bash
cd frontend
npm install
npm run dev                      # http://localhost:5173, /api is proxied to port 8000
```

Open http://localhost:5173, create an account, then add a Claude or Gemini API key when the app asks for it:
- **Claude:** [console.anthropic.com](https://console.anthropic.com) → API Keys (prepaid, from $5)
- **Gemini:** [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (free tier, rate-limited). The model list is fetched live and shows generation 3 and newer only, because Google answers 404 "no longer available to new users" for the 2.x models although it still lists them. The recommended model is the newest stable **flash-lite**: on the free tier it was 5-10x faster (a few seconds per request instead of tens) and was not overloaded or out of daily quota, with the same accuracy on tool use. Falls back to the newest stable flash when there is no flash-lite.

> **Windows note:** if the `psycopg-binary` wheel is blocked on your machine, set `LIBPQ_DIR` in `backend/.env` to your PostgreSQL `bin` folder so psycopg can use the system `libpq.dll`.

### Run everything with Docker instead

```bash
cp .env.example .env             # fill in the placeholders
docker compose up -d --build     # app on http://127.0.0.1:8000
```

## Configuration

The backend reads its settings from `backend/.env` locally, or from `.env` next to the compose file in Docker. The main variables:

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | yes | `postgresql+psycopg://user:password@host:5432/calorize` |
| `SECRET_KEY` | yes | Long random string. Signs sessions and encrypts users' AI keys, so changing it logs everyone out and invalidates stored keys |
| `TEST_DATABASE_URL` | for tests | A separate database. Tests refuse to run if it equals `DATABASE_URL` |
| `COOKIE_SECURE` | prod | `true` behind HTTPS, `false` for plain-HTTP local development |
| `CORS_ORIGINS` | no | Comma-separated origins, only needed if the frontend is served from another origin |
| `GOOGLE_CLIENT_ID` | no | Enables "Continue with Google". The button is hidden when empty |
| `VAPID_SUBJECT` | no | Contact for Web Push (`mailto:` or `https:`). VAPID keys are generated automatically |
| `FORWARDED_ALLOW_IPS` | prod | Proxies whose `X-Forwarded-*` headers are trusted |
| `LIBPQ_DIR` | Windows only | Folder with `libpq.dll`, see the note above |

The complete list with comments is in [`backend/.env.example`](backend/.env.example) and [`.env.example`](.env.example).

## Testing

### Backend (pytest)

```bash
cd backend
pytest -q                                              # needs TEST_DATABASE_URL
pytest -q --cov=app --cov-report=term-missing          # with coverage (CI fails below 95%)
pytest -q -m "not slow"                                # skip the migration tests
```

The backend suite has **935 tests at 99% coverage of `app/`** (CI fails below 95%). It covers:

- **Authorization:** every protected endpoint answers 401 without a session, and user B gets 404 on user A's ids and never sees A's data in lists, search, export or chat images.
- **Auth:** cookie attributes (httpOnly, SameSite=Lax, 30 days, Secure when configured), expired, forged and unsigned JWTs, password hashing and key encryption.
- **Validation:** boundary tables for every payload (422 for bad values, 200 at the exact limits).
- **Calculations:** BMR, TDEE, kcal per goal and pace, macros, BMI, body fat, MET and the plan with missing profile fields.
- **Export and import:** a full round trip into a fresh account must match, and the top-level keys are checked against `docs/ARCHITECTURE.md`.
- **AI:** the system prompt rules, the Gemini model catalog (2.x hidden, flash-lite recommended), the real Anthropic SDK talks to a scripted fake HTTP transport (error mapping for 401, 429, 5xx and timeouts, history replay unchanged), Gemini uses a fake client, and every tool is checked for its action card and `changed` tag.
- **Water reminders:** time windows, time zones, DST, intervals, goals and dead subscriptions with frozen time.
- **Migrations:** upgrade from an empty database, downgrade, `alembic check`.

Tests run against the real PostgreSQL database in `TEST_DATABASE_URL`, never `DATABASE_URL`. Nothing touches the network, and the AI is always faked.

### End to end (Robot Framework + Browser Library)

```powershell
./e2e/run.ps1                      # Windows: build the frontend, start everything, run robot
./e2e/run.ps1 -SkipBuild -Headed   # reuse frontend/dist and watch the browser
./e2e/run.ps1 -RobotArgs "--include","smoke"
```

```bash
e2e/run.sh                         # Linux, macOS, Git Bash and CI
SKIP_BUILD=1 e2e/run.sh --include smoke
```

The suite has **59 tests** in `e2e/tests/` (auth, onboarding, diary, Antonia, scanner, products, profile). Every test name contains "should" (checked by `e2e/scripts/check_test_names.py`), and the app exposes `data-testid` hooks for the selectors. They run on an iPhone-like Chromium context (390x844, touch, uk-UA, Europe/Kyiv). The runner applies the migrations to `TEST_DATABASE_URL`, starts the backend with one uvicorn worker serving the built frontend, and starts a fake AI server (`e2e/mock_ai`). Each test creates its own user over the API and deletes it afterwards. Results (`log.html`, `report.html`, `output.xml`, screenshots) go to `e2e/results/`, which is git-ignored. On Windows the first run creates `e2e/.venv` (Python 3.13, because some Windows policies block the gRPC binaries of newer Pythons) and downloads Chromium.

The Anthropic and Gemini SDKs honour `ANTHROPIC_BASE_URL` and `GOOGLE_GEMINI_BASE_URL`, so the mock needs no production code. Open Food Facts is made unreachable with a dead `HTTPS_PROXY`, and the scanner is driven with barcode PNGs picked from the gallery.

### Frontend

```bash
cd frontend
npm run lint                     # oxlint, must exit 0
npm run build                    # type-checks with tsc, then builds
```

The frontend has no unit tests: the Robot Framework suite drives the real UI.

## Project structure

```text
.
├── backend/
│   ├── app/
│   │   ├── ai/            # Antonia: tool-use loop, tools, prompts, Claude and Gemini providers
│   │   ├── routers/       # FastAPI routes: auth, profile, diary, products, tracking, chat, data, ...
│   │   ├── services/      # calc (BMR/TDEE/macros), catalog, Open Food Facts, export/import, push
│   │   ├── seed/          # built-in catalog of common Ukrainian foods
│   │   ├── models.py      # SQLAlchemy models
│   │   └── main.py        # app factory, SPA serving, scheduler
│   ├── alembic/           # database migrations
│   └── tests/             # pytest suite (PostgreSQL)
├── e2e/
│   ├── tests/             # Robot Framework suites (*.robot)
│   ├── resources/         # shared keywords
│   ├── mock_ai/           # fake Anthropic and Gemini API server
│   ├── libraries/         # Python test data helpers
│   ├── scripts/           # check_test_names.py (the "should" rule)
│   └── run.ps1, run.sh    # local and CI runners
├── frontend/
│   └── src/
│       ├── api/           # typed API client and React Query hooks
│       ├── pages/         # Diary, Goals, Stats, Products, Profile, Onboarding, Auth, ...
│       ├── components/    # shell, logo, shared UI (Sheet, Modal, inputs)
│       ├── features/      # Antonia chat, scanner, diary cards, goals, AI setup, composer
│       ├── lib/           # overlay.ts (scroll lock, Back button), dragToClose.ts, theme, dates
│       ├── i18n/          # uk.ts and en.ts dictionaries
│       └── sw.ts          # service worker (push notifications, offline cache)
├── deploy/                # production compose, Caddyfile, server bootstrap, release and backup scripts
├── docs/                  # ARCHITECTURE.md, DEPLOYMENT.md
├── .github/workflows/     # ci.yml, deploy.yml
├── Dockerfile             # multi-stage build: frontend, then Python runtime
└── docker-compose.yml     # local or self-hosted stack
```

## CI/CD and deployment

```mermaid
flowchart LR
    P["git push"] --> CI["CI<br/>backend tests · frontend lint and build · E2E · Docker build"]
    D["Run workflow<br/>(manual button)"] --> T["Same CI checks"]
    T --> B["Build image<br/>push to GHCR"]
    B --> R["Approve<br/>(production environment)"]
    R --> S["Release over SSH<br/>docker compose up"]
    S --> H{"/api/health OK?"}
    H -->|yes| OK["✅ Live"]
    H -->|no| RB["↩️ Automatic rollback<br/>to the previous image"]
```

- **CI** runs on every push and pull request as four jobs: `backend` (migrations, `alembic check`, pytest with a 95% coverage floor), `frontend` (lint and type-checked build), `e2e` (the Robot Framework suite; the `e2e-results` artifact holds the log, report and screenshots) and `docker` (image build).
- **Deploy** is manual. In GitHub go to **Actions → Deploy → Run workflow**. It runs all four CI jobs first and builds and ships the image only if every one passes. The owner then approves the `production` environment.
- **Production** is one Linux VM (Azure) running Docker Compose with three containers: the app, PostgreSQL and Caddy with automatic HTTPS. The live instance is at [calorize.ntaviouk.xyz](https://calorize.ntaviouk.xyz); old hostnames can be redirected to it with `REDIRECT_DOMAINS`. Migrations run when the app starts, and the database is backed up daily, keeping the last 14 dumps.

The step-by-step guide (creating the VM, the deploy key, GitHub secrets, backups and restore, costs) is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Your data

- **Export.** Profile → Data → *Download my data* gives you everything as `calorize-data.json`: profile, diary, weight, water, workouts, measurements, custom products and the facts Antonia remembers.
- **Import.** The same file can be imported back, into this or another Calorize instance. Exact duplicates are skipped. The profile section keeps the key `mira_intro_seen_at`: the file format mirrors a third-party app's export, so its keys are never renamed.
- **Delete.** Deleting the account removes all of the user's data.
- **AI keys.** Stored encrypted. Requests to Claude or Gemini are sent with the user's own key, straight from the server.

## Documentation

| Document | What's inside |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Stack, user flow, calculations, data model, export format, full REST API contract, Antonia design |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Production setup on a VM, GitHub Actions configuration, operations, backups |
| [CLAUDE.md](CLAUDE.md) | Conventions and gotchas for AI coding agents working on this repo |

## Author

Dmytro Daniuk · [Telegram @Ntaviouk](https://t.me/Ntaviouk) · [LinkedIn](https://www.linkedin.com/in/dmytrodaniuk/) · [GitHub](https://github.com/Ntaviouk)
