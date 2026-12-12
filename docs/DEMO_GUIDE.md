# CampusBite 5-Minute Live Demo Guide

This guide outlines a structured **5-minute product walkthrough** covering the user story, core happy path, role handoffs, AI insights, honest constraints, and contingency prep.

---

## 0. Two-Minute Plain-English Overview

> *"CampusBite is an end-to-end food ordering platform built specifically for a college campus. Students log in, browse campus restaurant menus, pay using a simulated campus ledger, and get AI summaries of what they order most. Behind the scenes, a strict server enforces every rule — so customers can't jump lines, restaurant owners can only modify their own menu and assign drivers, and delivery partners update the delivery step by step until it reaches the hostel."*

**Why this architecture:**
- **Vanilla JS (`frontend/`)**: Keeps the client fast and transparent on Vercel with zero framework build overhead.
- **FastAPI + SQLAlchemy (`backend/`)**: Enforces JWT authentication, role permissions, and order state transitions strictly on the server, backed by **PostgreSQL on Supabase** (and SQLite locally).

---

## 1. Pre-Demo Preparation (2 Minutes Before Presenting)

1. **Wake up Render (if using free tier)**: Visit `/health` on your Render URL 60 seconds early so cold-start sleep does not delay the first login.
2. **Keep Demo Credentials Ready**:
   - Customer (with order history for AI): `customer@campusbite.edu` / `Campus123!`
   - Restaurant Owner (**Spice Junction**): `owner.spice@campusbite.edu` / `Campus123!`
   - Delivery Partner: `driver1@campusbite.edu` / `Campus123!`
3. **Check Footer Indicator**: Confirm the footer displays **API Connected** cleanly with zero CORS errors.

---

## 2. Timed 5-Minute Walkthrough Script

### Minute 0:00 – 0:45 | Problem Statement & Landing Page
- **Show**: Home page (`http://127.0.0.1:3000` or Vercel URL) listing campus restaurants and footer API health indicator.
- **Say**: *"Campus food orders often break down in manual chat groups with unclear order status and forgotten prep queues. CampusBite enforces role-based workflows across customers, kitchen owners, and campus delivery partners backed by FastAPI and PostgreSQL."*

### Minute 0:45 – 2:00 | Customer Happy Path & Dummy Checkout
- **Click**:
  1. Log in as `customer@campusbite.edu` (`Campus123!`).
  2. Open **Spice Junction**, add an available item to the cart drawer, and attempt adding an item from **Midnight Brew Cafe** briefly to demonstrate the single-restaurant cart prompt (cancel or confirm as desired).
  3. Enter hostel delivery address (e.g., `Hostel C-205`), select **UPI**, and click **Place & Pay Order**.
  4. Confirm the order appears with status **`placed`** and payment **`paid`**.
- **Say**: *"Items snap their price at checkout time so future menu price updates never rewrite old receipts, and our dummy payment ledger logs an explicit `charge` entry."*

### Minute 2:00 – 3:15 | Restaurant Owner Dashboard & Driver Assignment
- **Click**:
  1. Log out and sign in as `owner.spice@campusbite.edu` (`Campus123!`).
  2. Open `/dashboard` (note the same `/dashboard` route adapts by role), test the status filter, and click through **`Accept` -> `Preparing` -> `Ready`**.
  3. Point out the notification bell icon displaying stale-order alerts (`admin_reminders`).
  4. Assign **Rohan Verma** (`driver1@campusbite.edu`), moving the order to **`assigned`**.
- **Say**: *"Every state transition is validated server-side — even an admin cannot jump a delivered order backwards to `placed`."*

### Minute 3:15 – 4:00 | Delivery Partner & Post-Delivery Review
- **Click**:
  1. Log out and sign in as `driver1@campusbite.edu` (`Campus123!`).
  2. In `/dashboard`, advance the assigned order **`Out for Delivery`** -> **`Delivered`**.
  3. *(Optional quick switch)* Briefly log back in as the customer and submit a 5-star review on a delivered order.

### Minute 4:00 – 5:00 | Applied Gemini AI & Wrap-Up
- **Click**:
  1. As `customer@campusbite.edu` in `/dashboard`, open **AI Order Insights**.
  2. Run **Summarize Last 5 Orders** (`/ai/summary`) or **AI Insights** (`/ai/insights`) and highlight the returned personalized dish suggestions.
- **Say**: *"Instead of building a separate chatbot or training custom models, CampusBite passes structured customer order history to Gemini (capped at 10 requests/hour/customer) with graceful deterministic fallback if the AI key is absent."*
- **Close with Honest Limitations & Next Steps**: Mention dummy payments vs Razorpay, manual driver assignment vs auto-dispatch, and future roadmap (WebSocket live updates, receipt PDFs, image uploads).

---

## 3. Network / Deployment Fallback Plan

If Wi-Fi or free-tier cloud hosting fails right before a presentation:
1. **Run Locally in Seconds**:
   - Terminal 1: `cd backend && ..\.venv\Scripts\python.exe -m uvicorn main:app --port 8000` (macOS/Linux: `../.venv/bin/python -m uvicorn main:app --port 8000`).
   - Terminal 2: `python frontend/dev_server.py 3000`.
2. **Keep Backup Evidence Ready**: Capture screenshots of:
   - Customer checkout + order confirmation
   - Owner dashboard filters + notification bell
   - Swagger `/docs` schema
   - Gemini AI Order Insights output
