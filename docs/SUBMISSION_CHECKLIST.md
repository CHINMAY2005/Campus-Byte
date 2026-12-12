# CampusBite Submission & Pre-Review Checklist

Use this checklist to confirm a clean repository, reproducible fresh-laptop setup, and verified deployment before review.

---

## 1. Documentation & Onboarding
- [x] [README.md](../README.md) documents the problem statement, non-goals, full tech stack, folder map, cross-platform setup (`Windows PowerShell` + `macOS/Linux`), environment variables, demo accounts, and known limitations.
- [x] Frontend clearly states **Vanilla JS + HTML/CSS** (zero `npm start` / bundler mismatch).
- [x] [docs/API_REFERENCE.md](./API_REFERENCE.md) documents JWT auth usage, RBAC matrix, state transitions, and Swagger `/docs`.
- [x] [docs/DEMO_GUIDE.md](./DEMO_GUIDE.md) contains a 5-minute demo script plus fallback steps.

## 2. Security & Environment Hygiene
- [x] `.gitignore` excludes `.venv/`, `backend/.env`, `*.db`, `backend/logs/`, `__pycache__/`, and `.pytest_cache/`.
- [x] No real database passwords, `JWT_SECRET` production keys, or `GEMINI_API_KEY` values are committed in Git.
- [x] `backend/.env.example` documents every environment variable clearly without secret values.
- [x] Production `JWT_SECRET` on Render uses a unique random 32+ character value instead of the local development placeholder.

## 3. Local & Automated Verification
- [x] Automated test suite passes cleanly (`python -m pytest backend/tests -v`).
- [x] Health endpoints (`GET /` and `GET /health`) return `200 OK` JSON.
- [x] Swagger UI (`GET /docs`) loads all endpoints cleanly.

## 4. Production Deployment (Supabase + Render + Vercel)
- [ ] **GitHub**: Latest commits pushed to `main` (`git push -u origin main`).
- [ ] **Supabase**: PostgreSQL project active; **Session pooler** URI copied with `?sslmode=require`.
- [ ] **Render**: Web service rooted at `backend`, running `uvicorn main:app --host 0.0.0.0 --port $PORT` (or `app.main:app`), health check `/health`, all env vars set, startup logs clean.
- [ ] **Vercel**: Project rooted at `frontend`, Output Directory `.`, `API_BASE_URL` pointing to Render (via `bash build.sh` or `frontend/config.js`), auto-deploy enabled.
- [ ] **CORS**: `CORS_ORIGIN` (or `CORS_ORIGINS`) on Render includes the exact deployed Vercel `https://...` URL (no trailing slash) and Render redeployed.

## 5. Honest Known Limitations Disclosed
- Dummy `payment_ledger` (`upi` / `wallet` / `cod`) instead of real payment gateway processing.
- Manual delivery partner assignment by restaurant owners (no automated dispatch routing).
- In-memory single-worker rate limiters reset if the Render worker restarts.
- Stale-order reminders surface in the web UI notification bell via periodic polling rather than WebSockets or mobile push notifications.
- Free-tier Render instances sleep during inactivity and may take 30–60 seconds on the first wake-up call.
