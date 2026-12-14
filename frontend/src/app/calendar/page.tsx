"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertOctagon,
  BellRing,
  CalendarPlus,
  CheckCircle2,
  Download,
  Flame,
  RefreshCw,
  Trash2,
  Webhook,
} from "lucide-react";
import { api, formatHHMM, formatLocalISODate } from "@/lib/api";
import type {
  AcademicEvent,
  AssignmentTrackerItem,
  ExamCrunchAlert,
  IntegrationsStatus,
  N8nWorkflowTemplate,
  SubjectSummary,
} from "@/lib/types";

export default function AcademicCalendarPage() {
  const [events, setEvents] = useState<AcademicEvent[]>([]);
  const [assignments, setAssignments] = useState<AssignmentTrackerItem[]>([]);
  const [crunchAlerts, setCrunchAlerts] = useState<ExamCrunchAlert[]>([]);
  const [subjects, setSubjects] = useState<SubjectSummary[]>([]);
  const [integrations, setIntegrations] = useState<IntegrationsStatus | null>(null);
  const [templates, setTemplates] = useState<N8nWorkflowTemplate[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Add Event Form
  const [title, setTitle] = useState("");
  const [eventType, setEventType] = useState<
    "exam" | "holiday" | "practical" | "assignment" | "viva"
  >("exam");
  const [subjectId, setSubjectId] = useState<string>("");
  const [eventDate, setEventDate] = useState(() => formatLocalISODate());
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [description, setDescription] = useState("");

  const loadAll = useCallback(async () => {
    setErrorMsg(null);
    try {
      const [evRes, asgRes, crunchRes, subRes, intRes, tplRes] = await Promise.all([
        api.getAcademicEvents(),
        api.getAssignments(),
        api.getCrunchAlerts(14),
        api.getSubjects(true),
        api.getIntegrationsStatus(),
        api.getN8nTemplates(),
      ]);
      setEvents(evRes);
      setAssignments(asgRes);
      setCrunchAlerts(crunchRes);
      setSubjects(subRes);
      setIntegrations(intRes);
      setTemplates(tplRes);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load calendar data");
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleAddEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.createAcademicEvent({
        title: title.trim(),
        event_type: eventType,
        subject_id: subjectId ? Number(subjectId) : null,
        event_date: eventDate,
        start_time: startTime ? `${startTime}:00` : null,
        end_time: endTime ? `${endTime}:00` : null,
        description: description.trim() || null,
      });
      setTitle("");
      setDescription("");
      setStatusMsg(
        eventType === "holiday"
          ? "Holiday added — affected daily routines recomputed automatically."
          : "Academic event added and queued for calendar/webhook sync."
      );
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not add event");
    }
  };

  const handleToggleCrunch = async (subId: number, nextActive: boolean) => {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.toggleCrunchMode(subId, nextActive);
      setStatusMsg(res.message);
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Crunch Mode toggle failed");
    }
  };

  const handleToggleAssignment = async (item: AssignmentTrackerItem) => {
    try {
      if (item.source === "academic_event") {
        await api.updateAcademicEvent(item.id, { is_completed: !item.is_completed });
      } else {
        await api.updateTask(item.id, {
          status: item.is_completed ? "todo" : "done",
        });
      }
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Update failed");
    }
  };

  const handleConnectGCal = async () => {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.getGoogleCalendarAuthUrl();
      if (res.configured && res.auth_url) {
        window.open(res.auth_url, "_blank", "noopener,noreferrer");
      } else {
        setStatusMsg(
          res.message ??
            "Place google_client_secret.json in ./local_data/ to enable OAuth2."
        );
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Google OAuth check failed");
    }
  };

  const handleSyncGCal = async () => {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.syncGoogleCalendar();
      if (res.synced) {
        setStatusMsg(`Synced ${res.synced_count} events to "Student OS" Google Calendar.`);
      } else {
        setStatusMsg(
          `Local mode active (${res.reason ?? "Google Calendar not connected"}).`
        );
      }
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Sync failed");
    }
  };

  const handleRunEscalatingReminders = async () => {
    try {
      const res = await api.dispatchExamReminders();
      setStatusMsg(
        `Evaluated 14d/7d/48h tiers — triggered ${res.triggered_count} new reminder stage(s).`
      );
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Reminder sweep failed");
    }
  };

  const downloadWorkflowJson = (tpl: N8nWorkflowTemplate) => {
    const blob = new Blob([JSON.stringify(tpl.workflow, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = tpl.filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-8">
      <div className="border-b border-line pb-6">
        <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
          Module 3 · Exams, Urgency Tracker, Crunch Mode &amp; External Sync
        </p>
        <h1 className="font-serif text-3xl font-bold mt-1">
          Academic Calendar &amp; Exam Crunch Mode
        </h1>
      </div>

      {errorMsg && (
        <div className="p-3.5 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-sm">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="p-3.5 rounded-lg border border-sage-text/30 bg-sage-bg text-sage-text text-sm">
          {statusMsg}
        </div>
      )}

      {/* 14-Day Exam Crunch Mode & Readiness Alerts */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
        <div className="flex items-center justify-between border-b border-line pb-3">
          <div className="flex items-center gap-2">
            <Flame className="w-5 h-5 text-accent" />
            <div>
              <p className="text-[11px] font-mono uppercase text-muted">
                14-Day Readiness &amp; Slippage Risk Detector
              </p>
              <h2 className="font-serif text-xl font-bold">
                Exam Crunch Mode Alerts
              </h2>
            </div>
          </div>
        </div>

        {crunchAlerts.length === 0 ? (
          <p className="text-sm text-muted">
            No exams, vivas, or practicals within the next 14 days.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {crunchAlerts.map((al) => (
              <div
                key={al.event_id}
                className={`p-5 rounded-xl border space-y-3 ${
                  al.crunch_mode_active
                    ? "border-accent bg-accent-soft/40"
                    : "border-line bg-canvas"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="font-mono text-xs font-bold text-accent">
                      {al.subject_code} · {al.exam_date}
                    </span>
                    <h3 className="font-serif font-bold text-base mt-0.5">
                      {al.exam_title}
                    </h3>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded text-[11px] font-mono uppercase font-semibold ${
                      al.risk_level === "critical" || al.risk_level === "high"
                        ? "bg-crimson-bg text-crimson-text"
                        : al.risk_level === "moderate"
                        ? "bg-amber-bg text-amber-text"
                        : "bg-sage-bg text-sage-text"
                    }`}
                  >
                    Slippage Risk: {al.slippage_risk_pct}%
                  </span>
                </div>

                <p className="text-xs font-medium flex items-center gap-1.5">
                  <AlertOctagon className="w-3.5 h-3.5 text-accent shrink-0" />
                  {al.headline}
                </p>

                <div className="w-full h-2 rounded-full bg-subtle overflow-hidden">
                  <div
                    className="h-full bg-accent"
                    style={{ width: `${Math.min(100, al.completion_pct)}%` }}
                  />
                </div>

                <div className="flex items-center justify-between pt-1">
                  <span className="text-[11px] font-mono text-muted">
                    Est. remaining: {al.remaining_estimated_hours}h · PYQ:{" "}
                    {al.weighted_completion_pct}%
                  </span>
                  <button
                    onClick={() =>
                      void handleToggleCrunch(al.subject_id, !al.crunch_mode_active)
                    }
                    className={`px-3 py-1.5 rounded text-xs font-mono font-semibold transition ${
                      al.crunch_mode_active
                        ? "border border-line bg-paper text-ink hover:bg-subtle"
                        : "bg-accent hover:bg-accent-hover text-white"
                    }`}
                  >
                    {al.crunch_mode_active
                      ? "Crunch Mode Active (Disable)"
                      : "1-Click Activate Crunch Mode"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Assignment & Lab Submission Urgency Tracker */}
        <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="border-b border-line pb-3">
            <p className="text-[11px] font-mono uppercase text-muted">
              Sorted Strictly by Deadline Urgency
            </p>
            <h2 className="font-serif text-xl font-bold">
              Assignment &amp; Lab Submission Tracker
            </h2>
          </div>

          {assignments.length === 0 ? (
            <p className="text-sm text-muted">No pending assignments or lab reports.</p>
          ) : (
            <div className="space-y-2.5">
              {assignments.map((item) => (
                <div
                  key={`${item.source}-${item.id}`}
                  className={`p-3.5 rounded-lg border border-line bg-canvas flex items-center justify-between gap-3 ${
                    item.is_completed ? "opacity-55" : ""
                  }`}
                >
                  <label className="flex items-start gap-2.5 cursor-pointer min-w-0">
                    <input
                      type="checkbox"
                      checked={item.is_completed}
                      onChange={() => void handleToggleAssignment(item)}
                      className="mt-1 accent-[#B23A2E]"
                    />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        {item.subject_code && (
                          <span className="font-mono text-xs font-bold text-accent">
                            {item.subject_code}
                          </span>
                        )}
                        <span
                          className={`text-sm font-medium truncate ${
                            item.is_completed ? "line-through" : ""
                          }`}
                        >
                          {item.title}
                        </span>
                      </div>
                      <p className="text-[11px] font-mono text-muted mt-0.5">
                        Due {item.due_date}
                        {item.estimated_hours !== null
                          ? ` · ${item.estimated_hours}h est.`
                          : ""}
                      </p>
                    </div>
                  </label>

                  <span
                    className={`shrink-0 px-2 py-0.5 rounded text-[11px] font-mono font-semibold ${
                      item.urgency_level === "completed"
                        ? "bg-sage-bg text-sage-text"
                        : item.urgency_level === "overdue" ||
                          item.urgency_level === "critical_48h"
                        ? "bg-crimson-bg text-crimson-text"
                        : item.urgency_level === "soon_7d"
                        ? "bg-amber-bg text-amber-text"
                        : "bg-subtle text-muted"
                    }`}
                  >
                    {item.is_completed
                      ? "Done"
                      : item.days_remaining < 0
                      ? `${Math.abs(item.days_remaining)}d overdue`
                      : item.days_remaining === 0
                      ? "Due Today"
                      : `${item.days_remaining}d left`}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Add Academic Event + Events List */}
        <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="flex items-center gap-2 border-b border-line pb-3">
            <CalendarPlus className="w-4 h-4 text-accent" />
            <h2 className="font-serif text-xl font-bold">
              Exams, Holidays &amp; Vivas
            </h2>
          </div>

          <form onSubmit={handleAddEvent} className="space-y-2.5 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                type="text"
                placeholder="Event title (e.g. DBMS End-Sem)"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="sm:col-span-2 px-3 py-2 rounded border border-line bg-canvas text-xs"
              />
              <select
                value={eventType}
                onChange={(e) =>
                  setEventType(
                    e.target.value as
                      | "exam"
                      | "holiday"
                      | "practical"
                      | "assignment"
                      | "viva"
                  )
                }
                className="px-2.5 py-2 rounded border border-line bg-canvas font-mono"
              >
                <option value="exam">Exam</option>
                <option value="holiday">Holiday</option>
                <option value="practical">Practical</option>
                <option value="viva">Viva</option>
                <option value="assignment">Assignment</option>
              </select>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <select
                value={subjectId}
                onChange={(e) => setSubjectId(e.target.value)}
                className="px-2.5 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="">General / All</option>
                {subjects.map((s) => (
                  <option key={s.id} value={String(s.id)}>
                    {s.code}
                  </option>
                ))}
              </select>
              <input
                type="date"
                value={eventDate}
                onChange={(e) => setEventDate(e.target.value)}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              />
              <input
                type="time"
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              />
              <input
                type="time"
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              />
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                placeholder="Syllabus scope / notes (optional)"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="flex-1 px-3 py-1.5 rounded border border-line bg-canvas"
              />
              <button
                type="submit"
                className="px-4 py-1.5 rounded bg-accent hover:bg-accent-hover text-white font-mono uppercase"
              >
                Add Event
              </button>
            </div>
          </form>

          <div className="space-y-2 max-h-72 overflow-y-auto pr-1 pt-2 border-t border-line">
            {events.map((ev) => (
              <div
                key={ev.id}
                className="p-3 rounded-lg border border-line bg-canvas flex items-center justify-between gap-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 rounded bg-subtle font-mono uppercase text-[10px]">
                      {ev.event_type}
                    </span>
                    {ev.subject_code && (
                      <span className="font-mono font-bold text-accent">
                        {ev.subject_code}
                      </span>
                    )}
                    <span className="font-medium truncate">{ev.title}</span>
                  </div>
                  <p className="font-mono text-[11px] text-muted mt-0.5">
                    {ev.event_date}
                    {ev.start_time ? ` · ${formatHHMM(ev.start_time)}` : ""}
                    {ev.google_calendar_event_id ? " · Synced to GCal" : ""}
                  </p>
                </div>
                <button
                  onClick={() =>
                    void api.deleteAcademicEvent(ev.id).then(() => loadAll())
                  }
                  className="text-crimson-text p-1 shrink-0"
                  title="Delete event"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Google Calendar OAuth2 & n8n Workflows Integration Hub */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line pb-4">
          <div className="flex items-center gap-2.5">
            <Webhook className="w-5 h-5 text-accent" />
            <div>
              <p className="text-[11px] font-mono uppercase text-muted">
                Google Calendar Sub-Calendar &amp; n8n Automation Templates
              </p>
              <h2 className="font-serif text-xl font-bold">
                External Calendar &amp; Escalating Reminder Sync
              </h2>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => void handleConnectGCal()}
              className="px-3.5 py-2 rounded border border-line bg-canvas hover:bg-subtle text-xs font-mono"
            >
              {integrations?.google_calendar.connected ? (
                <span className="inline-flex items-center gap-1 text-sage-text">
                  <CheckCircle2 className="w-3.5 h-3.5" /> GCal Connected
                </span>
              ) : (
                "Connect Google Calendar (OAuth2)"
              )}
            </button>
            <button
              onClick={() => void handleSyncGCal()}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Push to &ldquo;Student OS&rdquo; Calendar
            </button>
            <button
              onClick={() => void handleRunEscalatingReminders()}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded border border-line bg-canvas hover:bg-subtle text-xs font-mono"
            >
              <BellRing className="w-3.5 h-3.5" /> Run 14d/7d/48h Reminder Sweep
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {templates.map((tpl) => (
            <div
              key={tpl.filename}
              className="p-4 rounded-lg border border-line bg-canvas flex flex-col justify-between space-y-3"
            >
              <div className="space-y-1">
                <p className="font-mono text-[11px] text-accent font-semibold">
                  {tpl.nodes_count} n8n nodes
                </p>
                <p className="font-medium text-xs leading-snug">{tpl.name}</p>
              </div>
              <button
                onClick={() => downloadWorkflowJson(tpl)}
                className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded border border-line bg-paper hover:border-accent text-[11px] font-mono"
              >
                <Download className="w-3.5 h-3.5" /> Download .json
              </button>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
