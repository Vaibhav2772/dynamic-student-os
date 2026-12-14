# Dynamic Student OS — Local-First College Web Application

A local-first, zero-mandatory-cloud-cost operating system built for college students. Every deterministic calculation (syllabus progress %, exact `Decimal` attendance safe-skip math, SGPA, day-weight scheduling, Haversine distance, academic clash checks, and net IOU balances) executes in pure Python/SQL, while **Agno + Gemini** handles unstructured multimodal parsing and natural-language actions, and **River + scikit-learn** adapts daily study habits online.

---

## Architecture Highlights

- **Local-First Persistence (`./local_data/`, gitignored & auto-created on startup):**
  - `./local_data/student_os.db` — SQLite 3 (WAL mode + FK enforcement) managed via SQLAlchemy 2.0 (swappable to PostgreSQL/Supabase via `DATABASE_URL`).
  - `./local_data/agno_sessions.db` — Agno `SqliteDb` session & memory store.
  - `./local_data/vault/<subject_slug>/<unit_slug>/` — Local study materials served via path-jailed FastAPI `FileResponse` (`Path.resolve().is_relative_to(VAULT_ROOT)`).
  - `./local_data/ml_models/` — Thread-locked, atomically persisted (`os.replace`) `scikit-learn` cold-start baselines & `river` online pipelines (`.joblib`).
  - `./local_data/exports/` — Exported timetable/syllabus JSON templates and Pillow-rendered PNG IOU receipt cards.
- **Editorial Minimalist Next.js App Router Frontend (`/frontend`):**
  - Warm `#F5F0E8` / `#FAF7F2` canvas, `#1F1D1A` charcoal typography, `#B23A2E` brick-red primary accents, muted sage/amber/crimson status badges, and dark-mode toggle.
  - Offline PWA manifest (`public/manifest.json`), production-only service worker (`public/sw.js` — skipped in `next dev` to keep HMR clean), and Dexie IndexedDB caching for the weekly timetable & offline IOU outbox sync.

---

## Feature Modules (Phases 1–5 Complete)

1. **Smart Timetable, Elective Engine & Notice Quick-Drop:** Master department timetable CRUD, elective/lab-batch filtering, Dynamic Wake-Up calculator with Sleep Anchor Cap, Agno multimodal PDF/image timetable importer, and Notice Quick-Drop override parser with 1-click confirmation.
2. **Load-Aware Adaptive Routine & Monthly Task Allocator:** Deterministic Day-Weight engine (`Free` / `Light` / `Moderate` / `Heavy`), locked classes & mess/meal windows, `45–135 min` campus gap micro-tasking, Heavy-day recovery protection, Light/Free deep-work slicing, and an Agno Natural-Language Rescheduler backed by deterministic tools (`get_day_schedule`, `move_task_block`, `rebalance_week`).
3. **Academic Calendar, Exam Crunch Mode & External Sync:** Exam/holiday/viva manager, Assignment & Lab Submission Urgency Tracker, 14-day Exam Crunch Mode detector + 1-click PYQ sprint task synthesis, Google Calendar OAuth2 `"Student OS"` sub-calendar sync, and 4 importable n8n workflows under `./n8n_workflows/`.
4. **Subject Hub, Local Material Vault, Attendance & SGPA:** Hierarchical Subject → Unit → PYQ-weighted Topic checklist with real-time completion %, topic-mapped lecture links, drag-and-drop vault uploader with inline PDF/Markdown/Image previewer, exact `Decimal` Safe-Skip & Recovery tracker (with `threshold >= 100` guard & SQLite `slot_id IS NULL` partial unique index), and interactive SGPA / "What Do I Need?" end-sem calculator.
5. **Hybrid Classical + Online ML Engine & Passive Focus Timer:** Global top-bar Focus/Pomodoro timer feeding 120-day pre-trained + online `river` models:
   - **Model A:** "Beat the AI" Daily & Holiday Study Hours Predictor + Win Streak Card.
   - **Model B:** Personal Time-Estimation Corrector (`OneHotEncoder` + cyclical hour, `[0.3, 3.0]` ratio clipping).
   - **Model C:** Non-Monotonic Peak Focus Classifier (`7 × 24` Recharts heatmap & scheduler slot ranker).
   - **Model D:** Adaptive Block-Size Optimizer & Syllabus Slippage Risk.
6. **Hostel IOU & Split Ledger (Single-Player First):** Global floating `+ Quick Log IOU` drawer (with Dexie offline queue), contact-aware Agno NL/receipt split parser, exact `Decimal` net balances, non-double-counted `offset` settlements, greedy min-cash-flow Debt Simplifier (`POST /api/ledger/simplify`), monthly recurring hostel bills, one-tap UPI deep link + scannable QR code, and copyable text + downloadable PNG Receipt Cards.
7. **Domain & Location-Aware Hackathon Radar:** Authenticated n8n ingest (`POST /api/hackathons/ingest`), Agno URL/text parser, 7 seeded sample hackathons, 3-layer filtering (Gemini embeddings with local TF-IDF cosine fallback + Haversine campus distance + complete `Green` / `Yellow` / `Red` academic clash partition), 48-hour registration deadline alerts, `"I'm In"` routine prep + GCal sync, and `"Not Relevant"` negative theme down-ranking.

---

## Quick Start (Local Development)

### Prerequisites
- Python 3.12+ with [`uv`](https://docs.astral.sh/uv/)
- Node.js 20+ & `npm`

### 1. Environment Setup
Copy `.env.example` to `.env` in the repository root and configure your `GOOGLE_API_KEY` (all deterministic features remain 100% functional even without an API key):
```powershell
copy .env.example .env
```

### 2. Run Backend (FastAPI on `http://127.0.0.1:8000`)
```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. Run Frontend (Next.js on `http://localhost:3000`)
Open a second terminal:
```powershell
cd frontend
npm install
npm run dev
```

Visit `http://localhost:3000` and click **1-Click Seed CSE Demo Semester** on the onboarding banner to populate a complete Computer Science semester immediately.

---

## Optional Integrations

### Google Calendar OAuth2 (`"Student OS"` Sub-Calendar)
1. Create an OAuth 2.0 Web/Desktop Client ID in Google Cloud Console with redirect URI `http://localhost:8000/api/integrations/google-calendar/callback`.
2. Save the downloaded credentials file to `./local_data/google_client_secret.json`.
3. Open **Exams & Calendar** (`/calendar`) and click **Connect Google Calendar (OAuth2)**.

### n8n Workflows (`./n8n_workflows/`)
Import any of the four ready-to-use JSON workflows directly into n8n:
1. `01_gcal_escalating_exam_reminders.json` — 14d / 7d / 48h escalating exam reminders + GCal sync
2. `02_morning_routine_beat_ai_digest.json` — Daily morning routine + Beat-the-AI challenge digest
3. `03_weekly_hostel_iou_summary.json` — Weekly Sunday Hostel IOU settlement summary
4. `04_daily_hackathon_radar_pipeline.json` — Daily Hackathon Radar polling & `/api/hackathons/ingest` push

Set matching webhook URLs in `.env` (`N8N_WEBHOOK_*`) and `N8N_INGEST_API_KEY` for inbound `X-API-Key` authentication.

---

## Verification Commands

```powershell
# Backend full Phases 1–5 pytest suite
cd backend
uv run pytest -v

# Optional live Gemini API test (requires GOOGLE_API_KEY)
$env:RUN_LIVE_LLM_TESTS="1"; uv run pytest tests/test_phase3.py -m live -v

# Frontend TypeScript check & production build
cd frontend
npm run typecheck
npm run build
```

---

## Migrating to PostgreSQL / Supabase Later
All 19 normalized tables use standard SQLAlchemy 2.0 ORM types (including dual `sqlite_where` + `postgresql_where` partial unique index definitions). To migrate off local SQLite, update `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/postgres` in `.env` without modifying business logic.
