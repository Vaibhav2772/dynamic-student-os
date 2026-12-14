"""Realistic Computer Science Semester Demo Seeder & Shareable JSON Import/Export."""

from __future__ import annotations

import json
from datetime import date, time, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models.routine import AcademicEvent, DailyScheduleBlock, MonthlyTask
from app.models.subject_hub import (
    AttendanceLog,
    LectureLink,
    StudyMaterial,
    SyllabusTopic,
    SyllabusUnit,
)
from app.models.timetable import ScheduleOverride, Subject, TimetableSlot
from app.services.subject_vault_service import resolve_jailed_vault_path
from app.services.timetable_service import get_or_create_profile, parse_hhmm, slugify


def seed_cs_demo_semester(db: Session, reset: bool = False) -> dict[str, Any]:
    """
    Populate a realistic Semester 5 B.Tech CSE dataset including:
    - Core subjects + enrolled/unenrolled electives + lab batches (B1 vs B2)
    - Weekly timetable across Heavy, Moderate, Light, and Free days
    - Hierarchical syllabus units & PYQ-weighted topics + lecture links
    - Starter Markdown study note in `./local_data/vault/`
    - Attendance history demonstrating Safe Skips, On-Edge (75%), and Recovery Needed (<75%)
    """
    existing_count = db.scalars(select(Subject)).all()
    if existing_count and not reset:
        return {
            "seeded": False,
            "message": "Database already contains subjects. Pass reset=true to overwrite.",
            "subjects_count": len(existing_count),
        }

    if reset:
        from app.models.ledger import IOUEntry, LedgerContact, Settlement
        from app.models.ml_logs import DailyHabitSummary, StudySession

        db.execute(delete(DailyScheduleBlock))
        db.execute(delete(StudySession))
        db.execute(delete(DailyHabitSummary))
        db.execute(delete(Settlement))
        db.execute(delete(IOUEntry))
        db.execute(delete(LedgerContact))
        db.execute(delete(AttendanceLog))
        db.execute(delete(StudyMaterial))
        db.execute(delete(LectureLink))
        db.execute(delete(SyllabusTopic))
        db.execute(delete(SyllabusUnit))
        db.execute(delete(ScheduleOverride))
        db.execute(delete(TimetableSlot))
        db.execute(delete(AcademicEvent))
        db.execute(delete(MonthlyTask))
        db.execute(delete(Subject))
        db.commit()

    profile = get_or_create_profile(db)
    profile.full_name = "Aarav Sharma"
    profile.college_name = "National Institute of Technology"
    profile.semester = "Semester 5 — B.Tech CSE"
    profile.wake_up_prep_buffer_mins = 45
    profile.sleep_anchor_cap_time = time(9, 0)
    profile.chronotype = "morning"
    profile.attendance_threshold = 75.0
    profile.enrolled_lab_batch = "B1"
    profile.onboarding_completed = True

    subjects_spec = [
        {
            "code": "CS301",
            "name": "Computer Organization & Architecture",
            "credits": 4.0,
            "is_elective": False,
            "is_enrolled": True,
            "difficulty": 4,
            "target_grade": "A",
            "internal_marks": 28.0,
            "units": [
                (
                    1,
                    "Processor Datapath & Pipelining",
                    [
                        ("RISC Instruction Set & Addressing Modes", "medium", True),
                        ("5-Stage Pipeline & Structural Hazards", "high_pyq", True),
                        ("Data Forwarding & Load-Use Stalls", "high_pyq", False),
                        ("Branch Prediction (1-bit, 2-bit, BTB)", "high_pyq", False),
                    ],
                ),
                (
                    2,
                    "Memory Hierarchy & Cache Design",
                    [
                        ("Direct, Associative & Set-Associative Mapping", "high_pyq", False),
                        ("Cache Replacement & Write Policies", "medium", False),
                        ("Virtual Memory, TLB & Page Tables", "high_pyq", False),
                        ("Average Memory Access Time (AMAT) Numericals", "high_pyq", False),
                    ],
                ),
                (
                    3,
                    "I/O Organization & Bus Arbitration",
                    [
                        ("Interrupt-Driven I/O vs Polling", "low", False),
                        ("DMA Controller Modes & Cycle Stealing", "high_pyq", False),
                    ],
                ),
            ],
            "links": [
                (
                    "NPTEL — Computer Architecture (Prof. Smruti Ranjan Sarangi)",
                    "https://nptel.ac.in/courses/106102157",
                    "nptel",
                    "Focus lectures 14–22 for pipeline hazards PYQs",
                ),
            ],
            "attendance": (11, 5, 1),  # 11/16 = 68.75% -> Recovery needed = 4!
        },
        {
            "code": "CS302",
            "name": "Operating Systems",
            "credits": 4.0,
            "is_elective": False,
            "is_enrolled": True,
            "difficulty": 4,
            "target_grade": "O",
            "internal_marks": 35.0,
            "units": [
                (
                    1,
                    "Processes, Threads & CPU Scheduling",
                    [
                        ("Process States, PCB & Context Switching", "medium", True),
                        ("Preemptive SJF, Round Robin & MLFQ", "high_pyq", True),
                        ("User-Level vs Kernel Threads", "low", True),
                    ],
                ),
                (
                    2,
                    "Concurrency & Deadlocks",
                    [
                        ("Peterson's Solution & Hardware Atomics", "medium", True),
                        ("Semaphores: Producer-Consumer & Readers-Writers", "high_pyq", True),
                        ("Banker's Algorithm & Deadlock Recovery", "high_pyq", False),
                    ],
                ),
                (
                    3,
                    "Paging, Thrashing & File Systems",
                    [
                        (" Belady's Anomaly & LRU/Optimal Page Replacement", "high_pyq", False),
                        ("Inode Structure & Journaling File Systems", "medium", False),
                    ],
                ),
            ],
            "links": [
                (
                    "OSTEP — Operating Systems: Three Easy Pieces",
                    "https://pages.cs.wisc.edu/~remzi/OSTEP/",
                    "other",
                    "Chapters 26–32 for concurrency review",
                ),
            ],
            "attendance": (17, 3, 0),  # 17/20 = 85.0% -> Safe skips = 2
        },
        {
            "code": "CS303",
            "name": "Database Management Systems",
            "credits": 4.0,
            "is_elective": False,
            "is_enrolled": True,
            "difficulty": 3,
            "target_grade": "A",
            "internal_marks": 31.0,
            "units": [
                (
                    1,
                    "Relational Algebra & Normalization",
                    [
                        ("ER Modeling & Relational Mapping", "low", True),
                        ("Functional Dependencies & Canonical Cover", "high_pyq", True),
                        ("3NF, BCNF & Lossless Join Decomposition", "high_pyq", False),
                    ],
                ),
                (
                    2,
                    "Indexing, Transactions & Recovery",
                    [
                        ("B+ Tree Insertion & Splitting", "high_pyq", False),
                        ("Conflict Serializability & Precedence Graphs", "high_pyq", True),
                        ("Two-Phase Locking (2PL) & ARIES WAL Recovery", "high_pyq", False),
                    ],
                ),
            ],
            "links": [
                (
                    "CMU Intro to Database Systems (Andy Pavlo)",
                    "https://15445.courses.cs.cmu.edu/",
                    "youtube",
                    "B+ Trees and Concurrency Control lectures",
                ),
            ],
            "attendance": (12, 4, 0),  # 12/16 = 75.0% -> Safe skips = 0 (on threshold edge!)
        },
        {
            "code": "CS304",
            "name": "Design & Analysis of Algorithms",
            "credits": 4.0,
            "is_elective": False,
            "is_enrolled": True,
            "difficulty": 5,
            "target_grade": "O",
            "internal_marks": 34.0,
            "units": [
                (
                    1,
                    "Divide & Conquer and Greedy Paradigms",
                    [
                        ("Master Theorem & Recurrence Trees", "high_pyq", True),
                        ("Huffman Coding & Fractional Knapsack Proofs", "medium", True),
                    ],
                ),
                (
                    2,
                    "Dynamic Programming & Network Flows",
                    [
                        ("0/1 Knapsack, LCS & Matrix Chain Multiplication", "high_pyq", False),
                        ("Bellman-Ford, Floyd-Warshall & Ford-Fulkerson", "high_pyq", False),
                    ],
                ),
            ],
            "links": [],
            "attendance": (15, 2, 1),  # 15/17 = 88.24% -> Safe skips = 3
        },
        {
            "code": "CS351",
            "name": "Machine Learning Foundations",
            "credits": 3.0,
            "is_elective": True,
            "is_enrolled": True,
            "difficulty": 3,
            "target_grade": "O",
            "internal_marks": 36.0,
            "units": [
                (
                    1,
                    "Supervised Learning & Regularization",
                    [
                        ("Bias-Variance Tradeoff & Ridge/Lasso Regression", "high_pyq", True),
                        ("Logistic Regression, Cross-Entropy & MLE", "high_pyq", False),
                        ("Support Vector Machines & Kernel Trick", "high_pyq", False),
                    ],
                ),
            ],
            "links": [],
            "attendance": (10, 2, 0),  # 10/12 = 83.33% -> Safe skips = 1
        },
        {
            "code": "CS352",
            "name": "Blockchain & Distributed Ledgers",
            "credits": 3.0,
            "is_elective": True,
            "is_enrolled": False,  # Unenrolled department elective for filtering demo
            "difficulty": 3,
            "target_grade": "A",
            "internal_marks": 0.0,
            "units": [
                (
                    1,
                    "Consensus Protocols",
                    [
                        ("Nakamoto Consensus & Merkle Trees", "medium", False),
                    ],
                ),
            ],
            "links": [],
            "attendance": (0, 0, 0),
        },
        {
            "code": "CS391",
            "name": "Operating Systems & DBMS Lab",
            "credits": 2.0,
            "is_elective": False,
            "is_enrolled": True,
            "lab_batch": "B1",
            "difficulty": 3,
            "target_grade": "O",
            "internal_marks": 37.0,
            "units": [
                (
                    1,
                    "POSIX Calls, Threads & SQL Indexing Lab",
                    [
                        ("Custom Shell with fork/exec/pipe", "high_pyq", True),
                        ("Pthreads Mutex & Dining Philosophers", "medium", True),
                        ("PostgreSQL EXPLAIN ANALYZE & B-Tree Tuning", "high_pyq", False),
                    ],
                ),
            ],
            "links": [],
            "attendance": (8, 1, 0),  # 8/9 = 88.89% -> Safe skips = 1
        },
    ]

    subject_by_code: dict[str, Subject] = {}
    first_unit_by_code: dict[str, SyllabusUnit] = {}

    for spec in subjects_spec:
        sub = Subject(
            code=spec["code"],
            name=spec["name"],
            slug=slugify(f"{spec['code']}-{spec['name']}"),
            credits=spec["credits"],
            is_elective=spec["is_elective"],
            is_enrolled=spec["is_enrolled"],
            lab_batch=spec.get("lab_batch"),
            difficulty=spec["difficulty"],
            target_grade=spec["target_grade"],
            internal_marks=spec["internal_marks"],
            internal_max_marks=40.0,
            end_sem_max_marks=60.0,
        )
        db.add(sub)
        db.flush()
        subject_by_code[sub.code] = sub

        for u_num, u_title, topics in spec["units"]:
            unit = SyllabusUnit(
                subject_id=sub.id,
                unit_number=u_num,
                slug=slugify(f"unit-{u_num}-{u_title}"),
                title=u_title.strip(),
                order_index=u_num,
            )
            db.add(unit)
            db.flush()
            if sub.code not in first_unit_by_code:
                first_unit_by_code[sub.code] = unit

            for idx, (t_title, weight, done) in enumerate(topics, start=1):
                db.add(
                    SyllabusTopic(
                        unit_id=unit.id,
                        title=t_title.strip(),
                        exam_weight=weight,
                        is_completed=done,
                        estimated_mins=50 if weight == "high_pyq" else 35,
                        order_index=idx,
                    )
                )

        for l_title, l_url, l_plat, l_notes in spec["links"]:
            db.add(
                LectureLink(
                    subject_id=sub.id,
                    unit_id=first_unit_by_code[sub.code].id,
                    title=l_title,
                    url=l_url,
                    platform=l_plat,
                    notes=l_notes,
                )
            )

        att_count, miss_count, canc_count = spec["attendance"]
        base_day = date.today() - timedelta(days=45)
        day_cursor = 0
        for status_label, count in [
            ("attended", att_count),
            ("missed", miss_count),
            ("cancelled", canc_count),
        ]:
            for _ in range(count):
                db.add(
                    AttendanceLog(
                        subject_id=sub.id,
                        class_date=base_day + timedelta(days=day_cursor),
                        slot_id=None,
                        status=status_label,
                    )
                )
                day_cursor += 1

    # Weekly Master Department Timetable
    # Monday (0): Heavy Day (5.5 hrs for B1: 3 lectures + 2.5 hr lab)
    # Tuesday (1): Moderate Day (3.0 hrs starting at 10:00 -> sleep anchor cap demo!)
    # Wednesday (2): Moderate Day (4.0 hrs for B1; B2 lab filtered out for B1 user)
    # Thursday (3): Light Day (2.0 hrs starting at 09:30 -> wake-up 08:45)
    # Friday (4): Light Day (1.0 hr enrolled + 1.5 hr unenrolled CS352 filtered out!)
    slots_spec = [
        ("CS301", 0, time(9, 0), time(10, 0), "lecture", "LH-201", None),
        ("CS302", 0, time(10, 0), time(11, 0), "lecture", "LH-201", None),
        ("CS304", 0, time(11, 15), time(12, 15), "lecture", "LH-203", None),
        ("CS391", 0, time(14, 0), time(16, 30), "lab", "SysLab-1", "B1"),
        ("CS303", 1, time(10, 0), time(11, 0), "lecture", "LH-104", None),
        ("CS351", 1, time(11, 15), time(12, 15), "lecture", "LH-305", None),
        ("CS301", 1, time(14, 0), time(15, 0), "tutorial", "TR-12", None),
        ("CS302", 2, time(9, 0), time(10, 0), "lecture", "LH-201", None),
        ("CS303", 2, time(10, 0), time(11, 0), "lecture", "LH-104", None),
        ("CS304", 2, time(11, 15), time(12, 15), "lecture", "LH-203", None),
        ("CS351", 2, time(14, 0), time(15, 0), "lecture", "LH-305", None),
        ("CS391", 2, time(15, 0), time(17, 30), "lab", "SysLab-2", "B2"),  # Filtered out for B1!
        ("CS301", 3, time(9, 30), time(10, 30), "lecture", "LH-201", None),
        ("CS303", 3, time(11, 0), time(12, 0), "lecture", "LH-104", None),
        ("CS304", 4, time(10, 0), time(11, 0), "lecture", "LH-203", None),
        ("CS352", 4, time(11, 15), time(12, 45), "lecture", "LH-402", None),  # Unenrolled elective!
    ]

    for code, dow, s_time, e_time, s_type, room, batch in slots_spec:
        db.add(
            TimetableSlot(
                subject_id=subject_by_code[code].id,
                day_of_week=dow,
                start_time=s_time,
                end_time=e_time,
                slot_type=s_type,
                room=room,
                batch_filter=batch,
            )
        )

    # Create a starter Markdown study note inside `./local_data/vault/`
    coa_sub = subject_by_code["CS301"]
    coa_unit = first_unit_by_code["CS301"]
    rel_md_path = f"{coa_sub.slug}/{coa_unit.slug}/pipelining_hazards_cheatsheet.md"
    vault_file = resolve_jailed_vault_path(rel_md_path)
    vault_file.parent.mkdir(parents=True, exist_ok=True)
    md_body = (
        "# 5-Stage RISC Pipeline & Hazard Resolution (High-PYQ Summary)\n\n"
        "## 1. Pipeline Stages\n"
        "- **IF:** Instruction Fetch (`PC -> MAR`)\n"
        "- **ID:** Instruction Decode & Register Fetch\n"
        "- **EX:** ALU Execution / Effective Address Calculation\n"
        "- **MEM:** Data Memory Access\n"
        "- **WB:** Register Write-Back\n\n"
        "## 2. Key Exam Formulas\n"
        "- Speedup (ideal $k$-stage): $S \\approx k$ as $n \\to \\infty$\n"
        "- Effective CPI with stalls: $\\text{CPI}_{\\text{eff}} = 1 + \\text{stall cycles per instruction}$\n"
        "- **Load-Use Hazard:** Requires 1 stall bubble even with full EX/MEM and MEM/WB forwarding.\n"
    )
    vault_file.write_text(md_body, encoding="utf-8")
    db.add(
        StudyMaterial(
            subject_id=coa_sub.id,
            unit_id=coa_unit.id,
            filename="pipelining_hazards_cheatsheet.md",
            relative_local_path=rel_md_path,
            file_type="markdown",
            file_size_bytes=len(md_body.encode("utf-8")),
            tags=["PYQ", "Pipelining", "Quick Revision"],
        )
    )

    # Seed upcoming exam, holiday, viva & assignment markers + MonthlyTask pool
    today = date.today()
    db.add_all(
        [
            AcademicEvent(
                title="CS301 Mid-Term / Minor Exam (COA)",
                event_type="exam",
                subject_id=coa_sub.id,
                event_date=today + timedelta(days=9),
                start_time=time(9, 30),
                end_time=time(11, 30),
                description="Units 1 & 2 (Pipelining + Cache Hierarchy)",
            ),
            AcademicEvent(
                title="OS Concurrency Lab Submission",
                event_type="assignment",
                subject_id=subject_by_code["CS302"].id,
                event_date=today + timedelta(days=2),
                description="Submit Readers-Writers semaphore implementation",
            ),
            AcademicEvent(
                title="DBMS B+ Tree Indexing Practical Viva",
                event_type="viva",
                subject_id=subject_by_code["CS303"].id,
                event_date=today + timedelta(days=12),
                start_time=time(14, 0),
                end_time=time(16, 0),
                description="Oral defense on B+ Tree splits and WAL recovery",
            ),
            AcademicEvent(
                title="Institute Founder's Day Holiday",
                event_type="holiday",
                subject_id=None,
                event_date=today + timedelta(days=11),
                description="Full institute academic holiday",
            ),
            MonthlyTask(
                title="COA Cache AMAT & Forwarding Flashcard Deck",
                subject_id=coa_sub.id,
                unit_id=coa_unit.id,
                estimated_hours=1.5,
                deadline=today + timedelta(days=5),
                cognitive_load="light",
                task_type="micro",
                status="todo",
                completed_hours=0.0,
            ),
            MonthlyTask(
                title="Algorithms Dynamic Programming Problem Set #3",
                subject_id=subject_by_code["CS304"].id,
                estimated_hours=3.0,
                deadline=today + timedelta(days=6),
                cognitive_load="heavy",
                task_type="assignment",
                status="todo",
                completed_hours=0.0,
            ),
            MonthlyTask(
                title="ML Regularization & Logistic MLE Notebook Lab",
                subject_id=subject_by_code["CS351"].id,
                estimated_hours=2.5,
                deadline=today + timedelta(days=10),
                cognitive_load="medium",
                task_type="lab",
                status="todo",
                completed_hours=0.0,
            ),
            MonthlyTask(
                title="DBMS 3NF/BCNF Decomposition Practice Sheet",
                subject_id=subject_by_code["CS303"].id,
                estimated_hours=2.0,
                deadline=today + timedelta(days=16),
                cognitive_load="medium",
                task_type="revision",
                status="todo",
                completed_hours=0.0,
            ),
        ]
    )

    db.commit()
    from app.ml.engine import get_ml_engine
    from app.models.ledger import IOUEntry, LedgerContact
    from app.services.hackathon_service import seed_sample_hackathons

    # Seed realistic Hostel IOU contacts & sample entries if empty
    if not db.scalars(select(LedgerContact).limit(1)).first():
        kabir = LedgerContact(name="Kabir Verma", nickname="Kabs", upi_id="kabir.verma@okaxis")
        dev = LedgerContact(name="Dev Patel", nickname="Dev", upi_id="dev.patel@okicici")
        rohan = LedgerContact(name="Rohan Nair", nickname="Ro", upi_id="rohan.nair@oksbi")
        db.add_all([kabir, dev, rohan])
        db.flush()
        db.add_all(
            [
                IOUEntry(
                    contact_id=kabir.id,
                    amount_inr=140.0,
                    direction="they_owe",
                    category="food",
                    note="Midnight biryani split (₹420 / 3)",
                    entry_date=today - timedelta(days=2),
                    group_split_id="demo-biryani-split",
                ),
                IOUEntry(
                    contact_id=dev.id,
                    amount_inr=140.0,
                    direction="they_owe",
                    category="food",
                    note="Midnight biryani split (₹420 / 3)",
                    entry_date=today - timedelta(days=2),
                    group_split_id="demo-biryani-split",
                ),
                IOUEntry(
                    contact_id=rohan.id,
                    amount_inr=350.0,
                    direction="i_owe",
                    category="utilities",
                    note="Wing B Hostel Wi-Fi Monthly Share",
                    entry_date=today - timedelta(days=5),
                    is_recurring=True,
                    recurrence_day=5,
                    last_generated_month=today.strftime("%Y-%m"),
                ),
            ]
        )
        db.commit()

    seed_sample_hackathons(db, reset=reset)
    get_ml_engine().reset_and_reseed(db=db, num_days=120, seed=42)
    return {
        "seeded": True,
        "message": "Seeded Semester 5 CSE demo dataset.",
        "subjects_count": len(subjects_spec),
        "slots_count": len(slots_spec),
    }


def export_semester_json(db: Session) -> dict[str, Any]:
    """Export shareable timetable + syllabus JSON template and persist to ./local_data/exports/."""
    profile = get_or_create_profile(db)
    subjects = db.scalars(
        select(Subject)
        .options(
            joinedload(Subject.units).joinedload(SyllabusUnit.topics),
            joinedload(Subject.slots),
            joinedload(Subject.lecture_links),
        )
        .order_by(Subject.code.asc())
    ).unique().all()

    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "semester": profile.semester,
        "college_name": profile.college_name,
        "enrolled_lab_batch": profile.enrolled_lab_batch,
        "subjects": [
            {
                "code": s.code,
                "name": s.name,
                "credits": s.credits,
                "is_elective": s.is_elective,
                "is_enrolled": s.is_enrolled,
                "lab_batch": s.lab_batch,
                "difficulty": s.difficulty,
                "target_grade": s.target_grade,
                "internal_marks": s.internal_marks,
                "internal_max_marks": s.internal_max_marks,
                "end_sem_max_marks": s.end_sem_max_marks,
                "units": [
                    {
                        "unit_number": u.unit_number,
                        "title": u.title,
                        "order_index": u.order_index,
                        "topics": [
                            {
                                "title": t.title,
                                "exam_weight": t.exam_weight,
                                "estimated_mins": t.estimated_mins,
                                "is_completed": t.is_completed,
                                "order_index": t.order_index,
                            }
                            for t in u.topics
                        ],
                    }
                    for u in s.units
                ],
                "slots": [
                    {
                        "day_of_week": sl.day_of_week,
                        "start_time": sl.start_time.strftime("%H:%M"),
                        "end_time": sl.end_time.strftime("%H:%M"),
                        "slot_type": sl.slot_type,
                        "room": sl.room,
                        "batch_filter": sl.batch_filter,
                    }
                    for sl in s.slots
                ],
                "lecture_links": [
                    {
                        "title": lk.title,
                        "url": lk.url,
                        "platform": lk.platform,
                        "notes": lk.notes,
                    }
                    for lk in s.lecture_links
                ],
            }
            for s in subjects
        ],
    }

    exports_dir = get_settings().exports_dir
    exports_dir.mkdir(parents=True, exist_ok=True)
    export_file = exports_dir / "semester_template_export.json"
    export_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def import_semester_json(db: Session, payload: dict[str, Any], replace: bool = False) -> dict[str, Any]:
    """Import a shareable timetable + syllabus JSON template."""
    if replace:
        db.execute(delete(TimetableSlot))
        db.execute(delete(SyllabusTopic))
        db.execute(delete(SyllabusUnit))
        db.execute(delete(LectureLink))
        db.execute(delete(Subject))
        db.commit()

    profile = get_or_create_profile(db)
    if payload.get("semester"):
        profile.semester = str(payload["semester"])
    if payload.get("college_name"):
        profile.college_name = str(payload["college_name"])
    if "enrolled_lab_batch" in payload:
        profile.enrolled_lab_batch = payload["enrolled_lab_batch"]
    profile.onboarding_completed = True

    imported_subjects = 0
    imported_slots = 0

    for s_data in payload.get("subjects", []):
        code = str(s_data["code"]).strip().upper()
        existing = db.scalars(select(Subject).where(Subject.code == code)).first()
        if existing is not None:
            sub = existing
            sub.name = str(s_data.get("name", sub.name))
            sub.credits = float(s_data.get("credits", sub.credits))
            sub.is_elective = bool(s_data.get("is_elective", sub.is_elective))
            sub.is_enrolled = bool(s_data.get("is_enrolled", sub.is_enrolled))
        else:
            name = str(s_data["name"]).strip()
            sub = Subject(
                code=code,
                name=name,
                slug=slugify(f"{code}-{name}"),
                credits=float(s_data.get("credits", 4.0)),
                is_elective=bool(s_data.get("is_elective", False)),
                is_enrolled=bool(s_data.get("is_enrolled", True)),
                lab_batch=s_data.get("lab_batch"),
                difficulty=int(s_data.get("difficulty", 3)),
                target_grade=str(s_data.get("target_grade", "A")),
                internal_marks=float(s_data.get("internal_marks", 0.0)),
                internal_max_marks=float(s_data.get("internal_max_marks", 40.0)),
                end_sem_max_marks=float(s_data.get("end_sem_max_marks", 60.0)),
            )
            db.add(sub)
            db.flush()
            imported_subjects += 1

        for u_data in s_data.get("units", []):
            u_num = int(u_data.get("unit_number", 1))
            u_title = str(u_data["title"]).strip()
            unit = SyllabusUnit(
                subject_id=sub.id,
                unit_number=u_num,
                slug=slugify(f"unit-{u_num}-{u_title}"),
                title=u_title,
                order_index=int(u_data.get("order_index", u_num)),
            )
            db.add(unit)
            db.flush()
            for idx, t_data in enumerate(u_data.get("topics", []), start=1):
                db.add(
                    SyllabusTopic(
                        unit_id=unit.id,
                        title=str(t_data["title"]).strip(),
                        exam_weight=str(t_data.get("exam_weight", "medium")),
                        estimated_mins=int(t_data.get("estimated_mins", 45)),
                        is_completed=bool(t_data.get("is_completed", False)),
                        order_index=int(t_data.get("order_index", idx)),
                    )
                )

        for sl_data in s_data.get("slots", []):
            db.add(
                TimetableSlot(
                    subject_id=sub.id,
                    day_of_week=int(sl_data["day_of_week"]),
                    start_time=parse_hhmm(sl_data["start_time"], time(9, 0)),
                    end_time=parse_hhmm(sl_data["end_time"], time(10, 0)),
                    slot_type=str(sl_data.get("slot_type", "lecture")),
                    room=sl_data.get("room"),
                    batch_filter=sl_data.get("batch_filter"),
                )
            )
            imported_slots += 1

        for lk_data in s_data.get("lecture_links", []):
            db.add(
                LectureLink(
                    subject_id=sub.id,
                    title=str(lk_data["title"]),
                    url=str(lk_data["url"]),
                    platform=str(lk_data.get("platform", "youtube")),
                    notes=lk_data.get("notes"),
                )
            )

    db.commit()
    return {
        "imported": True,
        "imported_subjects": imported_subjects,
        "imported_slots": imported_slots,
    }
