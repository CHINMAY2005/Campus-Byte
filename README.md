# CampusBite — Full-Stack Campus Restaurant Ordering & Delivery Platform

CampusBite is a full-stack capstone application built with **Vanilla JavaScript** (HTML/CSS/ES Modules), **FastAPI** (Pydantic + Uvicorn), **SQLAlchemy**, and **PostgreSQL (Supabase)**, with **Gemini AI** order insights, background stale-order reminders, RBAC, and per-user rate limiting.

---

## Architecture

1. **Frontend (`frontend/`)** — Static Vanilla HTML, CSS, and JavaScript hosted on **Vercel** (free tier).
2. **Backend (`backend/`)** — **FastAPI + Uvicorn** REST API hosted on **Render** (free tier).
3. **Database** — **PostgreSQL on Supabase** (free tier), connected via SQLAlchemy (`psycopg` v3), with automatic SQLite support for local development/testing.
4. **Applied AI** — **Google Gemini** summarizes a customer's past order history (e.g., past 2 months) and recommends campus dishes.

---

## Core Features

- **Role-Based Access Control (RBAC)** across 4 roles (`customer`, `restaurant_owner`, `delivery_partner`, `admin`), enforced strictly on the server via JWT tokens and resource ownership checks.
- **Unified `/dashboard` Route**: One `/dashboard` endpoint and UI serves role-specific KPIs, multi-filters (`status`, `payment_status`, `return_status`, `date_from`, `date_to`, `search`), and `sort` query parameters.
- **Single-Restaurant Cart**: Adding an item from another restaurant prompts and clears the cart (matching Zomato/Swiggy behavior), enforced on both client and server.
- **Strict Order State Machine**: `pending -> placed -> accepted -> preparing -> ready -> assigned -> out_for_delivery -> delivered` (or `cancelled` before delivery). Backward/invalid transitions (such as moving `delivered` back to `placed`) are rejected (`409 Conflict`).
- **Standardized API Responses**: List endpoints return `{ items, page, limit, total, pages }`; error responses return consistent `{ message, details, detail, error }` JSON payloads.
- **Dummy Payment Ledger (`POST /payment`)**: Supports `upi`, `wallet`, and `cod`, recording `charge` and `refund` entries in `payment_ledger`.
- **Reviews & Returns/Refunds**: Post-delivery 1–5 star ratings and return/refund requests approved or rejected by the restaurant owner.
- **Background Reminder Worker**: Periodically scans for orders stalled beyond `ORDER_STALE_THRESHOLD_MINUTES` and creates `admin_reminders` shown in the website's notification bell icon.
- **Server & Client Logging**: Structured rotating server logs (`logs/campusbite.log`) with `X-Request-ID` + client error capture (`localStorage` + `POST /logs/client`).
- **Rate Limiting**: Sliding-window per-user/IP rate limiter (`5` API calls per `1` second by default).

---

## Local Development Setup

### 1. Backend (FastAPI)

```powershell
# From repository root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt

# Optional: copy env template
copy backend\.env.example backend\.env

# Start FastAPI server (runs on http://127.0.0.1:8000)
cd backend
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### 2. Frontend (Vanilla JS)

In a second terminal from the repository root:

```powershell
python frontend\dev_server.py 3000
```

Open `http://127.0.0.1:3000` in your browser (supports direct refreshes on `/dashboard`, `/login`, and `/restaurants/...`, matching `frontend/vercel.json`).

### 3. Demo Accounts (Seeded Automatically when `SEED_DEMO_DATA=true`)

Password for all demo accounts: `Campus123!`

| Role | Email | Notes |
| --- | --- | --- |
| Customer | `customer@campusbite.edu` | Has 2 historical delivered orders for Gemini Insights |
| Restaurant Owner | `owner.spice@campusbite.edu` | Manages **Spice Junction** (includes a sample stale-order reminder) |
| Restaurant Owner | `owner.brew@campusbite.edu` | Manages **Midnight Brew Cafe** |
| Delivery Partner | `driver1@campusbite.edu` | Rohan Verma |
| Admin | `admin@campusbite.edu` | Full platform oversight |

---

## API Endpoint Index (Grouped by Resource)

| Resource | Endpoints |
| --- | --- |
| **Auth** | `POST /auth/register` (`/auth/signup`), `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/change-password` |
| **Users** | `GET /users/me` (`/user/me`), `PATCH /users/me`, `GET /users` (Admin), `GET /users/{id}`, `PATCH /users/{id}` (Admin), `DELETE /users/{id}` (Admin) |
| **Restaurants** | `GET /restaurants`, `GET /restaurants/{id}`, `POST /restaurants` (Admin), `PATCH /restaurants/{id}`, `DELETE /restaurants/{id}` (Admin) |
| **Menu** | `GET /restaurants/{id}/menu`, `GET /menu/items/{id}`, `POST /restaurants/{id}/menu/items`, `PATCH / PUT /menu/items/{id}`, `DELETE /menu/items/{id}` |
| **Orders & Payments** | `POST /orders`, `GET /orders`, `GET /orders/{id}`, `GET /orders/{id}/status`, `PATCH /orders/{id}`, `DELETE /orders/{id}`, `PATCH /orders/{id}/status`, `POST /payment`, `GET /payments`, `POST /orders/{id}/return`, `PATCH /orders/{id}/return` |
| **Deliveries** | `GET /deliveries/availability`, `POST /deliveries/assign`, `GET /deliveries/{id}`, `GET /deliveries/{id}/status`, `PATCH /deliveries/{id}/status` |
| **Reviews & AI** | `POST /review`, `POST /orders/{id}/review`, `GET /restaurants/{id}/reviews`, `POST /ai/summary`, `POST /ai/insights`, `GET /ai/recommendations`, `POST /ai/chat`, `POST /ai/predictions/demand`, `POST /insights` |
| **Dashboard & Ops** | `GET /dashboard`, `GET /reminders`, `PATCH /reminders/{id}/read`, `POST /reminders/check`, `POST /logs/client`, `GET /health` |

---

## Project Folder Structure

```text
Campus-Byte/
├── .gitignore
├── README.md
├── render.yaml                  # Render backend blueprint
├── backend/
│   ├── .env.example             # Environment variable template (copy to .env)
│   ├── requirements.txt         # Python dependencies
│   ├── app/
│   │   ├── main.py              # FastAPI entry point, CORS, rate limiting, /, /health
│   │   ├── core/                # Settings, security (Bcrypt & JWT), middleware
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
    ├── config.js                # API base URL configuration for local/Render
    ├── dev_server.py            # Local static + SPA dev server
    └── vercel.json              # Vercel SPA routing configuration
```

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

---

## Pre-Deployment Checklist

- [x] **Local Testing**: Verified backend pytest suite and local frontend/backend flow end-to-end.
- [x] **Requirements File**: Maintained in `backend/requirements.txt`.
- [x] **Environment Templates**: `backend/.env.example` provides placeholders; secrets live in local untracked `backend/.env`.
- [x] **Health & Starting Endpoints**: `GET /` and `GET /health` return `200 OK` JSON status payloads.
- [x] **Git Ignore**: `.gitignore` excludes `.venv/`, `backend/.env`, `*.db`, `backend/logs/`, and cache directories.
- [x] **Repository Commits**: Source code committed cleanly without secrets or virtual environments.

---

## Free Deployment Guide (Supabase + Render + Vercel)

1. **Supabase (PostgreSQL)**:
   - Create a free project on Supabase.
   - Copy the Connection String (Transaction or Session pooler URI) and append `?sslmode=require`.
2. **Render (FastAPI Backend)**:
   - Create a Web Service pointing to `backend/` (or use `render.yaml`).
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
   - Set environment variables: `DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS` (your Vercel URL), `GEMINI_API_KEY`, `GEMINI_MODEL`, `AI_REQUEST_PER_HOUR`.
3. **Vercel (Vanilla JS Frontend)**:
   - Update `RENDER_API_URL` in `frontend/config.js` to your Render backend URL.
   - Deploy the `frontend/` directory to Vercel (`frontend/vercel.json` handles SPA rewrites for `/dashboard`).
