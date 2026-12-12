# CampusBite — Full-Stack Campus Restaurant Ordering & Delivery Platform

## Project Overview

CampusBite is a full-stack restaurant ordering and delivery capstone platform designed for campus food courts, cafes, and hostels. It connects **Customers**, **Restaurant Owners**, **Delivery Partners**, and **Admins** through a strict role-based REST API, server-enforced order state machine, dummy payment ledger, stale-order reminder bell, and Gemini-powered order insights.

### High-Level Architecture

1. **Frontend (`frontend/`)** — Static Vanilla HTML5, CSS3, and ES Module JavaScript hosted on **Vercel** (free tier).
2. **Backend (`backend/`)** — **FastAPI + Uvicorn** REST API hosted on **Render** (free tier).
3. **Database** — **PostgreSQL on Supabase** (free tier) accessed via SQLAlchemy (`psycopg` v3), with SQLite support for local development and automated testing.
4. **Applied AI** — **Google Gemini** (`gemini-2.5-flash` via Google AI Studio API) summarizes customer order history and generates personalized campus dish insights.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | Vanilla JavaScript (ES Modules), HTML5, CSS3 |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings |
| **ORM & Database** | SQLAlchemy ORM, PostgreSQL (Supabase), SQLite (Local Dev/Test) |
| **Auth & Security** | JWT (`PyJWT`), Bcrypt password hashing (`bcrypt`), Server-side RBAC |
| **Middleware & Ops** | Sliding-window Rate Limiter (`5 req/sec`), Rotating Logs + `X-Request-ID`, Background Reminders |
| **Applied AI** | Google Gemini REST API (per-customer hourly rate limiting) |
| **Hosting** | Vercel (Frontend), Render (Backend), Supabase (PostgreSQL) |

---

## Features List

- **Authentication & User Profiles**: Email/password signup and login with salted Bcrypt password hashes, short-lived JWT access tokens, refresh tokens (`POST /auth/refresh`), logout, password rotation, and customizable user profile image URLs.
- **Role-Based Access Control (RBAC)**: Strict backend enforcement for 4 roles (`customer`, `restaurant_owner`, `delivery_partner`, `admin`). Owners can only edit their own restaurant's menu and orders; drivers only see and advance assigned deliveries.
- **Restaurant & Menu Management**: Public restaurant browsing (`GET /restaurants`) and menu listings (`GET /restaurants/{id}/menu`), plus owner CRUD (`POST`, `PATCH`/`PUT`, `DELETE`) and availability toggles (`is_available`) for dishes.
- **Single-Restaurant Cart & Checkout**: Adding items from a different restaurant prompts and resets the cart, matching Zomato/Swiggy behavior. Item name and unit price snapshots are persisted in `order_items`.
- **Dummy Payment Ledger (`POST /payment`)**: Supports `upi`, `wallet`, and `cod`, logging `charge` and `refund` ledger entries in `payment_ledger`.
- **Server-Enforced Order State Machine**: `pending -> placed -> accepted -> preparing -> ready -> assigned -> out_for_delivery -> delivered` (or `cancelled` before `out_for_delivery`). Invalid or backward transitions (e.g., moving `delivered` back to `placed`) fail with `409 Conflict`.
- **Unified `/dashboard` with Filters & Sorting**: Role-aware `/dashboard` view supporting `status`, `payment_status`, `return_status`, `date_from`, `date_to`, `search`, and `sort` query parameters with paginated `{ items, page, limit, total, pages }` responses.
- **Delivery Partner Workflow**: Owners view available partners (`GET /deliveries/availability`) and assign orders (`POST /deliveries/assign`); partners mark deliveries `out_for_delivery` and `delivered` (`PATCH /deliveries/{id}/status`).
- **Reviews & Returns/Refunds**: Customers rate delivered orders (`1-5` stars via `POST /review`) and request refunds (`POST /orders/{id}/return`), which owners approve or reject (`PATCH /orders/{id}/return`).
- **Gemini AI Order Insights**: Two prompt modes (`summary` for last 5 orders, `insights` for multi-month trends & recommendations) rate-limited at `AI_REQUEST_PER_HOUR` (default `10/hour/customer`). Falls back to deterministic local insights if `GEMINI_API_KEY` is omitted.
- **Background Reminder Worker**: Periodically scans for accepted/pending orders exceeding `ORDER_STALE_THRESHOLD_MINUTES` and creates `admin_reminders` surfaced in the website's notification bell.
- **Client & Server Logging**: Structured backend file logs (`logs/campusbite.log`) paired with frontend error reporting (`POST /logs/client` + client logs modal).

---

## Local Setup Instructions

### 1. Backend Setup (FastAPI)

```powershell
# From repository root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt

# Copy environment template and optionally add GEMINI_API_KEY
copy backend\.env.example backend\.env

# Start FastAPI server (http://127.0.0.1:8000)
cd backend
uvicorn main:app --reload --port 8000
```

> Note: Both `uvicorn main:app` (via `backend/main.py`) and `uvicorn app.main:app` (via `render.yaml`) start the same FastAPI app.

### 2. Frontend Setup (Vanilla JS)

In a second terminal from the repository root:

```powershell
python frontend\dev_server.py 3000
```

Open `http://127.0.0.1:3000` in your browser. `dev_server.py` serves static assets and rewrites SPA routes (`/dashboard`, `/login`, `/restaurants/...`) to `index.html`, matching `frontend/vercel.json`.

### 3. Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

---

## Environment Variables

Configure locally in `backend/.env` (gitignored) and in Render Dashboard for production:

| Variable | Example / Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `CampusBite API` | Service name shown in `/health`, `/` and OpenAPI docs |
| `ENVIRONMENT` | `development` / `production` | Runtime environment identifier |
| `DEBUG` | `true` / `false` | Enables verbose debug logging when `true` |
| `DATABASE_URL` | `sqlite:///./campusbite.db` | Database connection URL (`?sslmode=require` for Supabase Postgres) |
| `JWT_SECRET` | `<32+ random chars>` | Secret key for signing JWT tokens (`JWT_SECRET_KEY` alias also accepted) |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `JWT_EXPIRE_MINUTES` | `60` | Access token lifetime in minutes |
| `JWT_REFRESH_EXPIRE_DAYS` | `7` | Refresh token lifetime in days |
| `CORS_ORIGINS` | `http://localhost:3000,...` | Comma-separated allowed frontend URLs (`CORS_ORIGIN` alias also accepted) |
| `RATE_LIMIT_REQUESTS` | `5` | Max requests per user/IP per sliding window |
| `RATE_LIMIT_WINDOW_SECONDS` | `1` | Sliding window duration in seconds |
| `GEMINI_API_KEY` | *(optional)* | Google AI Studio key for Gemini summaries/insights |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID used by `gemini_insights.py` |
| `AI_REQUEST_PER_HOUR` | `10` | Hourly Gemini API quota per customer |
| `ORDER_STALE_THRESHOLD_MINUTES` | `60` | Delay before background task flags an order as stale |
| `REMINDER_POLL_INTERVAL_SECONDS` | `60` | Background reminder worker check interval |
| `LOG_LEVEL` | `INFO` | Logging level (`INFO`, `DEBUG`, `WARNING`, etc.) |
| `LOG_FILE_PATH` | `logs/campusbite.log` | Relative path for rotating backend log file |
| `SEED_DEMO_DATA` | `true` | Auto-populates demo restaurants, menu items, users, and orders when DB is empty |
| `API_BASE_URL` *(Vercel build)* | `https://<render-app>.onrender.com` | Optional Vercel env var consumed by `frontend/build.sh` to generate `frontend/config.js` |

---

## Production Deployment Guide (Supabase + Render + Vercel)

### 1. Database Setup on Supabase

1. Create a free PostgreSQL project on **Supabase**.
2. Open **Project Settings -> Database -> Connection String** (Transaction or Session Pooler URI) and append `?sslmode=require`.
   Example:
   `postgresql://postgres.<project_ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require`

### 2. Backend Deployment on Render

1. Connect your GitHub account to **Render** and click **New -> Web Service** selecting this repository (or use `render.yaml`).
2. Set **Root Directory** to `backend`.
3. Configure **Build Command**: `pip install -r requirements.txt`
4. Configure **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT` (or `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
5. Set **Health Check Path** to `/health`.
6. Add Environment Variables: `ENVIRONMENT=production`, `DATABASE_URL` (Supabase URI), `JWT_SECRET`, `JWT_ALGORITHM=HS256`, `JWT_EXPIRE_MINUTES=60`, `CORS_ORIGIN` / `CORS_ORIGINS`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-2.5-flash`, `AI_REQUEST_PER_HOUR=10`.
7. Deploy and monitor startup logs (`CampusBite API started` and health check `200 OK`).

### 3. Frontend Deployment on Vercel

1. Connect your GitHub account to **Vercel**, import this repository, and set **Root Directory** to `frontend` with **Output Directory** `.` (enable automatic deployments from GitHub).
2. Choose either backend URL configuration approach:
   - **Option A — Build Script + Environment Variable (Recommended)**:
     - Set **Build Command**: `bash build.sh`
     - Set **Output Directory**: `.`
     - Add Vercel Environment Variable `API_BASE_URL` = `https://<your-render-service>.onrender.com` (no trailing slash). `frontend/build.sh` generates `frontend/config.js` at build time.
   - **Option B — Direct Static URL (Zero Build Step)**:
     - Leave **Build Command** empty and **Output Directory** as `.`.
     - Edit `RENDER_API_URL` directly in `frontend/config.js` and push to GitHub.
3. Deploy on Vercel. `frontend/vercel.json` handles SPA rewrites to `/index.html`.

### 4. CORS Configuration (Frontend <-> Backend Sync)

If the browser blocks requests with a CORS error after deploying Vercel:
1. Copy your exact Vercel deployment origin (e.g., `https://campus-bite.vercel.app`, without a trailing slash).
2. In Render Dashboard -> **Environment**, add or update `CORS_ORIGIN` (or comma-separated `CORS_ORIGINS`) with that Vercel URL.
3. Click **Save Changes** / **Manual Deploy** on Render so the FastAPI CORS middleware reloads with the updated origin.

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

Seeded automatically when `SEED_DEMO_DATA=true`. Password for all demo accounts: `Campus123!`

| Role | Email | Notes |
| --- | --- | --- |
| Customer | `customer@campusbite.edu` | Has 2 historical delivered orders for Gemini Insights |
| Restaurant Owner | `owner.spice@campusbite.edu` | Manages **Spice Junction** (includes a sample stale-order reminder) |
| Restaurant Owner | `owner.brew@campusbite.edu` | Manages **Midnight Brew Cafe** |
| Delivery Partner | `driver1@campusbite.edu` | Rohan Verma |
| Admin | `admin@campusbite.edu` | Full platform oversight |

---

## Post-Deployment Testing

Run through this checklist once Supabase, Render, and Vercel are live:

- [ ] **Backend Health**: Open `GET /` and `GET /health` on Render; confirm `200 OK` JSON response.
- [ ] **API Docs**: Open `/docs` on Render and confirm OpenAPI schema loads cleanly.
- [ ] **CORS Verification**: Open the Vercel URL, inspect the footer API indicator (`API Connected`) and confirm zero CORS errors in DevTools Console/Network.
- [ ] **Authentication & RBAC**: Sign in with a Customer demo account, then confirm owner/admin actions return `403 Forbidden`.
- [ ] **Order & Payment Flow**: Add menu items from one restaurant, verify switching restaurants clears cart on confirmation, place order, and complete dummy `upi` payment.
- [ ] **Owner Dashboard & Filters**: Log in as `owner.spice@campusbite.edu`, filter orders by status/date, advance status (`accepted -> preparing -> ready`), and assign `driver1@campusbite.edu`.
- [ ] **Delivery Partner Flow**: Log in as `driver1@campusbite.edu`, mark order `out_for_delivery` and then `delivered`.
- [ ] **Review & Refund Flow**: As customer, submit a rating (`POST /review`) and test a return/refund request (`POST /orders/{id}/return`), then approve/reject as owner.
- [ ] **Gemini AI Insights**: Trigger **Summarize Last 5 Orders** and **AI Insights** in the customer dashboard and confirm Gemini responds cleanly.
- [ ] **Notification Bell**: Check owner reminders bell icon for stalled-order alerts.

---

## Known Limitations

- **Dummy Payments Only**: Payments record `charge` and `refund` ledger entries internally without real gateway integration (no Razorpay/Stripe checkout).
- **Single-Restaurant Cart**: An order belongs to one restaurant; adding items from a second restaurant clears the previous cart.
- **Manual Driver Assignment**: Restaurant owners manually select available delivery partners rather than using an automated dispatch algorithm.
- **No Live GPS or Push Notifications**: Delivery status updates manually in discrete steps, and stale-order alerts surface via the web notification bell instead of native push notifications.
- **No CI/CD GitHub Actions**: Deployment uses native Render and Vercel GitHub integrations instead of custom GitHub Actions workflows.
- **Free-Tier Cold Starts**: Render's free web tier sleeps after inactivity, so the first API request after idle periods may take 30–60 seconds to wake up.

---

## API Endpoint Index (Grouped by Resource)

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

## Project Folder Structure

```text
Campus-Byte/
├── .gitignore
├── README.md
├── render.yaml                  # Render backend blueprint
├── backend/
│   ├── .env.example             # Environment variable template (copy to .env)
│   ├── main.py                  # Root ASGI alias for `uvicorn main:app`
│   ├── requirements.txt         # Runtime Python dependencies for Render
│   ├── requirements-dev.txt     # Local dev & pytest dependencies
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, rate limiting, /, /health
│   │   ├── core/                # Settings, security (Bcrypt & JWT), logging, middleware
│   │   ├── db/                  # SQLAlchemy session management and demo seed data
│   │   ├── models/              # SQLAlchemy ORM models
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── api/
│   │   │   ├── dependencies.py  # JWT auth and RBAC role dependencies
│   │   │   └── routes/          # REST API route modules
│   │   ├── services/            # Business logic, state transitions, AI & reminder jobs
│   │   └── utils/               # Pagination and helper utilities
│   └── tests/                   # Automated pytest integration & RBAC suite
└── frontend/
    ├── build.sh                 # Optional Vercel build script injecting API_BASE_URL
    ├── config.js                # API base URL configuration for local/Render
    ├── dev_server.py            # Local static + SPA dev server
    ├── index.html               # Single-page app entry HTML
    ├── vercel.json              # Vercel SPA routing configuration
    ├── css/
    └── js/
```

---

## Pre-Deployment Checklist

- [x] **Local Testing**: Verified backend pytest suite and local frontend/backend flow end-to-end.
- [x] **Requirements File**: Maintained in `backend/requirements.txt`.
- [x] **Environment Templates**: `backend/.env.example` provides placeholders; secrets live in local untracked `backend/.env`.
- [x] **Health & Starting Endpoints**: `GET /` and `GET /health` return `200 OK` JSON status payloads.
- [x] **Git Ignore**: `.gitignore` excludes `.venv/`, `backend/.env`, `*.db`, `backend/logs/`, and cache directories.
- [x] **Deployment Config**: `render.yaml` + `backend/main.py` for Render; `frontend/vercel.json` + `frontend/build.sh` for Vercel; `CORS_ORIGIN`/`CORS_ORIGINS` supported.
