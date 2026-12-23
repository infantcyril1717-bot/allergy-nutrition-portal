# Allergy-Aware Nutrition Planning & Professional Review Portal (NutriSafe)

Full-stack web application for allergy-aware nutrition planning, daily food tracking, offline USDA nutrition calculations, AI/ML meal recommendations, and professional trainer review (Builstry Services — Problem Statement 15: Fitness).

## Architecture

- **Frontend (`frontend/`)**: React 19 + Vite, role-based Client and Trainer portals preserving the clean white/soft-green clinical NutriSafe design.
- **Backend (`backend/`)**: FastAPI + SQLAlchemy 2 + PostgreSQL (`psycopg 3`), Argon2 password hashing (`pwdlib`), JWT Bearer authentication (`PyJWT`).
- **AI/ML Nutrition Engine (`backend/vendor/aiml/`)**: Verbatim integration of Member 2's repository ([AIML_Nutrition_Project](https://github.com/ashwinr0924-cpu/AIML_Nutrition_Project), commit `7ef5e79`), Python standard library only.
  - Dataset: USDA FoodData Central SR Legacy (April 2018) — **7,793 offline foods**, **19 mapped ingredients**, **17 fixed meal templates**.
  - Optional override: set `AIML_REPO_PATH` in `.env` to load from a separate local clone instead of `backend/vendor/aiml`.

## Safety & Limitations

- **Allergy safety**: USDA SR Legacy provides nutrient values only and cannot independently verify allergen absence or cross-contact. If a client declares **any** allergy, the engine strictly returns `NO_ELIGIBLE_OPTION` with detailed exclusions rather than generating an unverified plan. Declared allergies are never cleared or ignored.
- **No invented nutrition values**: Unmatched custom foods logged without USDA selection or complete nutrition label values are saved with `nutrition_verified=false` and `null` macros.
- **Professional review required**: Public registration creates `client` accounts only. Clients cannot approve their own plans. Trainers can access only their assigned clients and cannot approve blocked (`NO_ELIGIBLE_OPTION`), stale, or allergy-unverified plans.
- **Synthetic contract v1.0**: Requests sent to the teammate's engine pass `adult=true` and `synthetic=true` as required by the v1.0 contract; all outputs are drafts requiring professional review.
- **Stale plan invalidation**: Changing allergies, diet, or daily nutrition bounds automatically marks existing Draft/Pending/Approved plans as `is_stale=true` so they must be regenerated and re-reviewed.

## Environment Setup

1. Copy `.env.example` to `.env` (never commit `.env`!):
   - Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` for PostgreSQL.
   - Set a strong random `JWT_SECRET_KEY`.
2. Ensure PostgreSQL is running and database `allergy_nutrition_db` exists. Missing tables are created safely on FastAPI startup without modifying or dropping existing tables/records.

## Database Tables

| Table | Purpose |
| --- | --- |
| `users` | Existing auth accounts (`client`, `trainer`) |
| `client_profiles` | Diet, measurements, preferences, explicit `allergies_declared`, nutrition bounds |
| `allergies` | Client allergies validated against the AI/ML engine's 10 canonical allergen keys |
| `trainer_assignments` | Strict trainer-to-client assignment mapping |
| `food_logs` | Daily food tracking entries with USDA/manual/unverified provenance |
| `meal_plans` | AI/ML engine request snapshot, full response payload, review status, stale flags |
| `review_audits` | Immutable audit trail of generation, submission, revision, approval, and rejection |

## Running Locally

### 1. Start Backend (FastAPI)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- API Base URL: `http://127.0.0.1:8000`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`

### 2. Optional: Seed Local Trainer Account

Only run after reviewing `backend/seed_demo.py`. It never deletes or modifies existing users:

```powershell
cd backend
.\.venv\Scripts\python.exe seed_demo.py
```

### 3. Start Frontend (React + Vite)

In a second terminal:

```powershell
cd frontend
npm.cmd run dev
```

- Browser URL: `http://localhost:5173`
- Vite dev server proxies `/api/*` requests to `http://127.0.0.1:8000`.

## Running Automated Tests

Backend integration tests (uses an isolated temporary SQLite DB — does not modify PostgreSQL):

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest tests/test_portal.py -v
```

Frontend lint and production build:

```powershell
cd frontend
npm.cmd run lint
npm.cmd run build
```

## Key API Endpoints

- **Auth**: `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- **Profile & Targets**: `GET /profile`, `PUT /profile`, `PUT /profile/targets`
- **Allergies**: `GET /allergies/vocabulary`, `GET /allergies`, `POST /allergies`, `POST /allergies/confirm-none`, `PUT /allergies/{id}`, `DELETE /allergies/{id}`
- **Foods & Catalogue**: `GET /foods/units`, `GET /foods/search?q=...`, `GET /foods/usda/{fdc_id}`, `GET /foods/catalogue`
- **Daily Food Tracking**: `GET /food-logs?date=YYYY-MM-DD`, `POST /food-logs`, `PUT /food-logs/{id}`, `DELETE /food-logs/{id}`, `GET /nutrition/summary?date=YYYY-MM-DD`
- **AI/ML Recommendations**: `GET /recommendations/engine-info`, `GET /recommendations`, `POST /recommendations/generate`, `POST /recommendations/{id}/select-option`, `POST /recommendations/{id}/replace`, `POST /recommendations/recheck-day`, `POST /recommendations/{id}/submit`, `GET /recommendations/{id}/audit`
- **Trainer Review**: `GET /trainer/clients`, `POST /trainer/assignments`, `DELETE /trainer/assignments/{client_id}`, `GET /trainer/clients/{client_id}`, `GET /trainer/clients/{client_id}/allergies`, `GET /trainer/clients/{client_id}/food-logs`, `GET /trainer/clients/{client_id}/nutrition-summary`, `PUT /trainer/clients/{client_id}/targets`, `GET /trainer/reviews`, `POST /trainer/plans/{plan_id}/review`, `GET /trainer/plans/{plan_id}/audit`

## Security Notes

- Passwords are hashed with Argon2.
- JWT access tokens are stored in browser `localStorage` for this local college demo; for production deployments, prefer `HttpOnly`, `Secure`, `SameSite` cookies.
- Never commit `.env`, database credentials, or JWT secrets.
