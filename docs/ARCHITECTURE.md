# Calorize — architecture & API contract

Calorize is a calorie/nutrition tracker for Ukraine (UI in Ukrainian and English) with an AI
assistant **"Antonia"** powered by the user's own API key for **Anthropic Claude or Google Gemini** (the user picks the provider and the model).

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.13 (CI and Docker; the owner's local venv runs 3.15), FastAPI, SQLAlchemy 2.x (sync, `Mapped[]` style), Alembic, **PostgreSQL** (only supported database; psycopg 3 driver, `DATABASE_URL=postgresql+psycopg://...`; timestamps are `timestamptz` in UTC, JSON columns are `JSONB`) |
| Auth | Email+password (argon2 via `pwdlib`) and Google Sign-In (Google Identity Services ID token verified with `google-auth`). Session = JWT (HS256) in an httpOnly cookie `calorize_session`, SameSite=Lax, 30 days; the `Secure` flag follows `COOKIE_SECURE` (set it to `true` in production behind HTTPS) |
| AI | Two providers, chosen per user: `anthropic` SDK (Messages API, manual tool-use loop) and `google-genai` SDK (Gemini `generate_content`, manual function-calling loop). Per-user keys, one per provider (stored Fernet-encrypted). Tools are defined once and converted per provider |
| Barcodes / catalog | Local `products` table (seeded with common Ukrainian foods) + Open Food Facts (Ukraine) as a remote fallback, results cached locally |
| Push | Web Push (VAPID, `pywebpush`) + APScheduler job for water reminders |
| Frontend | React 19 + Vite + TypeScript + Tailwind CSS v4, react-router, TanStack Query, i18next (uk/en), lucide-react icons, recharts, `@zxing/browser` for barcode scanning, `vite-plugin-pwa` (service worker for push + installable PWA) |
| Deploy | One service: FastAPI serves the built frontend (`frontend/dist`) with SPA fallback; `Dockerfile` at repo root (multi-stage: node build → python runtime). PostgreSQL runs as a separate service; `docker-compose.yml` at the root wires `db` + `app` (see [DEPLOYMENT.md](DEPLOYMENT.md)). `/api/health` checks the DB (503 when down) |
| Security headers | Set in one place, `deploy/Caddyfile` (they apply to every response, including the SPA HTML): `Strict-Transport-Security: max-age=31536000` (no preload/includeSubDomains: other subdomains may exist), `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(self), microphone=(self)`, `X-Frame-Options: DENY`, `Reporting-Endpoints: csp="/api/csp-report"` and `Content-Security-Policy-Report-Only` (switch to enforcing as described in DEPLOYMENT.md): `default-src 'self'; script-src 'self' https://accounts.google.com/gsi/client; style-src 'self' https://accounts.google.com/gsi/style; style-src-elem 'self' https://accounts.google.com/gsi/style 'sha256-88QphsXJQwxKP9xXR175ZSMzpaq6Swzj9u3QQ+G2Wig='; style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self' https://accounts.google.com/gsi/; frame-src https://accounts.google.com/gsi/; worker-src 'self'; manifest-src 'self'; media-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; report-uri /api/csp-report; report-to csp`. The app has no inline scripts (the theme bootstrap is `public/theme-init.js`); only Google Identity Services injects inline styles, hence the `style-src-attr` and the hash on its `<style>` element. Keep the policy in step with what the app loads |
| Search and caching | Only `/login`, `/register` and `/privacy` are indexable. `frontend/public/robots.txt` and `sitemap.xml` list exactly those; every other SPA route is served with `X-Robots-Tag: noindex`, and `useRouteSeo` (`src/lib/seo.ts`, strings in `seo.*` i18n keys) sets title, description, canonical and robots per route at runtime. `index.html` carries Open Graph/Twitter tags (`og-image.png`, 1200x630, generated from `frontend/scripts/og-image.html` by `node scripts/og-image.mjs`, see the header of that script) and `WebApplication` JSON-LD. There is no hreflang: both languages share one URL. No analytics or trackers (see the privacy policy). `/assets/*` (content-hashed) is `immutable` for a year, other static files cache for a day, `index.html`/`sw.js`/manifest are `no-cache`. Pages and static files answer both GET and HEAD with identical headers. The main fonts are preloaded by a Vite plugin in `vite.config.ts` |

Dev: backend `uvicorn app.main:app --reload --port 8000` (from `backend/`), frontend `npm run dev`
(port 5173) with Vite proxy `/api` → `http://localhost:8000`.

### Config (env, `backend/.env`, see `backend/.env.example`)
`SECRET_KEY` (JWT + Fernet key derivation), `DATABASE_URL` (**required**, PostgreSQL only; the app refuses to start otherwise), `LIBPQ_DIR` (Windows dev only: folder with `libpq.dll`, put on PATH before psycopg loads),
`GOOGLE_CLIENT_ID` (optional; Google button hidden if empty), `VAPID_PRIVATE_KEY`/`VAPID_PUBLIC_KEY`
(auto-generated into `data/vapid.json` if absent), `VAPID_SUBJECT` (default `mailto:admin@localhost`),
`COOKIE_SECURE` (false in dev), `FRONTEND_DIST` (default `../frontend/dist`). There is no default AI model: the user chooses one. Also: `DATA_DIR` (default `data`; vapid.json + chat images), `CORS_ORIGINS`
(default `http://localhost:5173,http://127.0.0.1:5173`), `DISABLE_SCHEDULER` (tests).

## User flow

1. **Auth** — `/login` / `/register` (email+password) or "Continue with Google".
2. **AI assistant** — `/onboarding/key`, three sub-steps: (1) choose the provider — **Claude (Anthropic)** or
   **Gemini (Google, has a free tier)**; (2) provider-specific instructions + key input (Anthropic: console.anthropic.com
   → API Keys, `sk-ant-…`; Gemini: aistudio.google.com/apikey, `AIza…`), the backend validates the key with a cheap
   models-list call and stores it encrypted; (3) choose the model from `GET /api/ai/models` — cards with description,
   price hint and a "Recommended" badge, **nothing is preselected**; Continue stays disabled until a model is chosen.
   Required to finish onboarding; changeable later in Profile → AI assistant (`/profile/api-key`: keys for both
   providers, switch the active provider, change the model).
3. **Profile** — sex, birthday, height, current weight, activity level.
4. **Goal** — lose / maintain / gain weight / gain muscle, target weight, pace (calm / confident / fast).
5. **Plan** — shows kcal/day + macros + ETA ("Твій план"), button → Diary.

Every onboarding step shows a small "Sign in with another account" link (`onb-logout`) under the main button; it logs out and goes to `/login`.
6. **Diary** (home) — log food (search, barcode, create product, or chat with Antonia), water, measurements,
   workouts. `profile.onboarded_at` is set at the end of step 5; until then the app redirects to the
   first unfinished step.

## Calculations (backend `app/services/calc.py`, single source of truth)

- Age from `birthday_date` (user timezone "today").
- **BMR** (Mifflin–St Jeor): male `10w + 6.25h − 5a + 5`, female `… − 161`. Rounded int.
- **TDEE** = BMR × `activity_coefficient` (1.2 sedentary, 1.375 light, 1.55 moderate, 1.725 active, 1.9 athlete).
- **kcal_per_day** = TDEE − adjustment (lose), TDEE (maintain), TDEE + adjustment (gain), TDEE + 250 (muscle / recomposition).
  Pace → `kcal_adjustment`: calm 300, confident 400, fast 550. Stored as a positive number (as in the export).
  Recomputed on every profile/weight change, using the latest weight log.
  If `custom_kcal_per_day` is set (user override, 800–10000; `null` resets to automatic), it is used as the effective
  `kcal_per_day` (stored and returned) instead; bmr/tdee/bmi are still computed and macros derive from the effective kcal.
- **Macros** (unless `custom_*_g` set): protein 2.0 g/kg (1.6 for maintain), fat 0.75 g/kg (rounded),
  carbs = (kcal − 4P − 9F)/4, min 0.
- **kg/month** for a pace = adjustment × 30 / 7700, 1 decimal. **weeks_to_goal** = ceil(|current − target| × 7700 / (adjustment × 7)); goal date = today + weeks.
- **BMI** = kg / m², 1 decimal. `bmi_category` values are the keys `under|normal|over|obese` (UI localizes). Categories: <18.5 under, <25 normal, <30 over ("трохи вище норми"), ≥30 obese.
- **Body fat %** (US Navy) needs waist (`waist_navel`) + neck (+ hips for female) from the newest body measurement row that has all of those fields (fields are never mixed across dates; a newer partial row does not hide an older complete one); otherwise `null` + list of missing fields.
- **Workout kcal** = MET × kg × 3.5 / 200 × minutes (rounded). MET table: walking 3.5, running 9.8, gym 5.0,
  hiit 8.0, basketball 6.5, cycling 7.5, stationary_bike 6.8, yoga 2.5, skiing 7.0, swimming 7.0,
  stretching 2.3, jump_rope 11.0, dancing 5.0, tennis 7.3, football 7.0, health_workout 5.0.
- **Water goal** default = 30 ml × kg rounded to 50, unless `water_goal_ml` set. Drinks logged as food with
  `is_drink=true` count toward `drinks_ml` (by grams ≈ ml).
- Diary "remaining" = kcal_per_day − eaten (workouts are shown separately, not added).
- `profile_completeness_pct`: share of {sex, growth_cm, birthday, weight, target, activity, any measurement, water goal} filled.

## Data model (PostgreSQL) — mirrors `calorize-data.json`

`users`(id, name, email unique, password_hash null, google_sub unique null, locale 'uk'|'en', timezone default 'Europe/Kyiv',
anthropic_key_enc null, anthropic_key_hint null, gemini_key_enc null, gemini_key_hint null,
ai_provider null 'anthropic'|'gemini' (active provider), ai_model null (chosen by the user; must belong to ai_provider), registered_at)

`profiles`(user_id PK/FK, sex, growth_cm, birthday_date, activity_coefficient, goal 'lose'|'maintain'|'gain'|'muscle',
pace 'calm'|'confident'|'fast', kcal_adjustment, kcal_per_day, custom_kcal_per_day (nullable override), target_kg, is_maintaining, is_recomposing,
custom_protein_g, custom_fat_g, custom_carb_g, water_goal_ml, water_portions JSON (default [250,500,1000]),
unit_weight, unit_portion, unit_length, unit_volume, unit_energy, units_confirmed_at, food_noise_index,
food_noise_tested_at, onboarded_at, onboarding_step, theme 'dark'|'light', created_at, updated_at)

`products`(id, owner_user_id null = global, title, title_en null, brand null, barcode null indexed, category,
is_drink, per-100 g: calories, proteins, fats, carbohydrates, fiber, sugar, added_sugar, sodium (mg), saturated_fat,
default_portion_g null, source 'seed'|'off'|'user'|'ai', estimated bool (true = found by AI web search, unverified), source_url null, created_at)

`food_intake`(id, user_id, date, meal 1=breakfast 2=lunch 3=dinner 4=snack, product_id null, product (title snapshot),
category, approximate bool, is_drink, grams, calories, proteins, fats, carbohydrates, fiber, sugar, added_sugar,
sodium, saturated_fat — **all nutrient values are for the logged portion**, created_at)

`weight_logs`(id, user_id, date unique per user, kg, source 'manual'|'ai'|'import')
`water_logs`(id, user_id, date, logged_at, ml)
`body_measurements`(id, user_id, date, chest, waist_narrowest, waist_navel, belly_widest, hips, right_thigh,
left_thigh, wrist, neck, biceps — cm, nullable)
`activity_logs`(id, user_id, date, logged_at, activity_type, duration_minutes, kcal_burned, source 'calculated'|'manual'|'ai', notes)
`peptide_logs`(id, user_id, logged_at, drug, dose_mg, notes)
`memory_facts`(id, user_id, fact, created_at)  — "Пам'ять Антонії", facts Antonia saved about the user
`chat_messages`(id, user_id, role 'user'|'assistant', provider null (null = legacy anthropic), content JSON (provider-native:
Anthropic content blocks incl. tool_use/tool_result, or a Gemini `Content` dict `{role, parts}` via pydantic `model_dump`; user rows
hold text + image file refs), display_text, actions JSON, created_at)
`push_subscriptions`(id, user_id, endpoint unique, p256dh, auth, created_at)
`notification_preferences`(user_id PK, water_enabled, interval_minutes default 90, start_hour 9, end_hour 21, last_sent_at)

## Export format

`GET /api/export` returns `calorize-data.json` (Content-Disposition attachment) with exactly these top-level keys,
same shapes as the reference export: `exported_at`, `account{id,name,email,locale,timezone,registered_at}`,
`profile{…all profile fields incl. user_id, created_at, updated_at}`, `health_settings` (null),
`subscription` (object with the reference keys; all null/0 — no paid plans in this app),
`notification_preferences` [], `food_intake` [{date, meal, product, category, approximate, is_drink, grams, calories,
proteins, fats, carbohydrates, fiber, sugar, added_sugar, sodium, saturated_fat}], `weight_logs` [{date, kg, source}],
`water_logs` [{logged_at, ml, date}], `daily_water` [{date, water_ml, drinks_ml, total_ml}], `body_measurements` [],
`activity_logs` [{logged_at, activity_type, duration_minutes, kcal_burned, source, notes, date}], `health_daily_metrics` [],
`peptide_logs` [], `memory_facts` [{fact, created_at}], `products_created` [{title, calories, proteins, fats,
carbohydrates, created_at}], `reviews` []. Datetimes ISO 8601 (`…T…+00:00` / `.000000Z` style as in the reference).
`POST /api/import` accepts the same file (multipart field `file`, or a raw JSON body) and merges it (idempotent-ish:
skips exact duplicates; profile fields are only filled when empty) → `{imported: {section: n}, skipped: n}`.
The export `profile` additionally carries `goal`, `pace`, `theme` (after `updated_at`) so a restore keeps the plan.
Rows of `water_logs` and `activity_logs` additionally carry `date` (the local day they were logged for, our own addition to the reference shape) so a backdated log keeps its day after a restore; importing a file without it falls back to the day of `logged_at` in the user's timezone. A restore sets `theme` to `light` only when the target profile still has the default `dark`.
`products.search_text` (normalized lowercase title/title_en/brand) is an internal column for case-insensitive
Cyrillic search (matched with `LIKE`, backed by a `pg_trgm` GIN index created by the initial migration).

## REST API (all JSON under `/api`, cookie auth; errors `{"detail": "..."}`; dates `YYYY-MM-DD` in the user's local day)

### Auth & account
- `POST /api/csp-report` (no auth, no DB; browsers send CSP violation reports here) accepts `application/csp-report` and `application/reports+json`, bodies over 16 KB get 413, unparseable JSON 400, everything else 204. Each report is logged as one WARNING line `csp violation directive=… blocked=… document=…` (page URL without query string); at most 60 lines per minute are logged, the rest are dropped silently
- `GET /api/auth/config` → `{google_client_id: string|null}`
- `POST /api/auth/register` `{name, email, password}` → `Me` (sets cookie)
- `POST /api/auth/login` `{email, password}` → `Me`
- `POST /api/auth/google` `{credential}` (GIS ID token) → `Me` (creates or links by email)
- `POST /api/auth/logout` → 204
- `GET /api/me` → `Me = {id, name, email, locale, timezone, registered_at, has_api_key, api_key_hint, ai_provider, ai_model, providers: {anthropic: {has_key, hint}, gemini: {has_key, hint}}, onboarding: {has_api_key, has_profile, has_goal, onboarded}}`; 401 if not logged in.
  `has_api_key`/`api_key_hint` describe the **active** provider; `onboarding.has_api_key` is true only when the active provider has a key **and** `ai_model` is set.
- `PATCH /api/me` `{name?, email?, locale?, timezone?, ai_provider?, ai_model?}` → `Me`. `ai_provider` needs a stored key for it (402 `no_api_key`); switching resets `ai_model` if it belongs to the other provider. `ai_model` must belong to the active provider (Anthropic: static list; Gemini: in the live list) else 422 `invalid_model`; 422 `provider_required` without a provider.
- `DELETE /api/me` → 204 (deletes everything)
- `PUT /api/me/api-key` `{provider: "anthropic"|"gemini", api_key}` → `Me`. Validates with that provider (Anthropic `models.list`, Gemini models list), stores it encrypted, makes `provider` the active one and sets `ai_model` to null if it belongs to another provider. 400 `invalid_api_key` on failure.
- `DELETE /api/me/api-key?provider=…` → `Me` (provider defaults to the active one; deleting the active provider's key clears `ai_provider` and `ai_model`)
- `GET /api/ai/models?provider=anthropic|gemini` → `[{id, label, description, price_hint, recommended}]` (descriptions/price hints in the user's locale). Anthropic: static list `claude-opus-5-5` (most capable, ~$4/$20 per 1M tokens, ≈$0.03–0.05/message), `claude-sonnet-5-5` ($2/$10, ≈$0.02), `claude-haiku-5-5` ($0.10/$0.50, ≈$0.001, recommended). Gemini: fetched live with the user's Gemini key (cached 1 h per user/key), only `gemini-*` models supporting `generateContent` (embedding/tts/image/live/audio variants excluded), label = display name, generation 3 or newer only (Google answers 404 "no longer available to new users" for 2.x models although `models.list` still returns them), newest first, `recommended` = newest stable (no preview/exp/latest) "flash-lite", falling back to the newest stable "flash" (on the free tier flash-lite was 5-10x faster and was not overloaded or out of daily quota), price hint "Free tier (rate-limited)". 402 `no_api_key` if there is no key for that provider.

### Profile & plan
- `GET /api/profile` → `Profile` (DB fields above + `current_weight_kg`)
- `PUT /api/profile` partial `Profile` + optional `current_weight_kg` (writes today's weight log) → `Profile`
- `POST /api/profile/complete-onboarding` → `Me`
- `GET /api/plan` → `{bmr, tdee, kcal_per_day, kcal_is_custom: bool, protein_g, fat_g, carb_g, bmi, bmi_category, body_fat_pct, body_fat_missing: string[], current_weight_kg, target_kg, goal, pace, weeks_to_goal, goal_date, pace_options: [{key, kcal, kg_per_month}], water_goal_ml, profile_completeness_pct}`

### Diary & food
- `GET /api/diary/{date}` → `{date, goal: {kcal, protein, fat, carb}, totals: Nutrients, meals: {"1": Entry[], "2": [], "3": [], "4": []}, water: {water_ml, drinks_ml, total_ml, goal_ml, portions: number[]}, activities: Activity[], burned_kcal, weight_kg|null}`
- `GET /api/diary/week?date=` → `[{date, calories, has_entries}]` Monday..Sunday of that week
- `Nutrients = {calories, proteins, fats, carbohydrates, fiber, sugar, added_sugar, sodium, saturated_fat}`
- `Entry = {id, date, meal, product_id, product, category, approximate, is_drink, grams, ...Nutrients}`
- `POST /api/food-entries` `{date, meal, grams, product_id}` **or** `{date, meal, grams, product, is_drink?, approximate?, category?, ...Nutrients(per portion)}` → `Entry`
- `PATCH /api/food-entries/{id}` `{grams?, meal?, date?}` (nutrients rescale proportionally) → `Entry`
- `DELETE /api/food-entries/{id}` → 204

### Products / barcode
- `Product = {id, title, title_en, brand, barcode, category, is_drink, default_portion_g, source, estimated, source_url, is_mine, per100: Nutrients}` (`estimated` is true for web-search results; the UI shows a note and links `source_url`)
- `GET /api/products/search?q=&limit=20` → `Product[]` (user's own first, then global; if < 5 local hits, also Open Food Facts Ukraine, cached)
- `GET /api/products/barcode/{code}` → `Product` | 404 `{detail: "not_found", hint: {title, brand, category, is_drink, quantity}|null}`. Lookup chain (`services/barcode_lookup.py`): (1) local DB (own products first, then global; verified before AI estimates); (2) Open Food Facts (`services/off.py`, one request to world.openfoodfacts.org, 6 s, fails soft). Name fallback uk → name → en → ru → generic_name(_uk) → "category + brand". The record counts as complete when it has a real name and energy (kcal/kJ), or belongs to an explicit zero-calorie category (water, plain tea/coffee); complete records are cached as global `source='off'`; incomplete ones are not cached and only feed the hint; (3) AI web lookup (`ai/barcode_web.py`), only when the user has an active provider key + model: Claude uses the `web_search` server tool (`max_uses` 5, `pause_turn` continued; Haiku gets the basic `web_search_20250305`), Gemini uses Google Search grounding; the model returns JSON that is parsed defensively and range-checked (0–900 kcal, macros ≤ ~105 g, low confidence rejected). Success → global product `source='ai'`, `estimated=true`; the whole step is capped at ~40 s. AI errors/timeouts never fail the scan (logged, treated as not found). In-memory negative cache: a "not found" answer blocks another AI lookup of that barcode for 24 h, an error for 10 min (per user). (4) otherwise 404 with the OFF hint.
- `GET /api/products/mine` → `Product[]`; `POST /api/products` `{title, barcode?, brand?, category?, is_drink?, default_portion_g?, per100}` → `Product`; `PATCH`/`DELETE /api/products/{id}` (own only)
- `POST /api/products/from-photo` multipart `image`, optional `barcode`, optional `hint` (name hint for the model) → `Product` (with a `barcode` the product is saved **globally** and replaces a web estimate for that barcode; without one it stays private; manual `POST /api/products` with a barcode is private to the user) (the active provider's vision reads the nutrition label / estimates the dish — Anthropic structured outputs or Gemini `response_mime_type=application/json` + `response_schema`; 402 `no_api_key` without a key, 402 `no_model` without a chosen model)

### Water, weight, measurements, workouts, peptides
- `POST /api/water` `{date, ml}` → `{id, date, logged_at, ml}`; `DELETE /api/water/{id}`; `GET /api/water/{date}` → `{logs, water_ml, drinks_ml, total_ml, goal_ml}`
- `GET /api/weight?days=90` → `[{date, kg, source}]`; `POST /api/weight` `{date, kg}` (upsert) ; `DELETE /api/weight/{date}`
- `GET /api/measurements` → `Measurement[]` (desc); `POST /api/measurements` `{date, ...fields, clear_fields?: string[]}` (upsert per date; null fields are ignored, `clear_fields` explicitly clears selected measurements; a row left with every field empty is deleted (the response then has `id: null` and all fields null); also logs weight if `weight_kg` given); `DELETE /api/measurements/{id}`
- `GET /api/activities/types` → `[{key, met, label_uk, label_en, icon}]` (icon = lucide icon name)
- `GET /api/activities?date=` → `Activity[]`; `POST /api/activities` `{date, activity_type, duration_minutes, kcal_burned?, notes?}` (kcal computed if absent, source 'calculated' else 'manual') → `Activity`; `DELETE /api/activities/{id}`
- `Activity = {id, date, logged_at, activity_type, duration_minutes, kcal_burned, source, notes, met}`
- `GET/POST /api/peptides`, `DELETE /api/peptides/{id}` — `{id, logged_at, drug, dose_mg, notes}`

### Stats
- `GET /api/stats?days=30` → `{days: [{date, calories, proteins, fats, carbohydrates, water_ml, burned_kcal}], weight: [{date, kg}], averages: {calories, proteins, fats, carbohydrates}, goal_kcal}`

### Notifications (water reminders)
- `GET /api/notifications/vapid-public-key` → `{key}`
- `POST /api/notifications/subscribe` `{endpoint, keys: {p256dh, auth}}` → 204; `POST /api/notifications/unsubscribe` `{endpoint}` → 204
- `GET/PUT /api/notifications/preferences` `{water_enabled, interval_minutes, start_hour, end_hour}`
- `POST /api/notifications/test` → sends a test push → `{sent: n}` (400 `no_subscription` if the user has none)
- Scheduler (every 5 min): for users with water reminders on, within [start_hour, end_hour) local time, if `interval_minutes` passed since last reminder and today's water < goal → push `{title: "Calorize", body: "Час випити води 💧 …", url: "/"}` (localized). Dead subscriptions (404/410) are deleted.

### Antonia AI chat
- `GET /api/chat/messages?limit=50` → `ChatMessage[]` where `ChatMessage = {id, role, text, image_url|null, image_urls: string[], actions: Action[], created_at}`
- `POST /api/chat` multipart: `text` (may be empty if image), `images?` (repeatable, up to 5 files, jpeg/png/webp ≤ 8 MB each; all go into the same user message as separate image blocks/parts; 422 `too_many_images`; the legacy single `image?` field still works and counts towards the 5), `date` (client's local date), `meal?` → `{messages: ChatMessage[] /* the stored user msg + final assistant msg */, changed: string[] /* e.g. ["diary","water","weight","activities","products","memory","profile"] */}`
- `DELETE /api/chat/messages` → 204 (clear history)
- `GET /api/chat/images/{name}` → stored image (owner only)
- `Action = {type: "food_added"|"food_updated"|"food_deleted"|"water_added"|"weight_logged"|"activity_added"|"product_created"|"memory_saved"|"profile_updated", label, date?, meal?, count?}` — rendered as green confirmation cards ("Вечеря +1 · Показати в щоденнику").
- 402 `{"detail":"no_api_key"}` if the active provider has no key, 402 `{"detail":"no_model"}` if no model is chosen; 400 `{"detail":"ai_error: …"}` on provider errors (invalid key, rate limit/quota, safety block). For Anthropic the text after `ai_error:` is the API's own error message (not the SDK's `Error code: 503 - {...}` wrapper), capped at 300 characters.

#### Antonia implementation (backend `app/ai/`)
- Provider = `user.ai_provider`, model = `user.ai_model` (both chosen by the user, no default). Same system prompt, tools,
  behaviour, `Action`s and `changed` tags for both providers; at most 8 loop iterations.
- **Anthropic** (`app/ai/client.py`, `loop._turn_anthropic`): manual tool-use loop on the Messages API (no Managed Agents:
  each user brings their own key and the tools touch our DB). Adaptive thinking with `block_binding.prefix_mismatch_behavior = "drop_block"` (beta `thinking-binding-controls-2026-08-01`; a thinking block whose conversation prefix changed is dropped instead of a 400, and `input_transformations` is logged),
  `output_config.effort = "low"`, `max_tokens` 16000, strict tools, `cache_control` on system + tools, refusal
  fallbacks, `stop_reason == "refusal"` handled gracefully.
- **Gemini** (`app/ai/gemini.py`, `loop._turn_gemini`): `google-genai` SDK, `genai.Client(api_key=…)`,
  `models.generate_content(model, contents, config=GenerateContentConfig(system_instruction, tools=[Tool(function_declarations)], automatic_function_calling disabled))`.
  `function_call` parts are executed and answered with `function_response` parts (all results of one model turn in one
  user `Content`). The model''s `Content` objects are stored and replayed **unchanged** (`model_dump(mode="json", exclude_none=True)` /
  `Content.model_validate`) so thought signatures stay valid. Photos are inline-bytes parts. Errors map to `ai_error: …`
  (invalid key, 429 quota/rate limit, safety block -> a polite refusal text).
- Tools are defined once in `app/ai/tools.py` (`TOOL_DEFS`: name, description, JSON schema) and converted per provider:
  strict Anthropic tools, or Gemini `FunctionDeclaration`s (nullable via `nullable: true`, integer enums folded into the description).
- `app/ai/providers.py`: provider registry, per-provider keys, model catalogs (static Anthropic, cached live Gemini list) and validation.- System prompt (static → cacheable): Antonia is Calorize's nutrition assistant; answers in the user's locale
  (Ukrainian by default), short and warm, addresses the user by first name in vocative where natural;
  **only** does in-app things: logging/editing food, water, weight, workouts, measurements, answering questions about
  the user's nutrition data, plan and healthy eating; politely refuses unrelated requests (coding, general chat, etc.);
  never gives medical diagnoses; estimates portions from photos and says so; prefers catalog products
  (search first) and creates a new product when nothing matches (like "Для супу створила нову позицію в каталозі").
  Dynamic context (today's date in the user's timezone, profile summary, today's totals, memory facts) goes in a
  mid-conversation/last user-turn context block, not in the cached system prompt.
- Tools (JSON-schema, `strict: true` except `log_activity` and `log_measurements`, because Anthropic allows at most 16 nullable/union parameters across all strict tools; no `minimum`/`maximum`-style constraints, which strict mode rejects): `search_products(query)`, `create_product(title, per100…, is_drink, category)`,
  `add_food_entries(entries: [{date, meal, product_id?|manual nutrients, grams, approximate}])`,
  `update_food_entry(id, grams?, meal?)`, `delete_food_entry(id)`, `get_diary(date)`, `get_stats(days)`,
  `log_water(date, ml)`, `log_weight(date, kg)`, `log_activity(date, activity_type, duration_minutes, kcal_burned?)`,
  `log_measurements(date, …)`, `get_profile_and_plan()`, `save_memory_fact(fact)`, `delete_memory_fact(id)`.
  Each tool execution appends an `Action` for the UI and a `changed` tag.
- History: last ~20 stored messages are replayed. Rows of the **same provider** are replayed in native form (full content blocks / `Content` objects, unchanged, so thinking blocks and thought signatures stay valid). Claude binds thinking signatures to the exact prefix, so an Anthropic user row stores its text exactly as sent (per-day `<context>` + message) while `display_text` stays the plain message; only the old-row, photo-placeholder and sliding-window edits rely on `drop_block`; rows from the other provider are replayed as plain text turns (role + `display_text`).

## Frontend structure (`frontend/src`)

Routes: `/privacy` (public Privacy Policy, outside the auth guards, reachable logged out or in; linked from login, register and Profile; `privacy-page`), `/login`, `/register`, `/onboarding/key`, `/onboarding/profile`, `/onboarding/goal`, `/onboarding/plan`,
`/` (Diary), `/stats`, `/products`, `/peptides`, `/profile`, `/profile/goals` (Цілі і розрахунки),
`/profile/memory`, `/profile/notifications`, `/profile/api-key` (AI assistant: provider keys + model), `/profile/data` (export/import/delete), `/chat`
(full-screen Antonia on mobile; also available as a bottom sheet from every page).

Shell (from the screenshots): floating top bar with rounded-square glass buttons — back (on sub-pages), brass sprig
logo (→ Diary), gear (→ Profile) on the left, hamburger on the right opening a side drawer (sections ВИГЛЯД: Тема;
ТРЕКІНГ: Щоденник, ШІ аналіз, Статистика; КАТАЛОГ: Продукти, GLP-1/пептиди; plus Профіль, Вийти). Fixed bottom
composer on main pages: camera button (left) → barcode scanner / food photo; pill input with rotating example
prompts ("Додай мій протеїновий …", "проаналізуй мій сьогодні…", "Я тренуюсь достатньо?"); green mic button
(Web Speech API, `uk-UA`/`en-US`). Submitting opens the Antonia bottom sheet ("AN" avatar, "Antonia AI", trash = clear,
expand icon, collapse chevron). A small expand icon at the right end of the input pill (`composer-expand`, hidden on `/chat`)
and the sheet's expand icon (`antonia-expand`) both open the full-screen chat page `/chat`.

Photos for Antonia (the scanner's shutter, or a gallery picture without a barcode) are not sent at once: they are shrunk
(`shrinkImage`) and attached to the composer as a draft (`AppUi` context: `attachment`, `attachImage`, `clearAttachment`),
shown as a 56 px thumbnail with an x (`composer-attachment`, `composer-attachment-remove`). The input is focused with a
hint ("Add details: ate 1/3 of the portion…"); the send button is active with text or a photo, and one `POST /api/chat`
carries both. The draft survives closing the sheet and route changes. The backend accepts one image per message.

Overlays (Antonia sheet, `Sheet`, `Modal`, drawer, scanner, confirm dialog) share `src/lib/overlay.ts`: a ref-counted body
scroll lock, one history entry per open overlay (browser/iOS/Android Back closes the topmost one), Escape closes the
topmost, and `closeOverlaysThen(fn)` must be used to navigate from inside or over an overlay. Bottom sheets use
`src/lib/dragToClose.ts` (drag the handle/header, or pull down the content when it is scrolled to the top).

Design tokens ("old money" dark green; all of them are CSS variables in `frontend/src/index.css`, theme-aware, and mapped to
Tailwind colors in `@theme inline`, so components never hard-code a colour):

| Token | Dark (default) | Light ("cream paper") |
| --- | --- | --- |
| `--bg` / `--card` / `--card2` / `--field` | `#0b1411` / `#111d19` / `#172621` / `#0e1915` | `#f3efe4` / `#fbf9f3` / `#ebe5d6` / `#efeadd` |
| `--line` (hairline) / `--line-strong` | ivory at 8% / 16% | forest at 10% / 20% |
| `--fg` / `--muted` | `#ece6d6` ivory / `#8c978f` | `#14211c` / `#5c655f` |
| `--accent` (text, icons, rings) | `#5c9a7b` sage-emerald | `#1f5c43` |
| `--accent-d` / `--accent-dd` (primary button fill / pressed tone) | `#2f6b52` / `#1d4636` | `#1f5c43` / `#163f30` |
| `--sel` (focus, selected, highlights) | `#c9a96b` brass | `#85682e` |
| `--protein` / `--fat` / `--carb` | `#8fb3d1` / `#d1b06e` / `#c99079` | `#3f6f96` / `#8a6a22` / `#a35a43` |
| `--workout` / `--ok` | `#b5545c` oxblood / `#6fae8a` | `#9b3640` / `#2f7a55` |
| `--water` / `--plum` | `#7fa9c4` / `#9a86b4` | `#3e7396` / `#6f5a92` |

Light-theme values are darkened where the dark palette would fall below 4.5:1 for text (muted, brass, macro colours).
Primary buttons (`.btn-primary`, `.btn-fab`) are a solid `--accent-d` fill with ivory text, a 1 px inset top highlight and a
hairline brass border. Brass (`--sel`) is the one signature accent ("the line that matters"): selected day underline, active
navigation marker, chart goal line, primary-button hairline and focus rings; selectable option cards use `.choice`.
Page backgrounds are flat `--bg` (no gradients or washes). Colour for macros lives only on progress bars. Radii: cards 16 px
(`rounded-card`), inputs and buttons 12 px (`rounded-input`), small chips and tabs 10 px (`rounded-chip`), sheets 20 px; pills
(`rounded-full`) only for the FAB, avatar, toggles, progress tracks and round icon buttons. Hairline `--line` borders instead
of shadows. Motion: one easing `--ease-out` (`cubic-bezier(0.22, 1, 0.36, 1)`), 150/200/300 ms; progress fills animate with
`scaleX`; skeletons fade statically. Icons are 18 px with a 1.5 stroke (lucide). Typography:
Manrope (Cyrillic + Latin) weights 400 body, 500 labels and row titles, 600 buttons and the one emphasised number; Cormorant
Garamond 500 (`font-display`) for page titles, section headings and the big kcal numbers (lining, tabular numerals),
JetBrains Mono for formulas; nothing is below 12 px and labels are sentence case (`.eyebrow` is 12 px, weight 500, muted).
Logo: brass sprig inside a ring (`public/favicon.svg`, `components/Logo.tsx`, PNG icons via
`scripts/make-icons.mjs`); app/theme colour `#0c1d18`.

## Desktop layout

The UI is mobile-first; below the `lg` breakpoint (1024px) nothing changes. From `lg` up (only `lg:`-prefixed classes or one `@media (min-width: 1024px)` block):

- A persistent left sidebar (`Sidebar` in `components/Shell.tsx`, 256px, testids `sidebar`, `sidebar-link-<path>`, `sidebar-theme`, `sidebar-logout`) replaces the mobile top bar and drawer, which are hidden. Non-home pages get an in-content Back button (`desktop-back`).
- `main` is offset by the sidebar and its column grows from 480px to 880px. The composer follows the same offset and width.
- Bottom sheets (`Sheet`, `AntoniaSheet`, the scanner "unknown barcode" dialog) become centered dialogs with rounded corners (520px; Antonia 816px, anchored above the composer). The drag-to-dismiss gesture is disabled there, Escape/backdrop/Back still close them.
- Diary meal cards and the Stats weight/water charts use two columns; Auth and Onboarding stay a centered ~440px column.
