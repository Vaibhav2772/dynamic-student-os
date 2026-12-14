# Dynamic Student OS — Architecture & Execution Plan

> **Architecture Stance:** Local-First, Zero Mandatory Cloud Cost, Strict Deterministic-vs-AI Separation, Incremental Online ML, and Phased Test-Gated Delivery.

---

## 1. Core Architectural Principles

1. **Strict Deterministic / AI Separation:**
   - **Deterministic Python + SQL Layer (`/backend/app/services`):** Owns 100% of mathematical and invariant calculations—syllabus completion percentages, attendance percentage & safe-skip/recovery counts, SGPA & required end-sem marks, day-weight classification, class/meal/sleep interval non-overlap, Dynamic Wake-Up times, Hostel IOU net balances & min-cash-flow debt simplification, Haversine distance, and Hackathon academic clash classification.
   - **Agno AI Agent Layer (`/backend/app/agents`):** Strictly scoped to unstructured parsing (timetable PDFs/images, pasted WhatsApp/email notices, natural-language or receipt IOU splits, hackathon URLs) and tool-mediated natural-language schedule adjustments. Every agent output is validated through a Pydantic v2 `output_schema` and requires deterministic validation or explicit user confirmation before mutating core records. If `GOOGLE_API_KEY` is missing or offline, all deterministic features remain 100% operational and AI routes return structured, non-crashing fallback responses.
2. **Local-First Storage Boundary (`./local_data/`) & Git Safety:**
   - `.gitignore` is initialized first in the repository root—explicitly excluding `.env`, `.env.*` (except `.env.example`), OAuth token files, and `./local_data/`—before seeding local `.env` secrets.
   - `./local_data/` is auto-created on FastAPI startup.
   - Primary database runs on **SQLite with WAL mode and foreign keys enabled** (`sqlite:///./local_data/student_os.db`) behind SQLAlchemy 2.0 `Mapped` models and repository services—allowing future drop-in migration to PostgreSQL/Supabase simply by swapping `DATABASE_URL`.
   - Local Study Vault serves uploaded materials via `FileResponse` guarded by strict `Path.resolve().is_relative_to(VAULT_ROOT)` containment checks to prevent path traversal.
3. **Editorial Minimalist UX + Offline-Capable PWA:**
   - Warm editorial palette (`#F5F0E8` / `#FAF7F2` surfaces, `#1F1D1A` charcoal typography, `#B23A2E` brick-red primary accent, muted sage/amber/crimson semantic badges) with a clean dark-mode toggle.
   - IndexedDB (`Dexie`) caches the active week's timetable/routine and queues offline IOU entries (`client_offline_id` idempotency key) for automatic background sync upon reconnection.
   - **Dev SW Guard:** `sw.js` service worker registration is strictly restricted to production builds (`process.env.NODE_ENV === "production"`) so local `next dev` hot-module reload stays clean and uncached.

---

## 2. Monorepo Folder Structure

```text
dynamic_student_os/
├── ARCHITECTURE_PLAN.md
├── README.md                              # Complete setup & architecture docs (finalized in Phase 5)
├── .env                                   # Local secrets (gitignored; seeded from pyq_solver_service)
├── .env.example                           # Documented template for all environment variables
├── .gitignore
│
├── local_data/                            # Gitignored, auto-initialized on backend startup
│   ├── student_os.db                      # Primary SQLite 3 database (WAL mode)
│   ├── agno_sessions.db                   # Agno SqliteDb agent memory & conversation sessions
│   ├── vault/                             # Local study material files: <subject_slug>/<unit_slug>/<file>
│   ├── ml_models/                         # Persisted baseline & River online pipelines (.joblib + metadata.json)
│   └── exports/                           # Timetable/syllabus JSON exports & generated IOU receipt PNGs/cards
│
├── n8n_workflows/                         # Ready-to-import n8n workflow JSON templates (Phase 2)
│   ├── 01_gcal_escalating_exam_reminders.json
│   ├── 02_morning_routine_beat_ai_digest.json
│   ├── 03_weekly_hostel_iou_summary.json
│   └── 04_daily_hackathon_radar_pipeline.json
│
├── backend/                               # Python 3.12 (managed via uv) + FastAPI + SQLAlchemy 2.0
│   ├── pyproject.toml
│   ├── .python-version                    # 3.12
│   ├── app/
│   │   ├── main.py                        # FastAPI app factory, CORS, lifespan init, health checks
│   │   ├── config.py                      # pydantic-settings loading root .env
│   │   ├── database.py                    # SQLAlchemy 2.0 Engine, WAL pragma hook, SessionLocal, Base
│   │   ├── models/                        # Normalized SQLAlchemy 2.0 ORM tables
│   │   │   ├── __init__.py
│   │   │   ├── profile.py                 # user_profile
│   │   │   ├── timetable.py               # subjects, timetable_slots, schedule_overrides
│   │   │   ├── routine.py                 # monthly_tasks, daily_schedule_blocks, academic_events
│   │   │   ├── subject_hub.py             # syllabus_units, syllabus_topics, lecture_links, study_materials, attendance_logs
│   │   │   ├── ml_logs.py                 # study_sessions, daily_habit_summaries
│   │   │   ├── ledger.py                  # ledger_contacts, iou_entries, settlements
│   │   │   └── hackathon.py               # hackathons
│   │   ├── schemas/                       # Pydantic v2 DTOs & Agno output_schema definitions
│   │   │   ├── profile.py
│   │   │   ├── timetable.py
│   │   │   ├── routine.py
│   │   │   ├── subject_hub.py
│   │   │   ├── agents.py                  # TimetableParseProposal, NoticeOverrideProposal, SplitProposal, HackathonExtractProposal
│   │   │   ├── ml.py
│   │   │   ├── ledger.py
│   │   │   └── hackathon.py
│   │   ├── services/                      # Pure deterministic domain logic (zero LLM dependency)
│   │   │   ├── seed_demo_service.py       # 1-click realistic CS semester demo seeder + JSON template import/export
│   │   │   ├── timetable_service.py       # Elective/batch slot filtering, schedule overrides, conflict check
│   │   │   ├── wakeup_service.py          # Dynamic Wake-Up & Sleep Anchor Cap calculator
│   │   │   ├── scheduler_service.py       # Day-weight engine, gap micro-tasking, adaptive block allocator
│   │   │   ├── calendar_crunch_service.py # 14-day Exam Crunch readiness & task reprioritization
│   │   │   ├── subject_vault_service.py   # Weighted syllabus %, lecture links, path-jailed local vault I/O
│   │   │   ├── attendance_sgpa_service.py # Safe-skip / recovery math, SGPA & required end-sem marks
│   │   │   ├── ledger_service.py          # Net balances, settlements, recurring bills, greedy debt simplification, UPI URI
│   │   │   └── hackathon_service.py       # 3-layer filter (Embedding/TF-IDF cosine + Haversine + Academic Clash)
│   │   ├── agents/                        # Agno AI Agent layer (Phase 3 & Phase 5 URL parser)
│   │   │   ├── base.py                    # Agno Gemini model factory, SqliteDb setup, graceful key guard
│   │   │   ├── timetable_parser_agent.py  # Multimodal PDF/image/text master timetable parser
│   │   │   ├── notice_override_agent.py   # WhatsApp/email/screenshot circular -> ScheduleOverride proposals
│   │   │   ├── rescheduler_agent.py       # Tool-calling NL routine assistant
│   │   │   ├── iou_parser_agent.py        # NL & receipt image -> SplitProposal
│   │   │   └── hackathon_parser_agent.py  # Event URL/text -> HackathonExtractProposal
│   │   ├── ml/                            # Classical & Online ML Engine (Phase 4)
│   │   │   ├── seed_synthetic.py          # 120-day synthetic study log simulator & Day-1 baseline trainer
│   │   │   ├── features.py                # Deterministic feature builders for Models A, B, C, D
│   │   │   └── engine.py                  # River pipelines (predict_one / predict_proba_one / learn_one) + joblib persistence
│   │   ├── integrations/                  # External sync & webhooks (Phase 2 & Phase 5)
│   │   │   ├── google_calendar.py         # OAuth2 flow & "Student OS" sub-calendar event upsert/delete
│   │   │   ├── n8n_client.py              # Outbound webhook client (no-op fallback) + inbound API key guard
│   │   │   └── embeddings.py              # Gemini text embeddings with automatic scikit-learn TF-IDF cosine fallback
│   │   └── routers/                       # FastAPI modular API routers under /api/*
│   │       ├── profile.py
│   │       ├── timetable.py
│   │       ├── routine.py
│   │       ├── calendar.py
│   │       ├── subjects.py
│   │       ├── vault.py
│   │       ├── attendance.py
│   │       ├── agents.py
│   │       ├── ml.py
│   │       ├── ledger.py
│   │       ├── hackathons.py
│   │       └── integrations.py
│   └── tests/                             # Automated phase verification test suites
│       ├── conftest.py
│       ├── test_phase1.py
│       ├── test_phase2.py
│       ├── test_phase3.py
│       ├── test_phase4.py
│       └── test_phase5.py
│
└── frontend/                              # Next.js (App Router) + TypeScript + Tailwind CSS
    ├── package.json
    ├── tsconfig.json
    ├── next.config.ts
    ├── public/
    │   ├── manifest.json                  # PWA Web App Manifest
    │   └── sw.js                          # Offline shell & asset caching service worker
    └── src/
        ├── app/
        │   ├── layout.tsx                 # Editorial theme shell, collapsible sidebar, topbar Focus Timer, global "+ Quick Log IOU" drawer
        │   ├── page.tsx                   # Modular Dashboard (toggleable widget grid + onboarding wizard)
        │   ├── timetable/page.tsx         # Weekly grid, elective filter, Notice Quick-Drop, NL Rescheduler bar
        │   ├── subjects/page.tsx          # Subject overview cards, Attendance Safe-Skip widget, SGPA Calculator
        │   ├── subjects/[id]/page.tsx     # Hierarchical Unit/Topic PYQ checklist, Lecture Links, Local Vault uploader & inline PDF/MD/Image previewer
        │   ├── calendar/page.tsx          # Exams, Holidays, Assignment Urgency Tracker, Exam Crunch Mode & GCal sync
        │   ├── ml-insights/page.tsx       # Beat the AI card & history, Peak Focus Heatmap, Time-Estimation & Slippage analytics (Recharts)
        │   ├── ledger/page.tsx            # Per-friend net balances, group splits, Debt Simplifier, UPI QR modal, PNG/text Receipt Card exporter
        │   ├── hackathons/page.tsx        # 3-layer scored Hackathon Radar cards, clash badges, "I'm In" & "Not Relevant" actions
        │   └── settings/page.tsx          # Profile, chronotype, meal windows, campus coordinates, module visibility toggles, JSON export/import
        ├── components/                    # Modular UI & domain feature components
        └── lib/
            ├── api.ts                     # Typed API client with offline detection
            ├── offline-db.ts              # Dexie IndexedDB store (cached timetable + offline IOU outbox sync)
            ├── receipt-card.ts            # HTML5 Canvas shareable PNG + text receipt card generator
            └── types.ts                   # Shared TypeScript interfaces mirroring Pydantic v2 schemas
```

---

## 3. Database Schema Design (SQLAlchemy 2.0)

All tables use standard SQL types (`Integer`, `String`, `Float`, `Boolean`, `Date`, `Time`, `DateTime`, `Text`, `JSON`, `ForeignKey`) with zero SQLite-only lock-in so `DATABASE_URL` can point to PostgreSQL/Supabase later without altering service code.

### 3.1 Profile & Preferences
- **`user_profile`**
  - `id` (PK), `full_name` (str), `college_name` (str), `college_email` (str, nullable), `semester` (str)
  - `wake_up_prep_buffer_mins` (int, default `45`), `sleep_anchor_cap_time` (Time, nullable, default `09:00`)
  - `chronotype` (str: `morning` | `afternoon` | `night`, default `morning`)
  - `attendance_threshold` (float, default `75.0`), `enrolled_lab_batch` (str, nullable, e.g. `"B1"`)
  - `mess_meal_windows` (JSON: `[{"meal": "breakfast", "start": "08:00", "end": "08:45"}, ...]`)
  - `hackathon_domains` (JSON list of strings, e.g. `["AI/ML", "Systems", "FinTech"]`)
  - `negative_theme_weights` (JSON dict mapping ignored themes -> cumulative down-rank weight)
  - `campus_city` (str), `campus_lat` (float, nullable), `campus_lng` (float, nullable), `offline_travel_radius_km` (float, default `50.0`)
  - `enabled_dashboard_modules` (JSON dict toggling `timeline`, `beat_ai`, `attendance`, `exams`, `ledger`, `hackathons`)
  - `google_calendar_id` (str, nullable), `onboarding_completed` (bool, default `False`), `updated_at` (DateTime)

### 3.2 Timetable & Overrides
- **`subjects`**
  - `id` (PK), `code` (str, unique), `name` (str), `slug` (str, unique), `credits` (float)
  - `is_elective` (bool, default `False`), `is_enrolled` (bool, default `True`), `lab_batch` (str, nullable)
  - `difficulty` (int `1..5`, default `3`), `target_grade` (str, default `"A"`), `target_grade_points` (float, default `9.0`)
  - `internal_marks` (float, default `0.0`), `internal_max_marks` (float, default `40.0`), `end_sem_max_marks` (float, default `60.0`)
  - `crunch_mode_active` (bool, default `False`)
- **`timetable_slots`**
  - `id` (PK), `subject_id` (FK -> `subjects.id`), `day_of_week` (int `0=Mon..6=Sun`)
  - `start_time` (Time), `end_time` (Time), `slot_type` (`lecture` | `lab` | `tutorial`)
  - `room` (str, nullable), `batch_filter` (str, nullable)
- **`schedule_overrides`**
  - `id` (PK), `override_date` (Date, indexed), `slot_id` (FK -> `timetable_slots.id`, nullable), `subject_id` (FK -> `subjects.id`, nullable)
  - `action` (`cancel` | `reschedule` | `holiday` | `room_change`)
  - `details` (JSON: `new_start_time`, `new_end_time`, `new_room`, `replacement_subject_id`, `title`)
  - `source_notice_text` (Text, nullable), `is_confirmed` (bool, default `True`), `created_at` (DateTime)

### 3.3 Tasks, Routine & Academic Calendar
- **`monthly_tasks`**
  - `id` (PK), `title` (str), `subject_id` (FK -> `subjects.id`, nullable), `unit_id` (FK -> `syllabus_units.id`, nullable)
  - `estimated_hours` (float), `deadline` (Date, indexed)
  - `cognitive_load` (`heavy` | `medium` | `light`), `task_type` (`assignment` | `lab` | `revision` | `pyq_practice` | `micro` | `project`)
  - `status` (`todo` | `in_progress` | `done`), `completed_hours` (float, default `0.0`), `created_at` (DateTime)
- **`daily_schedule_blocks`**
  - `id` (PK), `schedule_date` (Date, indexed), `start_time` (Time), `end_time` (Time)
  - `block_type` (`class` | `meal` | `study` | `task` | `recovery` | `hackathon_prep`)
  - `title` (str), `task_id` (FK -> `monthly_tasks.id`, nullable), `subject_id` (FK -> `subjects.id`, nullable), `hackathon_id` (FK -> `hackathons.id`, nullable)
  - `status` (`planned` | `completed` | `skipped` | `moved`), `notes` (str, nullable)
- **`academic_events`**
  - `id` (PK), `title` (str), `event_type` (`exam` | `holiday` | `practical` | `assignment` | `viva`)
  - `subject_id` (FK -> `subjects.id`, nullable), `event_date` (Date, indexed), `end_date` (Date, nullable)
  - `start_time` (Time, nullable), `end_time` (Time, nullable)
  - `is_completed` (bool, default `False`), `google_calendar_event_id` (str, nullable)
  - `reminder_state` (JSON: `{"14d_sent": false, "7d_sent": false, "48h_sent": false}`), `description` (Text, nullable)

### 3.4 Subject Hub, Local Vault & Attendance
- **`syllabus_units`**
  - `id` (PK), `subject_id` (FK -> `subjects.id`), `unit_number` (int), `slug` (str), `title` (str), `order_index` (int)
- **`syllabus_topics`**
  - `id` (PK), `unit_id` (FK -> `syllabus_units.id`), `title` (str), `is_completed` (bool, default `False`)
  - `exam_weight` (`high_pyq` | `medium` | `low`, default `medium`), `estimated_mins` (int, default `45`), `order_index` (int)
- **`lecture_links`**
  - `id` (PK), `subject_id` (FK -> `subjects.id`), `unit_id` (FK -> `syllabus_units.id`, nullable), `topic_id` (FK -> `syllabus_topics.id`, nullable)
  - `title` (str), `url` (str), `platform` (str), `notes` (Text, nullable)
- **`study_materials`**
  - `id` (PK), `subject_id` (FK -> `subjects.id`), `unit_id` (FK -> `syllabus_units.id`)
  - `filename` (str), `relative_local_path` (str, unique), `file_type` (str: `pdf` | `markdown` | `image` | `slides` | `other`)
  - `file_size_bytes` (int), `tags` (JSON list), `uploaded_at` (DateTime)
- **`attendance_logs`**
  - `id` (PK), `subject_id` (FK -> `subjects.id`, indexed), `class_date` (Date, indexed), `slot_id` (FK -> `timetable_slots.id`, nullable)
  - `status` (`attended` | `missed` | `cancelled`), unique constraint `(subject_id, class_date, slot_id)` **plus** a partial unique index on `(subject_id, class_date) WHERE slot_id IS NULL` (`sqlite_where` & `postgresql_where`) and explicit service-layer `slot_id IS NULL` upsert lookup so ad-hoc/extra classes cannot duplicate in SQLite.

### 3.5 ML Study Logs & Predictions
- **`study_sessions`**
  - `id` (PK), `subject_id` (FK -> `subjects.id`, nullable), `task_id` (FK -> `monthly_tasks.id`, nullable)
  - `task_type` (str), `started_at` (DateTime, indexed), `ended_at` (DateTime)
  - `planned_mins` (float), `actual_mins` (float), `completed_without_early_exit` (bool)
  - `hour_of_day` (int `0..23`), `day_type` (str: `free` | `light` | `moderate` | `heavy`), `is_synthetic` (bool, default `False`)
- **`daily_habit_summaries`**
  - `id` (PK), `summary_date` (Date, unique), `day_type` (str)
  - `scheduled_class_hours` (float), `total_study_hours` (float), `predicted_study_hours` (float)
  - `beat_ai_won` (bool, nullable), `wake_up_time` (Time, nullable), `days_to_nearest_exam` (int)

### 3.6 Hostel IOU & Split Ledger
- **`ledger_contacts`**
  - `id` (PK), `name` (str, unique), `nickname` (str, nullable), `upi_id` (str, nullable), `phone_optional` (str, nullable)
- **`iou_entries`**
  - `id` (PK), `contact_id` (FK -> `ledger_contacts.id`, indexed), `amount_inr` (float)
  - `direction` (`i_owe` | `they_owe`), `category` (str), `note` (str, nullable), `entry_date` (Date, indexed)
  - `group_split_id` (str, nullable, indexed), `is_recurring` (bool, default `False`), `recurrence_day` (int `1..28`, nullable)
  - `last_generated_month` (str `"YYYY-MM"`, nullable), `client_offline_id` (str, unique, nullable — prevents duplicate offline syncs)
- **`settlements`**
  - `id` (PK), `contact_id` (FK -> `ledger_contacts.id`, indexed), `amount_inr` (float)
  - `direction` (`i_paid` | `they_paid`), `settlement_date` (Date, indexed), `method` (`upi` | `cash` | `offset`), `note` (str, nullable)

### 3.7 Hackathon Radar
- **`hackathons`**
  - `id` (PK), `external_id` (str, unique), `title` (str), `source_platform` (str), `url` (str)
  - `description` (Text), `themes` (JSON list), `mode` (`online` | `offline` | `hybrid`)
  - `city` (str, nullable), `lat` (float, nullable), `lng` (float, nullable), `distance_km` (float, nullable)
  - `registration_deadline` (DateTime, nullable), `start_date` (Date, indexed), `end_date` (Date)
  - `domain_match_score` (float, default `0.0`), `clash_status` (`green` | `yellow` | `red`), `clash_details` (Text, nullable)
  - `user_status` (`new` | `interested` | `registered` | `ignored`, default `new`), `google_calendar_event_id` (str, nullable)

---

## 4. Deterministic Domain Calculations (`/backend/app/services`)

1. **Effective Daily Timetable & Dynamic Wake-Up (`wakeup_service.py`):**
   - Filter `timetable_slots` for `day_of_week` where `subject.is_enrolled == True` and (`slot.batch_filter is None` or `slot.batch_filter == profile.enrolled_lab_batch`).
   - Overlay confirmed `schedule_overrides` for `target_date` (`holiday` clears classes; `cancel` drops slot; `reschedule` mutates start/end times; `room_change` updates room).
   - If active classes exist: `raw_wake = min(slot.start_time) - prep_buffer_mins`; apply `recommended_wake = min(raw_wake, sleep_anchor_cap_time)` when `sleep_anchor_cap_time` is configured. On zero-class days, default to `sleep_anchor_cap_time` (e.g. `09:00`).
2. **Day-Weight Scoring & Auto-Scheduler (`scheduler_service.py`):**
   - Total scheduled class/lab hours $H$:
     - $H = 0$ or Holiday override $\rightarrow$ `Free`
     - $0 < H < 2.5$ $\rightarrow$ `Light`
     - $2.5 \le H \le 4.5$ $\rightarrow$ `Moderate`
     - $H > 4.5$ $\rightarrow$ `Heavy`
   - Lock intervals in priority order: (1) sleep window, (2) active classes/labs, (3) configured `mess_meal_windows`.
   - Identify free campus gaps ($60\text{–}120\text{ mins}$ between classes) $\rightarrow$ schedule `light` micro-tasks (`micro`, flashcards, lecture notes).
   - On `Heavy` days: limit evening allocation to at most 1 low-friction block and explicitly insert `recovery` blocks.
   - On `Light`/`Free` days: allocate 2–3 deep-work blocks sliced from pending `monthly_tasks` (and high-PYQ topics if Exam Crunch Mode is active), scored by deadline urgency $\times$ Crunch multiplier, placed into time slots ranked by chronotype + ML Model C Peak Focus probability, with durations adjusted by ML Model B Time-Estimation ratio and ML Model D optimal block length.
3. **Syllabus Completion %, Attendance Safe-Skip & SGPA (`subject_vault_service.py`, `attendance_sgpa_service.py`):**
   - **Syllabus %:** Both unweighted ($\frac{\text{completed topics}}{\text{total topics}} \times 100$) and exam-weighted completion (weights: `high_pyq = 3.0`, `medium = 2.0`, `low = 1.0`).
   - **Attendance Math (`decimal.Decimal` Precision & Threshold Guard):** Excluding `cancelled` logs, let $A = \text{attended}$, $N = \text{attended} + \text{missed}$, and compute using exact `decimal.Decimal` arithmetic (never raw IEEE-754 floats) to avoid `floor`/`ceil` off-by-one boundary bugs. Let $T = \text{Decimal(str(threshold\_pct))} / \text{Decimal("100")}$ (default $0.75$, validated to $(0, 100]$):
     - Current $\% = \frac{A}{N} \times 100$ (or $100\%$ if $N = 0$).
     - **Guard for `attendance_threshold >= 100` ($T \ge 1$):** `safe_skips = 0`. If $A == N$, `recovery_needed = 0`; if $A < N$ ($1 - T = 0$, so $100\%$ cannot be recovered once a class is missed), avoid division by zero and return `recovery_needed = None` with `can_recover = False`.
     - Otherwise ($0 < T < 1$):
       - If $A \ge T \cdot N$: $\text{safe\_skips} = \lfloor \frac{A - T \cdot N}{T} \rfloor$, $\text{recovery\_needed} = 0$.
       - If $A < T \cdot N$: $\text{safe\_skips} = 0$, $\text{recovery\_needed} = \lceil \frac{T \cdot N - A}{1 - T} \rceil$.
   - **SGPA & "What Do I Need?":** Standard 10-point grade thresholds (`O/A+: 90->10`, `A: 80->9`, `B+: 70->8`, `B: 60->7`, `C: 50->6`, `P: 40->5`). Given `internal_marks` out of `internal_max_marks` and `end_sem_max_marks`, required end-sem score for target cutoff $M_{\text{target}}$ is $\max(0, M_{\text{target}} - \text{internal\_marks})$ (flagged as unattainable if $> \text{end\_sem\_max\_marks}$). SGPA $= \frac{\sum (\text{credits}_i \times \text{grade\_points}_i)}{\sum \text{credits}_i}$.
4. **Hostel Ledger Net Balance & Debt Simplification (`ledger_service.py`):**
   - For each contact: $\text{net} = \sum \text{they\_owe} - \sum \text{i\_owe} + \sum \text{i\_paid\_settlement} - \sum \text{they\_paid\_settlement}$. ($\text{net} > 0 \Rightarrow$ contact owes user; $\text{net} < 0 \Rightarrow$ user owes contact). `method="offset"` settlements are stored strictly in `settlements` (never duplicated into `iou_entries`) so offset balances are never double-counted.
   - **Greedy Min-Cash-Flow Simplification (`POST /api/ledger/simplify`):** Accepts user + wing/trip multi-party balances (or current ledger net graph), computes net position per participant, and iteratively matches $\max(\text{creditor})$ with $\max(|\text{debtor}|)$ to produce the minimum set of settlement transfers.
   - **UPI Deep Link:** `upi://pay?pa=<upi_id>&pn=<url_encoded_name>&am=<amount_2dp>&tn=<url_encoded_note>&cu=INR`.
5. **Hackathon 3-Layer Scoring (`hackathon_service.py`):**
   - **Layer 1 (Semantic Domain Match):** Cosine similarity between `profile.hackathon_domains` and hackathon `title + themes + description` (Gemini `gemini-embedding-001` vectors with automatic local `TfidfVectorizer` fallback), minus penalties from `profile.negative_theme_weights`.
   - **Layer 2 (Geo / Haversine Filter):** `online` passes automatically; `offline`/`hybrid` computes great-circle Haversine distance $d$ (km) from `(campus_lat, campus_lng)` to `(hackathon.lat, hackathon.lng)` and checks $d \le \text{offline\_travel\_radius\_km}$.
   - **Layer 3 (Academic Clash Check — Complete Partition into `Red`/`Yellow`/`Green`):**
     - `Red`: Overlaps any `exam`, `practical`, or `viva` date, OR has an `exam`/`practical`/`viva` within **0–3 days** after `end_date`.
     - `Yellow`: Overlaps regular scheduled lectures/labs (computes exact attendance safe-skip impact per affected subject), OR falls on a free weekend/holiday that has an `exam`/`practical`/`viva` within **4–7 days** after `end_date`.
     - `Green`: Falls on a free weekend/holiday (zero lecture overlap) AND has **no** `exam`/`practical`/`viva` within **7 days** after `end_date`.

---

## 5. FastAPI REST Route Map

| Prefix | Endpoints & Responsibilities |
| :--- | :--- |
| `/api/health` | `GET /` — DB, local vault, ML models, Gemini key presence, and GCal/n8n status summary |
| `/api/profile` | `GET /`, `PUT /` (profile & module toggles), `POST /seed-demo` (1-click CS semester seeder), `POST /import-json`, `GET /export-json` |
| `/api/timetable` | `GET /slots`, `POST /slots`, `PUT /slots/{id}`, `DELETE /slots/{id}`, `PUT /enrollment` (elective & batch selection), `GET /day/{date}` (effective slots + overrides + Dynamic Wake-Up), `GET /week` (offline PWA bundle), `POST /overrides`, `POST /overrides/{id}/confirm`, `DELETE /overrides/{id}` |
| `/api/routine` | `GET /day/{date}` (day-weight score + adaptive schedule blocks), `POST /generate/{date}`, `POST /generate-week`, `PATCH /blocks/{id}`, `GET /tasks`, `POST /tasks`, `PATCH /tasks/{id}`, `DELETE /tasks/{id}` |
| `/api/calendar` | `GET /events`, `POST /events`, `PATCH /events/{id}`, `DELETE /events/{id}`, `GET /assignments` (sorted by urgency), `GET /crunch-alerts` (14-day exam readiness + ML slippage risk), `POST /crunch-mode/{subject_id}` (1-click Crunch Mode activation) |
| `/api/subjects` | `GET /`, `POST /`, `GET /{id}`, `PATCH /{id}`, `DELETE /{id}`, `POST /{id}/units`, `POST /units/{unit_id}/topics`, `PATCH /topics/{topic_id}` (real-time completion %), `POST /{id}/links`, `DELETE /links/{link_id}`, `GET /sgpa/calculate` |
| `/api/vault` | `GET /` (search by subject/unit/filename/tag), `POST /upload` (multipart drag-and-drop -> `./local_data/vault/<subject>/<unit>/`), `GET /{material_id}/file` (path-jailed `FileResponse` for inline PDF/MD/image preview & download), `DELETE /{material_id}` |
| `/api/attendance` | `GET /summary` (all subjects % + safe skips + recovery needed), `GET /today` (today's check-in widget), `POST /log` (upsert `attended`/`missed`/`cancelled`) |
| `/api/agents` | `POST /parse-timetable` (PDF/image/JSON/text -> `TimetableParseProposal`), `POST /parse-notice` (text/image -> `NoticeOverrideProposal`), `POST /reschedule-chat` (NL command -> deterministic tool execution + updated day blocks), `POST /parse-iou` (NL text or receipt image -> `SplitProposal`), `POST /parse-hackathon` (URL/text -> `HackathonExtractProposal`) |
| `/api/ml` | `POST /sessions` (Focus Timer completion/early-exit log -> triggers `learn_one()`), `GET /sessions`, `POST /seed-synthetic` (runs 120-day pre-training), `GET /beat-ai/today` (predicted hours, logged hours, progress %, win streak), `GET /insights` (Peak Focus 7x24 heatmap, Time-Estimation ratios, optimal block lengths, syllabus slippage risks) |
| `/api/ledger` | `GET /contacts`, `POST /contacts`, `GET /summary` (per-person net balances + history), `POST /entries` (1-on-1, equal/unequal group splits, offline batch sync), `POST /recurring/process` (idempotent monthly recurring bill generator), `POST /settlements`, `POST /simplify` (greedy min-cash-flow transfers), `GET /upi-link/{contact_id}`, `GET /receipt-card/{contact_id}` (itemized summary + export archive) |
| `/api/hackathons` | `GET /` (filtered & ranked by 3-layer pipeline + 48h deadline badges), `POST /ingest` (authenticated n8n webhook batch ingest), `POST /{id}/action` (`interested`, `registered` / "I'm In" -> GCal + routine prep block + webhook, `ignored` / "Not Relevant" -> negative theme weight update) |
| `/api/integrations` | `GET /google-calendar/auth-url`, `GET /google-calendar/callback`, `POST /google-calendar/sync`, `POST /n8n/test-webhook` |

---

## 6. Classical & Online ML Pipelines (`/backend/app/ml`)

- **Concurrency & Persistence Safety:** All online `learn_one()` / `predict_one()` mutations and `joblib.dump` writes are serialized via a `threading.Lock` and persisted atomically by writing to a temporary `.joblib.tmp` file in `./local_data/ml_models/` followed by `os.replace()` rename.
- **Cold-Start Seeding (`seed_synthetic.py`):** Simulates 120 realistic days of student schedule loads, chronotype focus curves, exam proximity surges, and subject-specific estimation biases. Trains Day-1 baseline models and persists them under `./local_data/ml_models/`. Auto-invoked on first startup if model artifacts do not exist.
- **Model A — "Beat the AI" Daily & Holiday Study Predictor:**
  - *Pipeline:* `river.compose.Pipeline(preprocessing.StandardScaler(), linear_model.LinearRegression())` (clamped to $[0.0, 14.0]$ hours).
  - *Features:* `day_type` (one-hot encoded), `scheduled_class_hours`, `prior_day_class_hours`, `prior_day_study_hours`, `days_to_nearest_exam`, `avg_session_length_7d`, `early_exit_rate_7d`, `pending_monthly_task_hours`, `wake_up_time_decimal`.
  - *Lifecycle:* Trains across all day types (including `Free` / `0` class hours) so holiday predictions generalize naturally; `predict_one()` generates today's target, and end-of-day rollover calls `learn_one()` + persists atomically via `joblib`.
- **Model B — Personal Time-Estimation Corrector:**
  - *Pipeline:* Categorical `OneHotEncoder` (`subject_id`, `task_type`, `hour_bucket`) combined with `StandardScaler` + cyclical `sin`/`cos` encodings (`hour_of_day`) piped into `linear_model.LinearRegression()`—never raw numeric `subject_id_hash` or raw linear hour.
  - *Target Safety:* Training target `actual_mins / planned_mins` is strictly clipped to `[0.3, 3.0]` before `learn_one()`, and predictions apply Bayesian shrinkage toward `1.0` on low sample counts.
- **Model C — Peak Focus Window Predictor:**
  - *Pipeline:* River `OneHotEncoder` (hour-of-day discrete buckets + day-of-week discrete buckets) + `StandardScaler` on cyclical harmonics (`sin`/`cos` for `2*pi*hour/24`, `4*pi*hour/24`, and `2*pi*dow/7`) + `classes_attended_today` + `subject_difficulty` piped into `linear_model.LogisticRegression()` via `predict_proba_one()` & `learn_one()`. Using discrete hour one-hot + harmonics enables non-monotonic daily peaks (e.g., morning + late-night focus surges with post-lunch dips) on the `7 x 24` Recharts Analytics Heatmap.
- **Model D — Adaptive Block-Size Optimizer & Syllabus Slippage Risk:**
  - *Block-Size Optimizer:* Exponentially weighted moving quantile of completed uninterrupted session durations per subject (bounded to $20\text{–}90\text{ mins}$), replacing rigid 25-min Pomodoros.
  - *Syllabus Slippage Risk:* Combines remaining weighted topic minutes (adjusted by Model B), predicted daily study capacity (summed from Model A over days remaining until exam), and subject share to compute $P(\text{deficit} > 0)$ via logistic risk calibration—proactively surfacing Exam Crunch Mode alerts.

---

## 7. Agno AI Agent Layer (`/backend/app/agents`)

- **SDK & Model Configuration:**
  - Uses `from agno.agent import Agent`, `from agno.models.google import Gemini`, and `from agno.db.sqlite import SqliteDb`.
  - Session persistence: `SqliteDb(db_file="./local_data/agno_sessions.db")`.
  - Structured outputs strictly use `output_schema=YourPydanticModel` (never deprecated `output_model` or `show_tool_calls`).
  - **Env-Driven Model IDs:** Both primary (`GEMINI_MODEL_ID`) and fallback (`GEMINI_FALLBACK_MODEL_ID` / `GEMINI_FALLBACK_MODELS`) are strictly environment-driven via `.env` (defaulting to `gemini-3-flash-preview` in `.env.example`, and seeded in local `.env` with `gemini-3.5-flash-lite` + `gemini-3.8-flash,gemini-3.1-flash-lite` matching `pyq_solver_service/.env`; never hardcoding unverified model IDs or deprecated `gemini-2.0-flash`).
- **Agents & Schemas:**
  1. `TimetableParserAgent` (`output_schema=TimetableParseProposal`): Extracts master timetable subjects, slot times, rooms, and lab batch tags from uploaded PDF/image bytes or raw text.
  2. `NoticeOverrideAgent` (`output_schema=NoticeOverrideProposal`): Parses pasted WhatsApp/email circulars or notice screenshots against enrolled subjects to propose 1-click `ScheduleOverride` entries.
  3. `ReschedulerAgent` (Tool-equipped conversational agent): Bound to deterministic Python tools `get_day_schedule(date_str)`, `move_task_block(block_id, target_date_str, preferred_window)`, and `rebalance_week(start_date_str)`. All mutations happen strictly inside those validated service functions.
  4. `IOUParserAgent` (`output_schema=SplitProposal`): Injects existing `ledger_contacts` (`id`, `name`, `nickname`) as prompt context so natural-language split strings (*"Paid 420 for biryani, split between me, Kabir, and Dev"*) or uploaded receipt images resolve against existing hostel contacts rather than spawning duplicates.
  5. `HackathonParserAgent` (`output_schema=HackathonExtractProposal`): Extracts title, dates, registration deadline, mode, city, and themes from pasted event text or fetched page metadata.

---

## 8. Phased Execution & Verification Gates

Each phase must complete cleanly and pass both backend (`pytest`) and frontend (`npm run build` + TypeScript check) gates before proceeding to the next phase.

### Phase 1 — Foundation & Academic Core
- **Scope:** Backend/Frontend scaffolds, `./local_data/` bootstrapper, full SQLAlchemy 2.0 schema initialization (WAL mode), 1-click CS semester demo seeder + JSON import/export, Timetable + Elective/Batch filter, Dynamic Wake-Up calculator, Subject Hub (weighted PYQ topics + real-time completion % + lecture links), path-jailed Local Material Vault (upload/inline preview/download/delete), Attendance Safe-Skip tracker, SGPA & "What Do I Need?" calculator, and Next.js editorial UI shell (`Dashboard`, `Timetable`, `Subject Hub & Vault`, `Settings`, Onboarding wizard).
- **Verification Gate:** `uv run pytest tests/test_phase1.py` (in `/backend`) AND `npm run build` (in `/frontend`).

### Phase 2 — Adaptive Scheduler, Calendar & Assignments
- **Scope:** Deterministic Day-Weight scoring engine, Mess/Meal window locking, Monthly Task pool & Adaptive Auto-Scheduler (campus gap micro-tasks + Heavy vs. Light/Free day balancing), Academic Calendar (Exams, Holidays, Assignment Urgency Tracker), 14-day Exam Crunch Mode detector & 1-click activation, Google Calendar OAuth2 `"Student OS"` sub-calendar sync service, n8n outbound webhook client + 4 ready-to-import workflow JSON templates in `./n8n_workflows/`, and frontend `Exams & Calendar` + `Timetable & Routine` scheduler views.
- **Verification Gate:** `uv run pytest tests/test_phase2.py` AND `npm run build`.

### Phase 3 — Agno AI Agents
- **Scope:** Agno agent infrastructure (`SqliteDb` on `./local_data/agno_sessions.db`, graceful missing-key fallback), Multimodal Timetable PDF/Image parser, Notice & Circular Quick-Drop override parser + 1-click confirmation UI, Natural-Language Rescheduler chat/command bar with deterministic schedule tools, and Natural-Language / Receipt Image IOU split parser.
- **Verification Gate:** `uv run pytest tests/test_phase3.py` (deterministic mocked LLM unit tests + `@pytest.mark.live` gated live test) AND `npm run build`.

### Phase 4 — ML Engine & Focus Timer
- **Scope:** Passive top-bar Focus / Pomodoro timer UI + zero-friction session logging, `seed_synthetic.py` 120-day pre-trainer, River online models (Model A "Beat the AI" Daily/Holiday Predictor, Model B Time-Estimation Corrector wired into Auto-Scheduler, Model C Peak Focus Classifier wired into Auto-Scheduler + Heatmap, Model D Adaptive Block-Size & Syllabus Slippage Risk wired into Exam Crunch Mode), and `ML Insights` Recharts dashboard + Dashboard "Beat the AI" Challenge Card.
- **Verification Gate:** `uv run pytest tests/test_phase4.py` (verifying `predict_one` -> `learn_one` online update & `.joblib` persistence cycle) AND `npm run build`.

### Phase 5 — Hostel IOU Ledger, Hackathon Radar & Offline PWA
- **Scope:** Global floating `+ Quick Log IOU` drawer, 1-on-1 & equal/unequal group splits, partial/offset settlements, greedy Debt Simplification (`POST /api/ledger/simplify`), monthly recurring splits, UPI deep links + scannable QR codes (`qrcode.react`), downloadable PNG + copyable text Receipt Cards, Hackathon Radar (`/api/hackathons/ingest`, Agno URL/text parser, seeded sample hackathons, 3-layer Semantic/TF-IDF + Haversine + Academic Clash pipeline, 48h deadline alerts, `"I'm In"` & `"Not Relevant"` loops), PWA manifest + service worker + Dexie IndexedDB offline timetable & IOU sync, and comprehensive `README.md`.
- **Verification Gate:** Full `uv run pytest` suite across Phases 1–5 + `npm run build` + live local smoke test of both FastAPI and Next.js servers.
