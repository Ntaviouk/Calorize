# Calorize

A calorie tracker for Ukraine with an AI assistant, **Mira** (powered by Claude or Gemini, using your own API key). Available in Ukrainian and English.

- Food logging: catalog search, barcode scanning (Open Food Facts, Ukrainian products), custom products, meal photos
- Mira: tell her what you ate and she adds food, water, weight and workouts to your diary
- Water tracking with reminders (web push), workouts (MET-based), weight and body measurements, statistics
- Export and import of all your data as `calorize-data.json`

Architecture and API: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## Running locally

```bash
# backend
cd backend
python -m venv .venv && .venv/Scripts/activate   # Windows; on Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# frontend (in another terminal)
cd frontend
npm install
npm run dev        # http://localhost:5173
```
