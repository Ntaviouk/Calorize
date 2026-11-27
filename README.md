# Calorize

[![CI](https://github.com/Ntaviouk/Calorize/actions/workflows/ci.yml/badge.svg)](https://github.com/Ntaviouk/Calorize/actions/workflows/ci.yml)

A calorie tracker for Ukraine with an AI assistant, **Mira** (powered by Claude or Gemini, using your own API key). Available in Ukrainian and English.

- Food logging: catalog search, barcode scanning (Open Food Facts, Ukrainian products), custom products, meal photos
- Mira: tell her what you ate and she adds food, water, weight and workouts to your diary
- Water tracking with reminders (web push), workouts (MET-based), weight and body measurements, statistics
- Export and import of all your data as `calorize-data.json`

Architecture and API: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## Running locally

Prerequisite: PostgreSQL 14+ (the only supported database). Create a role and databases once:

```sql
CREATE ROLE calorize LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE calorize OWNER calorize;
CREATE DATABASE calorize_test OWNER calorize;  -- used by the test suite, wiped on every run
```

```bash
# backend
cd backend
python -m venv .venv && .venv/Scripts/activate   # Windows; on Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # set DATABASE_URL (and TEST_DATABASE_URL for tests)
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# frontend (in another terminal)
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Tests: `cd backend && python -m pytest -q` (needs `TEST_DATABASE_URL` pointing at a separate database).

## Deployment

Production runs on a single VM with Docker Compose and Caddy (automatic HTTPS). CI runs on every push; the Deploy workflow builds the image and releases it over SSH on demand. Step-by-step guide (Azure for Students, GitHub setup, backups): [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
