"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  Clock,
  FileJson,
  Sparkles,
  SunMedium,
  Target,
  XCircle,
} from "lucide-react";
import { NoticeQuickDropCard } from "@/components/agents/NoticeQuickDropCard";
import { BeatTheAICard } from "@/components/ml/BeatTheAICard";
import { api, formatHHMM, formatLocalISODate, notifyWorkspaceUpdated } from "@/lib/api";
import type {
  AdaptiveDayRoutine,
  DayTimetable,
  ExamCrunchAlert,
  Hackathon,
  HealthStatus,
  LedgerSummary,
  SGPACalculationResponse,
  SubjectAttendanceStats,
  SubjectSummary,
  UserProfile,
} from "@/lib/types";

export default function DashboardPage() {
  const [todayIso] = useState(() => formatLocalISODate());
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [subjects, setSubjects] = useState<SubjectSummary[]>([]);
  const [dayTimetable, setDayTimetable] = useState<DayTimetable | null>(null);
  const [dayRoutine, setDayRoutine] = useState<AdaptiveDayRoutine | null>(null);
  const [crunchAlerts, setCrunchAlerts] = useState<ExamCrunchAlert[]>([]);
  const [attendance, setAttendance] = useState<SubjectAttendanceStats[]>([]);
  const [sgpa, setSgpa] = useState<SGPACalculationResponse | null>(null);
  const [ledgerSummary, setLedgerSummary] = useState<LedgerSummary | null>(null);
  const [topHackathons, setTopHackathons] = useState<Hackathon[]>([]);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [
        prof,
        subs,
        dayTt,
        routineRes,
        crunchRes,
        att,
        sgpaRes,
        ledgerRes,
        hkRes,
        healthRes,
      ] = await Promise.all([
        api.getProfile(),
        api.getSubjects(true),
        api.getDayTimetable(todayIso),
        api.getDayRoutine(todayIso, true),
        api.getCrunchAlerts(14),
        api.getAttendanceSummary(true),
        api.calculateSGPA(),
        api.getLedgerSummary(),
        api.getHackathons({ within_radius_only: false }),
        api.getHealth(),
      ]);
      setProfile(prof);
      setSubjects(subs);
      setDayTimetable(dayTt);
      setDayRoutine(routineRes);
      setCrunchAlerts(crunchRes);
      setAttendance(att);
      setSgpa(sgpaRes);
      setLedgerSummary(ledgerRes);
      setTopHackathons(hkRes.slice(0, 3));
      setHealth(healthRes);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Unable to connect to local FastAPI backend on port 8000."
      );
    } finally {
      setLoading(false);
    }
  }, [todayIso]);

  useEffect(() => {
    void loadDashboard();
    const onRefresh = () => void loadDashboard();
    window.addEventListener("student-os:ledger-updated", onRefresh);
    window.addEventListener("student-os:session-logged", onRefresh);
    window.addEventListener("student-os:workspace-updated", onRefresh);
    return () => {
      window.removeEventListener("student-os:ledger-updated", onRefresh);
      window.removeEventListener("student-os:session-logged", onRefresh);
      window.removeEventListener("student-os:workspace-updated", onRefresh);
    };
  }, [loadDashboard]);

  const handleSeedDemo = async () => {
    setBusyAction(true);
    setErrorMsg(null);
    try {
      await api.seedDemo(true);
      notifyWorkspaceUpdated();
      await loadDashboard();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to seed demo data");
    } finally {
      setBusyAction(false);
    }
  };

  const handleImportJson = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusyAction(true);
    setErrorMsg(null);
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as Record<string, unknown>;
      await api.importSemesterJson(parsed, true);
      notifyWorkspaceUpdated();
      await loadDashboard();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Invalid JSON template");
    } finally {
      setBusyAction(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleQuickAttendance = async (
    subjectId: number,
    slotId: number | null,
    status: "attended" | "missed" | "cancelled"
  ) => {
    try {
      await api.logAttendance({
        subject_id: subjectId,
        class_date: todayIso,
        slot_id: slotId,
        status,
      });
      await loadDashboard();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Attendance log failed");
    }
  };

  const mods = profile?.enabled_dashboard_modules ?? {
    timeline: true,
    attendance: true,
    exams: true,
  };

  return (
    <div className="space-y-8">
      {/* Editorial Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-line pb-6">
        <div>
          <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
            {profile?.college_name ?? "Local Workspace"} · {profile?.semester ?? "Academic Core"}
          </p>
          <h1 className="font-serif text-3xl sm:text-4xl font-bold tracking-tight mt-1">
            Good day, {profile?.full_name ?? "Scholar"}
          </h1>
        </div>
        <div className="flex items-center gap-3 text-xs font-mono">
          <span className="px-3 py-1.5 rounded-md border border-line bg-paper">
            {todayIso}
          </span>
          {dayTimetable && (
            <span
              className={`px-3 py-1.5 rounded-md font-semibold ${
                dayTimetable.day_weight === "Heavy"
                  ? "bg-crimson-bg text-crimson-text"
                  : dayTimetable.day_weight === "Moderate"
                  ? "bg-amber-bg text-amber-text"
                  : "bg-sage-bg text-sage-text"
              }`}
            >
              {dayTimetable.day_weight} Day ({dayTimetable.active_class_hours}h)
            </span>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="p-4 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-sm flex items-center justify-between">
          <span>{errorMsg}</span>
          <button
            onClick={() => void loadDashboard()}
            className="underline font-mono text-xs ml-4"
          >
            Retry
          </button>
        </div>
      )}

      {/* Import-First Onboarding Wizard when semester is empty */}
      {!loading && subjects.length === 0 && (
        <section className="p-6 sm:p-8 rounded-xl border-2 border-accent/40 bg-paper shadow-sm space-y-5">
          <div className="space-y-1.5">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-mono uppercase bg-accent-soft text-accent font-semibold">
              <Sparkles className="w-3.5 h-3.5" /> Import-First Onboarding
            </span>
            <h2 className="font-serif text-2xl font-bold">
              Initialize Your Semester Workspace
            </h2>
            <p className="text-sm text-muted max-w-2xl">
              Populate a realistic Semester 5 Computer Science setup in one click (with core
              subjects, electives, B1/B2 lab batches, PYQ-weighted topics, local vault notes, and
              attendance logs), import a shareable JSON template, or build manually.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={handleSeedDemo}
              disabled={busyAction}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-md bg-accent hover:bg-accent-hover text-white text-sm font-medium transition disabled:opacity-50"
            >
              <Sparkles className="w-4 h-4" />
              {busyAction ? "Seeding Workspace..." : "1-Click Seed CSE Demo Semester"}
            </button>

            <input
              ref={fileInputRef}
              type="file"
              accept=".json"
              onChange={handleImportJson}
              className="hidden"
            />
            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={busyAction}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-md border border-line bg-canvas hover:bg-subtle text-sm font-medium transition"
            >
              <FileJson className="w-4 h-4" />
              Import JSON Template
            </button>

            <Link
              href="/subjects"
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-md border border-line bg-canvas hover:bg-subtle text-sm font-medium transition"
            >
              Manual Subject Setup <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </section>
      )}

      {/* Gamified Beat-the-AI Study Challenge Card */}
      {subjects.length > 0 && mods.beat_ai !== false && (
        <BeatTheAICard compact />
      )}

      {/* Compact Notice Quick-Drop right from Dashboard */}
      {subjects.length > 0 && (
        <NoticeQuickDropCard
          compact
          referenceDate={todayIso}
          onApplied={async () => {
            await loadDashboard();
          }}
        />
      )}

      {/* Modular Dashboard Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Widget 1: Dynamic Wake-Up & Today's Effective Schedule */}
        {mods.timeline !== false && (
          <section className="lg:col-span-7 p-6 rounded-xl border border-line bg-paper space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
              <div>
                <p className="text-xs font-mono uppercase tracking-wider text-muted">
                  Today&apos;s Schedule &amp; Circadian Anchor
                </p>
                <h2 className="font-serif text-xl font-bold mt-0.5">
                  {dayTimetable?.day_name ?? "Today"} Timeline
                </h2>
              </div>
              {dayTimetable && (
                <div className="flex items-center gap-3 px-4 py-2.5 rounded-lg border border-line bg-canvas">
                  <SunMedium className="w-5 h-5 text-accent shrink-0" />
                  <div>
                    <p className="text-[11px] font-mono uppercase text-muted">
                      Recommended Wake-Up
                    </p>
                    <p className="font-mono text-lg font-bold text-ink">
                      {formatHHMM(dayTimetable.wake_up.recommended_wake_up_time)}
                      {dayTimetable.wake_up.capped_by_sleep_anchor && (
                        <span className="ml-2 text-[11px] font-normal px-1.5 py-0.5 rounded bg-amber-bg text-amber-text">
                          Anchor Capped
                        </span>
                      )}
                    </p>
                  </div>
                </div>
              )}
            </div>

            {dayTimetable && (
              <p className="text-xs text-muted font-mono">
                {dayTimetable.wake_up.explanation}
              </p>
            )}

            {!dayTimetable || dayTimetable.slots.length === 0 ? (
              <div className="p-6 rounded-lg border border-dashed border-line text-center text-sm text-muted">
                No classes scheduled for today. Ideal window for deep-work syllabus blocks.
              </div>
            ) : (
              <div className="space-y-3">
                {dayTimetable.slots.map((slot, idx) => (
                  <div
                    key={`${slot.slot_id ?? "extra"}-${idx}`}
                    className={`p-4 rounded-lg border border-line bg-canvas flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      slot.status === "cancelled" ? "opacity-60" : ""
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded bg-subtle">
                          {formatHHMM(slot.start_time)} – {formatHHMM(slot.end_time)}
                        </span>
                        <span className="font-mono text-xs text-accent font-semibold">
                          {slot.subject_code}
                        </span>
                        <span className="text-xs uppercase font-mono text-muted">
                          {slot.slot_type} {slot.room ? `· ${slot.room}` : ""}
                        </span>
                        {slot.status !== "active" && (
                          <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-amber-bg text-amber-text">
                            {slot.status}
                          </span>
                        )}
                      </div>
                      <p className="font-medium text-sm">{slot.subject_name}</p>
                      {slot.override_note && (
                        <p className="text-xs text-muted italic">{slot.override_note}</p>
                      )}
                    </div>

                    {/* Quick 1-Tap Attendance Check-in */}
                    <div className="flex items-center gap-1.5 shrink-0">
                      {(["attended", "missed", "cancelled"] as const).map((st) => {
                        const active = slot.attendance_status === st;
                        return (
                          <button
                            key={st}
                            onClick={() =>
                              void handleQuickAttendance(slot.subject_id, slot.slot_id, st)
                            }
                            className={`px-2.5 py-1 rounded text-xs font-mono capitalize border transition ${
                              active
                                ? st === "attended"
                                  ? "bg-sage-bg text-sage-text border-sage-text/40 font-semibold"
                                  : st === "missed"
                                  ? "bg-crimson-bg text-crimson-text border-crimson-text/40 font-semibold"
                                  : "bg-amber-bg text-amber-text border-amber-text/40 font-semibold"
                                : "border-line bg-paper text-muted hover:text-ink"
                            }`}
                          >
                            {st}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {dayRoutine &&
              dayRoutine.blocks.filter((b) => b.block_type !== "class").length > 0 && (
                <div className="pt-3 border-t border-line space-y-2">
                  <p className="text-[11px] font-mono uppercase text-muted">
                    Adaptive Study, Meal &amp; Recovery Blocks ({dayRoutine.planned_study_hours}h
                    study planned)
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {dayRoutine.blocks
                      .filter((b) => b.block_type !== "class")
                      .map((blk) => (
                        <div
                          key={blk.id}
                          className="p-2.5 rounded border border-line bg-canvas text-xs flex items-center justify-between gap-2"
                        >
                          <span className="truncate font-medium">{blk.title}</span>
                          <span className="font-mono text-[11px] text-muted shrink-0">
                            {formatHHMM(blk.start_time)}
                          </span>
                        </div>
                      ))}
                  </div>
                </div>
              )}

            <div className="pt-2 flex justify-end">
              <Link
                href="/timetable"
                className="inline-flex items-center gap-1 text-xs font-mono text-accent hover:underline"
              >
                Open Adaptive Routine &amp; Task Allocator <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </section>
        )}

        {/* Widget 2: Attendance & Safe-Skip Alerts */}
        {mods.attendance !== false && (
          <section className="lg:col-span-5 p-6 rounded-xl border border-line bg-paper space-y-4">
            <div className="flex items-center justify-between border-b border-line pb-4">
              <div>
                <p className="text-xs font-mono uppercase tracking-wider text-muted">
                  Threshold {profile?.attendance_threshold ?? 75}%
                </p>
                <h2 className="font-serif text-xl font-bold mt-0.5">
                  Attendance &amp; Safe Skips
                </h2>
              </div>
              <Clock className="w-5 h-5 text-muted" />
            </div>

            {attendance.length === 0 ? (
              <p className="text-sm text-muted">No enrolled subjects yet.</p>
            ) : (
              <div className="space-y-2.5">
                {attendance.map((item) => (
                  <div
                    key={item.subject_id}
                    className="p-3.5 rounded-lg border border-line bg-canvas flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-ink">
                          {item.subject_code}
                        </span>
                        <span className="text-sm font-medium truncate">
                          {item.subject_name}
                        </span>
                      </div>
                      <p className="text-xs font-mono text-muted mt-0.5">
                        {item.attended}/{item.conducted} classes ·{" "}
                        <span className="font-semibold text-ink">{item.attendance_pct}%</span>
                      </p>
                    </div>

                    <div className="shrink-0 text-right">
                      {item.is_above_threshold ? (
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-mono font-semibold ${
                            item.safe_skips > 0
                              ? "bg-sage-bg text-sage-text"
                              : "bg-amber-bg text-amber-text"
                          }`}
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          {item.safe_skips > 0
                            ? `${item.safe_skips} Safe Skip${item.safe_skips > 1 ? "s" : ""}`
                            : "On Edge (0 Skips)"}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-mono font-semibold bg-crimson-bg text-crimson-text">
                          <XCircle className="w-3.5 h-3.5" />
                          {item.can_recover && item.recovery_classes_needed !== null
                            ? `Attend next ${item.recovery_classes_needed}`
                            : "Unrecoverable (100%)"}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Widget 3: Subject Hub & Weighted PYQ Syllabus Progress */}
        <section className="lg:col-span-7 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="flex items-center justify-between border-b border-line pb-4">
            <div>
              <p className="text-xs font-mono uppercase tracking-wider text-muted">
                Syllabus &amp; Local Vault
              </p>
              <h2 className="font-serif text-xl font-bold mt-0.5">
                Subject Completion &amp; PYQ Readiness
              </h2>
            </div>
            <BookOpenCheck className="w-5 h-5 text-muted" />
          </div>

          {subjects.length === 0 ? (
            <p className="text-sm text-muted">Seed or add subjects to track syllabus units.</p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              {subjects.map((sub) => (
                <Link
                  key={sub.id}
                  href={`/subjects/${sub.id}`}
                  className="p-4 rounded-lg border border-line bg-canvas hover:border-accent transition block space-y-2.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-accent">
                      {sub.code}
                    </span>
                    <span className="font-mono text-xs text-muted">
                      {sub.completed_topics}/{sub.total_topics} topics
                    </span>
                  </div>
                  <p className="font-medium text-sm line-clamp-1">{sub.name}</p>
                  <div className="w-full h-2 rounded-full bg-subtle overflow-hidden">
                    <div
                      className="h-full bg-accent transition-all"
                      style={{ width: `${Math.min(100, sub.completion_pct)}%` }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-[11px] font-mono text-muted">
                    <span>Overall: {sub.completion_pct}%</span>
                    <span>PYQ-Weighted: {sub.weighted_completion_pct}%</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* Widget 4: SGPA Target Snapshot & Upcoming Academic Deadlines */}
        {mods.exams !== false && (
          <section className="lg:col-span-5 p-6 rounded-xl border border-line bg-paper space-y-5">
            <div className="flex items-center justify-between border-b border-line pb-4">
              <div>
                <p className="text-xs font-mono uppercase tracking-wider text-muted">
                  Grade Trajectory &amp; Deadlines
                </p>
                <h2 className="font-serif text-xl font-bold mt-0.5">
                  SGPA &amp; Upcoming Events
                </h2>
              </div>
              <Target className="w-5 h-5 text-accent" />
            </div>

            {sgpa && (
              <div className="grid grid-cols-2 gap-3">
                <div className="p-3.5 rounded-lg border border-line bg-canvas">
                  <p className="text-[11px] font-mono uppercase text-muted">Target SGPA</p>
                  <p className="font-serif text-2xl font-bold text-accent mt-1">
                    {sgpa.target_sgpa.toFixed(2)}
                  </p>
                  <p className="text-[11px] font-mono text-muted">
                    {sgpa.total_enrolled_credits} credits
                  </p>
                </div>
                <div className="p-3.5 rounded-lg border border-line bg-canvas">
                  <p className="text-[11px] font-mono uppercase text-muted">Current Pace</p>
                  <p className="font-serif text-2xl font-bold mt-1">
                    {sgpa.projected_sgpa_at_current_pace.toFixed(2)}
                  </p>
                  <Link
                    href="/subjects"
                    className="text-[11px] font-mono text-accent hover:underline"
                  >
                    What Do I Need? →
                  </Link>
                </div>
              </div>
            )}

            {crunchAlerts.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-mono uppercase text-accent font-semibold">
                  14-Day Exam Crunch Alerts
                </p>
                {crunchAlerts.map((al) => (
                  <div
                    key={al.event_id}
                    className="p-3 rounded-lg border border-accent/40 bg-accent-soft/40 space-y-2 text-xs"
                  >
                    <p className="font-medium">{al.headline}</p>
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-[11px] text-muted">
                        Slippage Risk: {al.slippage_risk_pct}%
                      </span>
                      <button
                        onClick={() =>
                          void api
                            .toggleCrunchMode(al.subject_id, !al.crunch_mode_active)
                            .then(() => loadDashboard())
                        }
                        className="px-2.5 py-1 rounded bg-accent text-white font-mono text-[11px]"
                      >
                        {al.crunch_mode_active ? "Crunch Active" : "Activate Crunch Mode"}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <p className="text-xs font-mono uppercase text-muted">Upcoming Milestones</p>
                <Link
                  href="/calendar"
                  className="text-[11px] font-mono text-accent hover:underline"
                >
                  Exams &amp; Assignments →
                </Link>
              </div>
              {health?.upcoming_events_preview && health.upcoming_events_preview.length > 0 ? (
                health.upcoming_events_preview.map((ev) => (
                  <div
                    key={ev.id}
                    className="p-3 rounded-lg border border-line bg-canvas flex items-center justify-between text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <AlertTriangle className="w-3.5 h-3.5 text-amber-text shrink-0" />
                      <span className="font-medium">{ev.title}</span>
                    </div>
                    <span className="font-mono text-muted">{ev.event_date}</span>
                  </div>
                ))
              ) : (
                <p className="text-xs text-muted">
                  No upcoming exams or assignments logged yet.
                </p>
              )}
            </div>
          </section>
        )}

        {/* Widget 5: Hostel Net IOU Summary (Toggleable for Day Scholars) */}
        {mods.ledger !== false && ledgerSummary && (
          <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
            <div className="flex items-center justify-between border-b border-line pb-3">
              <div>
                <p className="text-xs font-mono uppercase tracking-wider text-muted">
                  Hostel Split Ledger
                </p>
                <h2 className="font-serif text-xl font-bold mt-0.5">
                  Hostel Net IOU Summary
                </h2>
              </div>
              <Link href="/ledger" className="text-xs font-mono text-accent hover:underline">
                Open Ledger →
              </Link>
            </div>
            <div className="grid grid-cols-3 gap-2.5 text-xs font-mono">
              <div className="p-3 rounded-lg border border-line bg-canvas">
                <p className="text-[10px] text-muted uppercase">Owed to You</p>
                <p className="text-base font-bold text-sage-text mt-0.5">
                  +₹{ledgerSummary.total_they_owe_inr.toFixed(0)}
                </p>
              </div>
              <div className="p-3 rounded-lg border border-line bg-canvas">
                <p className="text-[10px] text-muted uppercase">You Owe</p>
                <p className="text-base font-bold text-crimson-text mt-0.5">
                  -₹{ledgerSummary.total_i_owe_inr.toFixed(0)}
                </p>
              </div>
              <div className="p-3 rounded-lg border border-line bg-canvas">
                <p className="text-[10px] text-muted uppercase">Net</p>
                <p className="text-base font-bold mt-0.5">
                  {ledgerSummary.net_overall_inr >= 0 ? "+" : "-"}₹
                  {Math.abs(ledgerSummary.net_overall_inr).toFixed(0)}
                </p>
              </div>
            </div>
          </section>
        )}

        {/* Widget 6: Top Hackathon Matches */}
        {mods.hackathons !== false && topHackathons.length > 0 && (
          <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
            <div className="flex items-center justify-between border-b border-line pb-3">
              <div>
                <p className="text-xs font-mono uppercase tracking-wider text-muted">
                  3-Layer Semantic + Geo + Clash Radar
                </p>
                <h2 className="font-serif text-xl font-bold mt-0.5">
                  Top Hackathon Matches
                </h2>
              </div>
              <Link
                href="/hackathons"
                className="text-xs font-mono text-accent hover:underline"
              >
                Explore All →
              </Link>
            </div>
            <div className="space-y-2">
              {topHackathons.map((hk) => (
                <div
                  key={hk.id}
                  className="p-3 rounded-lg border border-line bg-canvas flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-medium truncate">{hk.title}</p>
                    <p className="font-mono text-[11px] text-muted">
                      {hk.start_date} · {hk.mode} · {hk.domain_match_score.toFixed(0)}% match
                    </p>
                  </div>
                  <span
                    className={`shrink-0 px-2 py-0.5 rounded font-mono text-[10px] uppercase font-bold ${
                      hk.clash_status === "green"
                        ? "bg-sage-bg text-sage-text"
                        : hk.clash_status === "yellow"
                        ? "bg-amber-bg text-amber-text"
                        : "bg-crimson-bg text-crimson-text"
                    }`}
                  >
                    {hk.clash_status}
                  </span>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
