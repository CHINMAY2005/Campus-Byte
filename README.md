# CampusBite — Full-Stack Campus Restaurant Ordering & Delivery Platform

## Project Overview & Problem Statement

Campus dining orders frequently break down when managed through ad-hoc chat groups or static spreadsheets — students lack real-time order visibility, kitchens struggle to queue orders and dispatch drivers, and administrators have no centralized audit trail.

**CampusBite** solves this with a full-stack ordering and delivery web platform serving four distinct campus roles (**Customers**, **Restaurant Owners**, **Delivery Partners**, and **Admins**). Every permission check, order state transition, payment ledger entry, stale-order nudge, and AI insight is enforced cleanly on the FastAPI backend.

### Explicit Scope & Non-Goals
- **Dummy Payment System**: Uses an internal `payment_ledger` (`upi`, `wallet`, `cod`) instead of real Razorpay/Stripe gateways.
- **Single-Restaurant Cart**: One order belongs to one restaurant; switching restaurants prompts to reset the cart (matching Zomato/Swiggy behavior).
- **Manual Driver Assignment**: Restaurant owners manually assign available delivery partners rather than using automated dispatch routing.
- **No Live GPS / Push Notifications**: Delivery status updates happen in discrete workflow stages, and stale-order reminders appear inside the web notification bell.
- **No CI/CD GitHub Actions**: Relies on native Render & Vercel Git integrations.

### High-Level Architecture

1. **Frontend (`frontend/`)** — Static Vanilla HTML5, CSS3, and ES Module JavaScript hosted on **Vercel** (zero bundler / zero `npm start`).
2. **Backend (`backend/`)** — **FastAPI + Uvicorn** REST API hosted on **Render**.
3. **Database** — **PostgreSQL on Supabase** accessed via SQLAlchemy ORM (`psycopg` v3), with automatic SQLite support for local development and automated tests.
4. **Applied AI** — **Google Gemini** (`gemini-2.5-flash`) generates order summaries and dish insights from customer order history.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | Vanilla JavaScript (ES Modules), HTML5, CSS3 |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings |
| **ORM & Database** | SQLAlchemy ORM, PostgreSQL (Supabase), SQLite (Local Dev/Test) |
| **Auth & Security** | JWT (`PyJWT`), Bcrypt password hashing (`bcrypt`), Server-side RBAC |
| **Middleware & Ops** | Sliding-window Rate Limiter (`5 req/sec`), Rotating Logs + `X-Request-ID`, Background Reminder Task |
| **Applied AI** | Google Gemini REST API (`AI_REQUEST_PER_HOUR` hourly limit + deterministic fallback) |
| **Hosting** | Vercel (Frontend), Render (Backend), Supabase (PostgreSQL) |

---

## Features List

- **Authentication & User Profiles**: Email/password registration and login with salted Bcrypt password hashes, JWT access & refresh tokens (`POST /auth/refresh`), token revocation (`POST /auth/logout`, `/auth/change-password`), and customizable profile image URLs.
- **Server-Enforced RBAC**: Strict route and ownership checks across `customer`, `restaurant_owner`, `delivery_partner`, and `admin`. Restaurant owners can only manage their own menu and orders; delivery partners can only access and advance orders assigned to them.
- **Restaurant & Menu CRUD**: Browse campus restaurants (`GET /restaurants`) and menus (`GET /restaurants/{id}/menu`), plus owner CRUD (`POST`, `PATCH`/`PUT`, `DELETE`) and dish availability flags (`is_available`).
- **Checkout & Dummy Payment Ledger**: Persists item name & price snapshots in `order_items` and writes immutable `charge` and `refund` rows to `payment_ledger` via `POST /payment`.
- **Strict Order State Machine**: `pending -> placed -> accepted -> preparing -> ready -> assigned -> out_for_delivery -> delivered` (or `cancelled` before `out_for_delivery`). Invalid or backward transitions return `409 Conflict`.
- **Unified `/dashboard` with Filters & Sorting**: Role-aware `/dashboard` endpoint and UI supporting `status`, `payment_status`, `return_status`, `date_from`, `date_to`, `search`, and `sort` query parameters with paginated `{ items, page, limit, total, pages }` responses.
- **Delivery Partner Workflow**: Owners inspect available partners (`GET /deliveries/availability`) and assign orders (`POST /deliveries/assign`); partners update status through `out_for_delivery` and `delivered` (`PATCH /deliveries/{id}/status`).
- **Reviews & Returns/Refunds**: Post-delivery 1–5 star ratings (`POST /review`) and return/refund requests (`POST /orders/{id}/return`), approved or rejected by owners (`PATCH /orders/{id}/return`).
- **Gemini AI Order Insights**: Two modes (`summary` for last 5 orders, `insights` for historical trends & suggestions) rate-limited at `AI_REQUEST_PER_HOUR` (default `10/hour/customer`). Falls back cleanly if `GEMINI_API_KEY` is unset.
- **Background Reminder Worker**: Scans for stalled accepted/pending orders beyond `ORDER_STALE_THRESHOLD_MINUTES` and surfaces alerts in the notification bell (`admin_reminders`).
- **Client & Server Logging**: Rotating file logs (`backend/logs/campusbite.log`) with `X-Request-ID` correlation + browser log capture (`POST /logs/client`).

---

## Fresh-Laptop Local Setup Instructions

No Node.js or `npm` step is needed — both the backend API and the Vanilla JS frontend dev server run using Python.

### 1. Clone & Create Virtual Environment

**Windows (PowerShell):**
```powershell
git clone https://github.com/CHINMAY2005/Campus-Byte.git
cd Campus-Byte
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt
copy backend\.env.example backend\.env
```

**macOS / Linux (`bash` / `zsh`):**
```bash
git clone https://github.com/CHINMAY2005/Campus-Byte.git
cd Campus-Byte
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cp backend/.env.example backend/.env
```

*(Optional)* Add your Google AI Studio key to `GEMINI_API_KEY` inside `backend/.env` to enable live Gemini responses (if left blank, AI endpoints fall back to deterministic statistics).

### 2. Start the Backend Server (FastAPI)

From the `backend/` folder with your `.venv` active:

```bash
cd backend
uvicorn main:app --reload --port 8000
```

> Both `uvicorn main:app` (`backend/main.py`) and `uvicorn app.main:app` (`render.yaml`) launch the same FastAPI app.

### 3. Start the Frontend Server (Vanilla JS)

In a **second terminal** from the repository root (`Campus-Byte/`):

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\python.exe frontend\dev_server.py 3000
```

**macOS / Linux:**
```bash
./.venv/bin/python frontend/dev_server.py 3000
```

Open **`http://127.0.0.1:3000`** in your browser (`dev_server.py` serves static assets and mirrors Vercel SPA rewrites for `/dashboard`, `/login`, and `/orders/...`).

### 4. Run Automated Tests

```bash
python -m pytest backend/tests -v
```

---

## API Documentation & Authentication

- **Interactive Swagger UI**: Open `http://127.0.0.1:8000/docs` (or `https://<your-render-service>.onrender.com/docs`).
- **Raw OpenAPI JSON**: Available at `/openapi.json`.
- **Health Checks**: `GET /` and `GET /health` return `200 OK` JSON status payloads.
- **Authenticating in Swagger / API Clients**:
  1. Call `POST /auth/login` (or `POST /auth/register`) to receive `access_token` and `refresh_token`.
  2. Click **Authorize** in Swagger `/docs` (or attach `Authorization: Bearer <access_token>` to HTTP requests).
  3. See [docs/API_REFERENCE.md](./docs/API_REFERENCE.md) for the full RBAC matrix, state machine rules, pagination contract, and error formats.

### Endpoint Summary (Grouped by Resource)

| Resource | Endpoints |
| --- | --- |
| **Health & Docs** | `GET /`, `GET /health`, `GET /docs`, `GET /openapi.json` |
| **Auth** | `POST /auth/register` (`/auth/signup`), `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/change-password` |
| **Users** | `GET /users/me` (`/user/me`), `PATCH /users/me`, `GET /users` (Admin), `GET /users/{id}`, `PATCH /users/{id}` (Admin), `DELETE /users/{id}` (Admin) |
| **Restaurants** | `GET /restaurants`, `GET /restaurants/{id}`, `POST /restaurants` (Admin), `PATCH /restaurants/{id}`, `DELETE /restaurants/{id}` (Admin) |
| **Menu** | `GET /restaurants/{id}/menu`, `GET /menu/items/{id}`, `POST /restaurants/{id}/menu/items`, `PATCH / PUT /menu/items/{id}`, `DELETE /menu/items/{id}` |
| **Orders & Payments** | `POST /orders`, `GET /orders`, `GET /orders/{id}`, `GET /orders/{id}/status`, `PATCH /orders/{id}`, `DELETE /orders/{id}`, `PATCH /orders/{id}/status`, `POST /payment`, `GET /payments`, `POST /orders/{id}/return`, `PATCH /orders/{id}/return` |
| **Deliveries** | `GET /deliveries/availability`, `POST /deliveries/assign`, `GET /deliveries/{id}`, `GET /deliveries/{id}/status`, `PATCH /deliveries/{id}/status` |
| **Reviews & AI** | `POST /review`, `POST /orders/{id}/review`, `GET /restaurants/{id}/reviews`, `POST /ai/summary`, `POST /ai/insights`, `GET /ai/recommendations`, `POST /ai/chat`, `POST /ai/predictions/demand`, `POST /insights` |
| **Dashboard & Ops** | `GET /dashboard`, `GET /reminders`, `PATCH /reminders/{id}/read`, `POST /reminders/check`, `POST /logs/client` |

---

## Environment Variables

Store local values in untracked `backend/.env` (copied from `backend/.env.example`) and set production values directly in Render / Vercel dashboards. **Never commit real secrets or API keys.**

| Variable | Scope / Required? | Default / Example | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | Required in prod | `sqlite:///./campusbite.db` | Local SQLite path or Supabase **Session pooler** URI with `?sslmode=require` |
| `JWT_SECRET` | Required in prod | `<random-32+-char-secret>` | Signs HS256 JWT tokens (`JWT_SECRET_KEY` alias also accepted) |
| `JWT_ALGORITHM` | Optional | `HS256` | JWT signing algorithm |
| `JWT_EXPIRE_MINUTES` | Optional | `60` | Access token lifetime in minutes |
| `JWT_REFRESH_EXPIRE_DAYS` | Optional | `7` | Refresh token lifetime in days |
| `CORS_ORIGINS` | Required in prod | `http://localhost:3000,...` | Comma-separated allowed frontend URLs (`CORS_ORIGIN` singular alias also accepted) |
| `GEMINI_API_KEY` | Optional (AI) | *(empty locally)* | Google AI Studio API key (`backend/.env` locally or Render env var in prod) |
| `GEMINI_MODEL` | Optional | `gemini-2.5-flash` | Gemini model ID used by `gemini_insights.py` |
| `AI_REQUEST_PER_HOUR` | Optional | `10` | Hourly Gemini API quota per customer |
| `RATE_LIMIT_REQUESTS` | Optional | `5` | Max requests per sliding window per user/IP |
| `RATE_LIMIT_WINDOW_SECONDS` | Optional | `1` | Sliding window duration in seconds |
| `ORDER_STALE_THRESHOLD_MINUTES` | Optional | `60` | Minutes before background job flags an un-updated order as stale |
| `REMINDER_POLL_INTERVAL_SECONDS` | Optional | `60` | Background reminder check interval |
| `APP_NAME` | Optional | `CampusBite API` | Service display name |
| `ENVIRONMENT` | Optional | `development` / `production` | Runtime environment tag |
| `DEBUG` | Optional | `false` (`true` in `.env.example`) | Debug mode flag |
| `LOG_LEVEL` | Optional | `INFO` | Logging verbosity (`INFO`, `DEBUG`, `WARNING`) |
| `LOG_FILE_PATH` | Optional | `logs/campusbite.log` | Relative rotating server log file path |
| `SEED_DEMO_DATA` | Optional | `true` | Auto-populates sample restaurants, dishes, orders, and demo logins on empty DB |
| `API_BASE_URL` | Optional (Vercel) | `https://<render-app>.onrender.com` | Read by `frontend/build.sh` on Vercel to generate `frontend/config.js` |

---

## Production Deployment Guide (Supabase + Render + Vercel)

### 1. Database Setup on Supabase
1. Create a free PostgreSQL project on **Supabase**.
2. Go to **Connect -> Connection String -> URI** and choose **Session pooler** (IPv4-compatible for Render free tier).
3. Replace `[YOUR-DATABASE-PASSWORD]` and append `?sslmode=require`:
   `postgresql://postgres.<project_ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require`

### 2. Backend Deployment on Render
1. Connect your GitHub account to **Render**, click **New -> Web Service**, and pick this repository.
2. Configure:
   - **Root Directory**: `backend`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT` (or `uvicorn app.main:app --host 0.0.0.0 --port $PORT`)
   - **Health Check Path**: `/health`
3. Add environment variables (`ENVIRONMENT=production`, `DATABASE_URL`, strong random `JWT_SECRET`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `AI_REQUEST_PER_HOUR`, and `CORS_ORIGIN`).
4. Deploy and confirm logs show `CampusBite API started` and `Uvicorn running`.

### 3. Frontend Deployment on Vercel
1. Connect GitHub to **Vercel**, import this repository, and set **Root Directory** to `frontend`.
2. Choose either configuration:
   - **Build Script + Env Var (Recommended)**: Set **Build Command** `bash build.sh`, **Output Directory** `.`, and Vercel env var `API_BASE_URL` = `https://<your-render-service>.onrender.com`.
   - **Direct URL (Zero Build)**: Leave Build Command empty, **Output Directory** `.`, and update `RENDER_API_URL` directly inside `frontend/config.js`.
3. Deploy and keep GitHub auto-deploys enabled.

### 4. Sync CORS Between Vercel & Render
1. Copy your deployed Vercel URL (e.g., `https://campus-bite.vercel.app` with **no trailing slash**).
2. On **Render -> Environment**, set `CORS_ORIGIN` (or comma-separated `CORS_ORIGINS`) to that exact Vercel URL.
3. Click **Save Changes** and wait for Render to redeploy.

---

## Deployment URLs

| Service | Local URL | Production URL (update after deploy) |
| --- | --- | --- |
| **Frontend (Vercel)** | `http://127.0.0.1:3000` | `https://<your-vercel-app>.vercel.app` |
| **Backend API (Render)** | `http://127.0.0.1:8000` | `https://<your-render-service>.onrender.com` |
| **Swagger API Docs** | `http://127.0.0.1:8000/docs` | `https://<your-render-service>.onrender.com/docs` |
| **Health Endpoint** | `http://127.0.0.1:8000/health` | `https://<your-render-service>.onrender.com/health` |

---

## Demo Account Credentials

Seeded automatically when `SEED_DEMO_DATA=true`. Password for every demo user: **`Campus123!`**

| Role | Email | Purpose |
| --- | --- | --- |
| Customer | `customer@campusbite.edu` | Preloaded with 2 delivered orders for testing Gemini AI Insights |
| Restaurant Owner | `owner.spice@campusbite.edu` | Manages **Spice Junction** (includes a sample stale-order reminder) |
| Restaurant Owner | `owner.brew@campusbite.edu` | Manages **Midnight Brew Cafe** |
| Delivery Partner | `driver1@campusbite.edu` | **Rohan Verma** |
| Admin | `admin@campusbite.edu` | Platform management (`/users`, restaurants, full dashboard visibility) |

---

## 5-Minute Demo Walkthrough & Review Materials

- **Step-by-step live demo script + fallback plan**: See [docs/DEMO_GUIDE.md](./docs/DEMO_GUIDE.md).
- **Pre-review & post-deployment submission checklist**: See [docs/SUBMISSION_CHECKLIST.md](./docs/SUBMISSION_CHECKLIST.md).
- **Detailed Auth, RBAC, State Machine & Error Reference**: See [docs/API_REFERENCE.md](./docs/API_REFERENCE.md).

---

## Post-Deployment Testing

- [ ] **Health & Docs**: Verify `GET /`, `GET /health` (`200 OK`), and `/docs` load cleanly on Render.
- [ ] **CORS**: Confirm Vercel loads **API Connected** in the footer without DevTools CORS errors.
- [ ] **Auth & RBAC**: Register a customer, verify owner/admin routes return `403` to customers.
- [ ] **End-to-End Order Flow**: Browse menu -> place order -> dummy `upi` payment -> owner advances `accepted -> preparing -> ready -> assigned` -> partner advances `out_for_delivery -> delivered`.
- [ ] **Reviews, Refunds & Bell**: Test post-delivery rating (`POST /review`), return request approval/rejection, and stale-order reminder bell.
- [ ] **AI Insights**: Run Summary (`prompt_type="summary"`) and Insights (`prompt_type="insights"`) as `customer@campusbite.edu`.

---

## Known Limitations & Future Roadmap

### Honest Current Limitations
- **Simulated Payments Only**: `POST /payment` logs entries to `payment_ledger` without integrating a live payment gateway.
- **In-Memory Rate Limiter**: Both the global `5 req/sec` limiter and `10 req/hour` AI quota store counters in memory per single Uvicorn worker process and reset on server restart (not shared across multi-worker / multi-instance deployments).
- **Polling Notification Bell**: Stale-order reminders are generated on a timer (`REMINDER_POLL_INTERVAL_SECONDS`) and displayed inside the UI bell icon rather than via WebSockets or OS push notifications.
- **Free-Tier Cold Starts**: Render's free web tier sleeps after inactivity and may take 30–60 seconds on the initial request.

### What Would Be Built Next
- Shared Redis-backed rate limiting & multi-worker deployment support
- WebSocket or Server-Sent Events (SSE) for instant live order-status updates in customer/kitchen views
- Real Razorpay/Stripe test-mode webhook integration alongside automated driver dispatch scoring

---

## Project Folder Structure

```text
Campus-Byte/
├── .gitattributes               # Enforces LF endings on shell scripts
├── .gitignore                   # Excludes .venv, backend/.env, *.db, logs/
├── README.md                    # Main project documentation
├── render.yaml                  # Render backend blueprint
├── docs/
│   ├── API_REFERENCE.md         # Auth, RBAC, state machine & error schemas
│   ├── DEMO_GUIDE.md            # 5-minute demo script & fallback prep
│   └── SUBMISSION_CHECKLIST.md  # Pre-review & deploy verification checklist
├── backend/
│   ├── .env.example             # Environment variable template (no real secrets)
│   ├── main.py                  # Root ASGI alias (`uvicorn main:app`)
│   ├── requirements.txt         # Runtime Python dependencies for Render
│   ├── requirements-dev.txt     # Local development & pytest dependencies
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, rate limit middleware, /, /health
│   │   ├── core/                # Settings, Bcrypt/JWT security, logging, middleware
│   │   ├── db/                  # SQLAlchemy session management & seed data
│   │   ├── models/              # SQLAlchemy ORM models & enums
│   │   ├── schemas/             # Pydantic request/response contracts
│   │   ├── api/
│   │   │   ├── dependencies.py  # JWT verification & RBAC dependencies
│   │   │   └── routes/          # REST API route modules
│   │   ├── services/            # State machine, Gemini AI & reminder worker
│   │   └── utils/               # Pagination utilities
│   └── tests/                   # Automated pytest integration & RBAC suite
└── frontend/
    ├── build.sh                 # Optional Vercel build script injecting API_BASE_URL
    ├── config.js                # Runtime API base URL configuration
    ├── dev_server.py            # Local static + SPA fallback dev server
    ├── index.html               # Single-page app entry HTML
    ├── vercel.json              # Vercel SPA rewrites configuration
    ├── css/
    └── js/
```
