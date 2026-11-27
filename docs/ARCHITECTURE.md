# Calorize — architecture & API contract

Calorize is a calorie/nutrition tracker for Ukraine (UI in Ukrainian and English) with an AI
assistant **"Mira"** powered by the user's own Anthropic API key.

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.15, FastAPI, SQLAlchemy 2.x (sync, `Mapped[]` style), Alembic, SQLite (`backend/data/calorize.db`) |
| Auth | Email+password (argon2 via `pwdlib`) and Google Sign-In (Google Identity Services ID token verified with `google-auth`). Session = JWT (HS256) in an httpOnly cookie `calorize_session`, SameSite=Lax, 30 days |
| AI | `anthropic` Python SDK, Messages API with a manual tool-use loop, per-user API key (stored Fernet-encrypted) |
| Barcodes / catalog | Local `products` table (seeded with common Ukrainian foods) + Open Food Facts (Ukraine) as a remote fallback, results cached locally |
| Push | Web Push (VAPID, `pywebpush`) + APScheduler job for water reminders |
| Frontend | React 19 + Vite + TypeScript + Tailwind CSS v4, react-router, TanStack Query, i18next (uk/en), lucide-react icons, recharts, `@zxing/browser` for barcode scanning, `vite-plugin-pwa` (service worker for push + installable PWA) |
| Deploy | One service: FastAPI serves the built frontend (`frontend/dist`) with SPA fallback; `Dockerfile` at repo root (multi-stage: node build → python runtime). SQLite file on a volume |

Dev: backend `uvicorn app.main:app --reload --port 8000` (from `backend/`), frontend `npm run dev`
(port 5173) with Vite proxy `/api` → `http://localhost:8000`.

### Config (env, `backend/.env`, see `backend/.env.example`)
`SECRET_KEY` (JWT + Fernet key derivation), `DATABASE_URL` (default `sqlite:///./data/calorize.db`),
`GOOGLE_CLIENT_ID` (optional; Google button hidden if empty), `VAPID_PRIVATE_KEY`/`VAPID_PUBLIC_KEY`
(auto-generated into `data/vapid.json` if absent), `VAPID_SUBJECT` (default `mailto:admin@localhost`),
`COOKIE_SECURE` (false in dev), `FRONTEND_DIST` (default `../frontend/dist`), `DEFAULT_AI_MODEL`
(default `claude-opus-5-5`). Also: `DATA_DIR` (default `data`; vapid.json + chat images), `CORS_ORIGINS`
(default `http://localhost:5173,http://127.0.0.1:5173`), `DISABLE_SCHEDULER` (tests).

## User flow

1. **Auth** — `/login` / `/register` (email+password) or "Continue with Google".
2. **API key** — `/onboarding/key`: user pastes an Anthropic API key (`sk-ant-...`, from
   console.anthropic.com → API Keys). Backend validates it with a cheap `models.list` call and stores it
   encrypted. Required to finish onboarding; changeable later in Profile.
3. **Profile** — sex, birthday, height, current weight, activity level.
4. **Goal** — lose / maintain / gain weight / gain muscle, target weight, pace (calm / confident / fast).
5. **Plan** — shows kcal/day + macros + ETA ("Твій план"), button → Diary.
6. **Diary** (home) — log food (search, barcode, create product, or chat with Mira), water, measurements,
   workouts. `profile.onboarded_at` is set at the end of step 5; until then the app redirects to the
   first unfinished step.

## Calculations (backend `app/services/calc.py`, single source of truth)

- Age from `birthday_date` (user timezone "today").
- **BMR** (Mifflin–St Jeor): male `10w + 6.25h − 5a + 5`, female `… − 161`. Rounded int.
- **TDEE** = BMR × `activity_coefficient` (1.2 sedentary, 1.375 light, 1.55 moderate, 1.725 active, 1.9 athlete).
- **kcal_per_day** = TDEE − adjustment (lose), TDEE (maintain), TDEE + adjustment (gain), TDEE + 250 (muscle / recomposition).
  Pace → `kcal_adjustment`: calm 300, confident 400, fast 550. Stored as a positive number (as in the export).
  Recomputed on every profile/weight change, using the latest weight log.
  If custom_kcal_per_day is set (user override, 800-10000; 
ull resets to automatic), it is used as the effective
  kcal_per_day (stored and returned) instead; bmr/tdee/bmi are still computed and macros derive from the effective kcal.
- **Macros** (unless `custom_*_g` set): protein 2.0 g/kg (1.6 for maintain), fat 0.75 g/kg (rounded),
  carbs = (kcal − 4P − 9F)/4, min 0.
- **kg/month** for a pace = adjustment × 30 / 7700, 1 decimal. **weeks_to_goal** = ceil(|current − target| × 7700 / (adjustment × 7)); goal date = today + weeks.
- **BMI** = kg / m², 1 decimal. `bmi_category` values are the keys `under|normal|over|obese` (UI localizes). Categories: <18.5 under, <25 normal, <30 over ("трохи вище норми"), ≥30 obese.
- **Body fat %** (US Navy) needs waist (`waist_navel`) + neck (+ hips for female) from the latest body measurement; otherwise `null` + list of missing fields.
- **Workout kcal** = MET × kg × 3.5 / 200 × minutes (rounded). MET table: walking 3.5, running 9.8, gym 5.0,
  hiit 8.0, basketball 6.5, cycling 7.5, stationary_bike 6.8, yoga 2.5, skiing 7.0, swimming 7.0,
  stretching 2.3, jump_rope 11.0, dancing 5.0, tennis 7.3, football 7.0, health_workout 5.0.
- **Water goal** default = 30 ml × kg rounded to 50, unless `water_goal_ml` set. Drinks logged as food with
  `is_drink=true` count toward `drinks_ml` (by grams ≈ ml).
- Diary "remaining" = kcal_per_day − eaten (workouts are shown separately, not added).
- `profile_completeness_pct`: share of {sex, growth_cm, birthday, weight, target, activity, any measurement, water goal} filled.

## Data model (SQLite) — mirrors `calorize-data.json`

`users`(id, name, email unique, password_hash null, google_sub unique null, locale 'uk'|'en', timezone default 'Europe/Kyiv',
anthropic_key_enc null, anthropic_key_hint null, ai_model, registered_at)

`profiles`(user_id PK/FK, sex, growth_cm, birthday_date, activity_coefficient, goal 'lose'|'maintain'|'gain'|'muscle',
pace 'calm'|'confident'|'fast', kcal_adjustment, kcal_per_day, custom_kcal_per_day (nullable override), target_kg, is_maintaining, is_recomposing,
custom_protein_g, custom_fat_g, custom_carb_g, water_goal_ml, water_portions JSON (default [250,500,1000]),
unit_weight, unit_portion, unit_length, unit_volume, unit_energy, units_confirmed_at, food_noise_index,
food_noise_tested_at, onboarded_at, onboarding_step, theme 'dark'|'light', created_at, updated_at)

`products`(id, owner_user_id null = global, title, title_en null, brand null, barcode null indexed, category,
is_drink, per-100 g: calories, proteins, fats, carbohydrates, fiber, sugar, added_sugar, sodium (mg), saturated_fat,
default_portion_g null, source 'seed'|'off'|'user'|'ai', created_at)

`food_intake`(id, user_id, date, meal 1=breakfast 2=lunch 3=dinner 4=snack, product_id null, product (title snapshot),
category, approximate bool, is_drink, grams, calories, proteins, fats, carbohydrates, fiber, sugar, added_sugar,
sodium, saturated_fat — **all nutrient values are for the logged portion**, created_at)

`weight_logs`(id, user_id, date unique per user, kg, source 'manual'|'ai'|'import')
`water_logs`(id, user_id, date, logged_at, ml)
`body_measurements`(id, user_id, date, chest, waist_narrowest, waist_navel, belly_widest, hips, right_thigh,
left_thigh, wrist, neck, biceps — cm, nullable)
`activity_logs`(id, user_id, date, logged_at, activity_type, duration_minutes, kcal_burned, source 'calculated'|'manual'|'ai', notes)
`peptide_logs`(id, user_id, logged_at, drug, dose_mg, notes)
`memory_facts`(id, user_id, fact, created_at)  — "Пам'ять Міри", facts Mira saved about the user
`chat_messages`(id, user_id, role 'user'|'assistant', content JSON (Anthropic content blocks incl. tool_use/tool_result,
images stored as file refs), display_text, actions JSON, created_at)
`push_subscriptions`(id, user_id, endpoint unique, p256dh, auth, created_at)
`notification_preferences`(user_id PK, water_enabled, interval_minutes default 90, start_hour 9, end_hour 21, last_sent_at)

## Export format

`GET /api/export` returns `calorize-data.json` (Content-Disposition attachment) with exactly these top-level keys,
same shapes as the reference export: `exported_at`, `account{id,name,email,locale,timezone,registered_at}`,
`profile{…all profile fields incl. user_id, created_at, updated_at}`, `health_settings` (null),
`subscription` (object with the reference keys; all null/0 — no paid plans in this app),
`notification_preferences` [], `food_intake` [{date, meal, product, category, approximate, is_drink, grams, calories,
proteins, fats, carbohydrates, fiber, sugar, added_sugar, sodium, saturated_fat}], `weight_logs` [{date, kg, source}],
`water_logs` [{logged_at, ml}], `daily_water` [{date, water_ml, drinks_ml, total_ml}], `body_measurements` [],
`activity_logs` [{logged_at, activity_type, duration_minutes, kcal_burned, source, notes}], `health_daily_metrics` [],
`peptide_logs` [], `memory_facts` [{fact, created_at}], `products_created` [{title, calories, proteins, fats,
carbohydrates, created_at}], `reviews` []. Datetimes ISO 8601 (`…T…+00:00` / `.000000Z` style as in the reference).
`POST /api/import` accepts the same file (multipart field `file`, or a raw JSON body) and merges it (idempotent-ish:
skips exact duplicates; profile fields are only filled when empty) → `{imported: {section: n}, skipped: n}`.
The export `profile` additionally carries `goal`, `pace`, `theme` (after `updated_at`) so a restore keeps the plan.
`products.search_text` (normalized lowercase title/title_en/brand) is an internal column for case-insensitive
Cyrillic search (SQLite `LIKE` only folds ASCII).

## REST API (all JSON under `/api`, cookie auth; errors `{"detail": "..."}`; dates `YYYY-MM-DD` in the user's local day)

### Auth & account
- `GET /api/auth/config` → `{google_client_id: string|null}`
- `POST /api/auth/register` `{name, email, password}` → `Me` (sets cookie)
- `POST /api/auth/login` `{email, password}` → `Me`
- `POST /api/auth/google` `{credential}` (GIS ID token) → `Me` (creates or links by email)
- `POST /api/auth/logout` → 204
- `GET /api/me` → `Me = {id, name, email, locale, timezone, registered_at, has_api_key, api_key_hint, ai_model, onboarding: {has_api_key, has_profile, has_goal, onboarded}}`; 401 if not logged in
- `PATCH /api/me` `{name?, email?, locale?, timezone?, ai_model?}` → `Me`
- `DELETE /api/me` → 204 (deletes everything)
- `PUT /api/me/api-key` `{api_key}` → `Me` (400 `invalid_api_key` if validation fails)
- `DELETE /api/me/api-key` → `Me`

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
- `Product = {id, title, title_en, brand, barcode, category, is_drink, default_portion_g, source, is_mine, per100: Nutrients}`
- `GET /api/products/search?q=&limit=20` → `Product[]` (user's own first, then global; if < 5 local hits, also Open Food Facts Ukraine, cached)
- `GET /api/products/barcode/{code}` → `Product` | 404 `not_found`
- `GET /api/products/mine` → `Product[]`; `POST /api/products` `{title, barcode?, brand?, category?, is_drink?, default_portion_g?, per100}` → `Product`; `PATCH`/`DELETE /api/products/{id}` (own only)
- `POST /api/products/from-photo` multipart `image`, optional `barcode` → `Product` (Claude vision reads the nutrition label / estimates the dish; requires API key, 402 `no_api_key` otherwise)

### Water, weight, measurements, workouts, peptides
- `POST /api/water` `{date, ml}` → `{id, date, logged_at, ml}`; `DELETE /api/water/{id}`; `GET /api/water/{date}` → `{logs, water_ml, drinks_ml, total_ml, goal_ml}`
- `GET /api/weight?days=90` → `[{date, kg, source}]`; `POST /api/weight` `{date, kg}` (upsert) ; `DELETE /api/weight/{date}`
- `GET /api/measurements` → `Measurement[]` (desc); `POST /api/measurements` `{date, ...fields}` (upsert per date; also logs weight if `weight_kg` given); `DELETE /api/measurements/{id}`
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

### Mira AI chat
- `GET /api/chat/messages?limit=50` → `ChatMessage[]` where `ChatMessage = {id, role, text, image_url|null, actions: Action[], created_at}`
- `POST /api/chat` multipart: `text` (may be empty if image), `image?` (jpeg/png/webp ≤ 8 MB), `date` (client's local date), `meal?` → `{messages: ChatMessage[] /* the stored user msg + final assistant msg */, changed: string[] /* e.g. ["diary","water","weight","activities","products","memory","profile"] */}`
- `DELETE /api/chat/messages` → 204 (clear history)
- `GET /api/chat/images/{name}` → stored image (owner only)
- `Action = {type: "food_added"|"food_updated"|"food_deleted"|"water_added"|"weight_logged"|"activity_added"|"product_created"|"memory_saved"|"profile_updated", label, date?, meal?, count?}` — rendered as green confirmation cards ("Вечеря +1 · Показати в щоденнику").
- 402 `{"detail":"no_api_key"}` if no key; 400 `{"detail":"anthropic_error: …"}` on API errors (invalid key, rate limit).

#### Mira implementation (backend `app/ai/`)
- Manual tool-use loop on the Messages API (no Managed Agents: each user brings their own key and the tools
  touch our DB). Model = `user.ai_model` (default `claude-opus-5-5`; selectable `claude-sonnet-5-5`, `claude-haiku-5-5`).
  Adaptive thinking (omit `thinking`), `output_config.effort = "low"` for chat responsiveness, `max_tokens` 16000.
  Handle `stop_reason == "refusal"` gracefully. Max 8 loop iterations.
- System prompt (static → cacheable): Mira is Calorize's nutrition assistant; answers in the user's locale
  (Ukrainian by default), short and warm, addresses the user by first name in vocative where natural;
  **only** does in-app things: logging/editing food, water, weight, workouts, measurements, answering questions about
  the user's nutrition data, plan and healthy eating; politely refuses unrelated requests (coding, general chat, etc.);
  never gives medical diagnoses; estimates portions from photos and says so; prefers catalog products
  (search first) and creates a new product when nothing matches (like "Для супу створила нову позицію в каталозі").
  Dynamic context (today's date in the user's timezone, profile summary, today's totals, memory facts) goes in a
  mid-conversation/last user-turn context block, not in the cached system prompt.
- Tools (JSON-schema, `strict: true`): `search_products(query)`, `create_product(title, per100…, is_drink, category)`,
  `add_food_entries(entries: [{date, meal, product_id?|manual nutrients, grams, approximate}])`,
  `update_food_entry(id, grams?, meal?)`, `delete_food_entry(id)`, `get_diary(date)`, `get_stats(days)`,
  `log_water(date, ml)`, `log_weight(date, kg)`, `log_activity(date, activity_type, duration_minutes, kcal_burned?)`,
  `log_measurements(date, …)`, `get_profile_and_plan()`, `save_memory_fact(fact)`, `delete_memory_fact(id)`.
  Each tool execution appends an `Action` for the UI and a `changed` tag.
- History: last ~20 stored messages are replayed (full content blocks, unchanged, so thinking blocks stay valid).

## Frontend structure (`frontend/src`)

Routes: `/login`, `/register`, `/onboarding/key`, `/onboarding/profile`, `/onboarding/goal`, `/onboarding/plan`,
`/` (Diary), `/stats`, `/products`, `/peptides`, `/profile`, `/profile/goals` (Цілі і розрахунки),
`/profile/memory`, `/profile/notifications`, `/profile/api-key`, `/profile/data` (export/import/delete), `/chat`
(full-screen Mira on mobile; also available as a bottom sheet from every page).

Shell (from the screenshots): floating top bar with rounded-square glass buttons — back (on sub-pages), orange citrus
logo (→ Diary), gear (→ Profile) on the left, hamburger on the right opening a side drawer (sections ВИГЛЯД: Тема;
ТРЕКІНГ: Щоденник, ШІ аналіз, Статистика; КАТАЛОГ: Продукти, GLP-1/пептиди; plus Профіль, Вийти). Fixed bottom
composer on main pages: camera button (left) → barcode scanner / food photo; pill input with rotating example
prompts ("Додай мій протеїновий …", "проаналізуй мій сьогодні…", "Я тренуюсь достатньо?"); orange mic button
(Web Speech API, `uk-UA`/`en-US`). Submitting opens the Mira bottom sheet ("MI" avatar, "Mira AI", trash = clear,
"Згорнути").

Design tokens: background `#0a0a0a`, card `#1c1c1e`, card-2 `#232326`, border `rgba(255,255,255,.06)`, text `#f5f5f5`,
muted `#8e8e93`, accent orange `#f59e0b` / gradient `#d97706→#b45309` (primary buttons), selection outline
`#eab308`, macro colors (diary): protein `#38bdf8`, fat `#facc15`, carbs `#34d399`; workouts red `#e11d48`;
success green `#10b981`. Radius 24–28 px cards, 16 px inputs. Font: Manrope (Cyrillic), monospace JetBrains Mono for
formulas. Light theme = same layout with inverted neutrals.
