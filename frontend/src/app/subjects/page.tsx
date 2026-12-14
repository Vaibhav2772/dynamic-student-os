"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  Calculator,
  CheckCircle2,
  FolderOpen,
  Plus,
  ShieldAlert,
} from "lucide-react";
import { api, formatLocalISODate, notifyWorkspaceUpdated } from "@/lib/api";
import type {
  SGPACalculationResponse,
  SubjectAttendanceStats,
  SubjectSummary,
} from "@/lib/types";

const GRADES = ["O", "A+", "A", "B+", "B", "C", "P"];

export default function SubjectsHubPage() {
  const [subjects, setSubjects] = useState<SubjectSummary[]>([]);
  const [attendance, setAttendance] = useState<SubjectAttendanceStats[]>([]);
  const [sgpa, setSgpa] = useState<SGPACalculationResponse | null>(null);
  const [simOverrides, setSimOverrides] = useState<
    Record<number, { internal_marks?: number; target_grade?: string }>
  >({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Add Subject Form
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [credits, setCredits] = useState("4");
  const [isElective, setIsElective] = useState(false);

  // Ad-hoc attendance form
  const [attSubId, setAttSubId] = useState<number>(0);
  const [attDate, setAttDate] = useState(() => formatLocalISODate());
  const [attStatus, setAttStatus] = useState<"attended" | "missed" | "cancelled">(
    "attended"
  );

  const loadAll = useCallback(async () => {
    setErrorMsg(null);
    try {
      const [subs, att, sgpaRes] = await Promise.all([
        api.getSubjects(false),
        api.getAttendanceSummary(true),
        api.calculateSGPA(),
      ]);
      setSubjects(subs);
      setAttendance(att);
      setSgpa(sgpaRes);
      if (subs.length > 0) {
        const firstEnrolled = subs.find((s) => s.is_enrolled) ?? subs[0];
        setAttSubId((prev) =>
          prev && subs.some((s) => s.id === prev && s.is_enrolled) ? prev : firstEnrolled.id
        );
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load subjects");
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateSubject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!code.trim() || !name.trim()) return;
    setErrorMsg(null);
    try {
      await api.createSubject({
        code: code.trim().toUpperCase(),
        name: name.trim(),
        credits: Number(credits) || 4.0,
        is_elective: isElective,
        is_enrolled: true,
      });
      setCode("");
      setName("");
      notifyWorkspaceUpdated();
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not create subject");
    }
  };

  const handleLogAdhocAttendance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!attSubId) return;
    setErrorMsg(null);
    try {
      await api.logAttendance({
        subject_id: attSubId,
        class_date: attDate,
        slot_id: null,
        status: attStatus,
      });
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to log attendance");
    }
  };

  const handleSimulateChange = async (
    subjectId: number,
    field: "internal_marks" | "target_grade",
    value: number | string
  ) => {
    const next = {
      ...simOverrides,
      [subjectId]: {
        ...simOverrides[subjectId],
        [field]: value,
      },
    };
    setSimOverrides(next);

    const payload = Object.entries(next).map(([id, vals]) => ({
      subject_id: Number(id),
      ...vals,
    }));

    try {
      const updated = await api.calculateSGPA(payload);
      setSgpa(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "SGPA calculation error");
    }
  };

  const persistGradeTargets = async () => {
    try {
      await Promise.all(
        Object.entries(simOverrides).map(([id, vals]) =>
          api.updateSubject(Number(id), vals)
        )
      );
      setSimOverrides({});
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save marks/targets");
    }
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-line pb-6">
        <div>
          <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
            Module 4 · Syllabus Progress, Local Vault, Attendance &amp; SGPA
          </p>
          <h1 className="font-serif text-3xl font-bold mt-1">
            Subject Hub &amp; Academic Calculators
          </h1>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3.5 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-sm">
          {errorMsg}
        </div>
      )}

      {/* Add Subject Bar */}
      <form
        onSubmit={handleCreateSubject}
        className="p-4 rounded-xl border border-line bg-paper grid grid-cols-1 sm:grid-cols-6 gap-3 items-end"
      >
        <div>
          <label className="block text-[11px] font-mono text-muted mb-1">Code</label>
          <input
            type="text"
            placeholder="CS305"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="w-full px-3 py-1.5 rounded border border-line bg-canvas font-mono text-sm"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block text-[11px] font-mono text-muted mb-1">
            Subject Title
          </label>
          <input
            type="text"
            placeholder="Computer Networks"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full px-3 py-1.5 rounded border border-line bg-canvas text-sm"
          />
        </div>
        <div>
          <label className="block text-[11px] font-mono text-muted mb-1">Credits</label>
          <input
            type="number"
            step="0.5"
            min="0"
            max="10"
            value={credits}
            onChange={(e) => setCredits(e.target.value)}
            className="w-full px-3 py-1.5 rounded border border-line bg-canvas font-mono text-sm"
          />
        </div>
        <label className="flex items-center gap-2 text-xs font-mono py-2 cursor-pointer">
          <input
            type="checkbox"
            checked={isElective}
            onChange={(e) => setIsElective(e.target.checked)}
            className="accent-[#B23A2E]"
          />
          Elective Course
        </label>
        <button
          type="submit"
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase tracking-wider"
        >
          <Plus className="w-4 h-4" /> Add Subject
        </button>
      </form>

      {/* Subject Cards Grid */}
      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        {subjects.map((sub) => (
          <Link
            key={sub.id}
            href={`/subjects/${sub.id}`}
            className={`p-5 rounded-xl border border-line bg-paper hover:border-accent transition flex flex-col justify-between space-y-4 ${
              !sub.is_enrolled ? "opacity-60" : ""
            }`}
          >
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-accent-soft text-accent">
                  {sub.code}
                </span>
                <div className="flex items-center gap-1.5 text-[11px] font-mono text-muted">
                  <span>{sub.credits} Cr</span>
                  <span>·</span>
                  <span>{sub.is_elective ? "Elective" : "Core"}</span>
                </div>
              </div>
              <h2 className="font-serif text-lg font-bold leading-snug flex items-start justify-between gap-2">
                <span>{sub.name}</span>
                <ArrowUpRight className="w-4 h-4 text-muted shrink-0 mt-1" />
              </h2>
            </div>

            <div className="space-y-3">
              <div>
                <div className="flex justify-between text-xs font-mono mb-1">
                  <span className="text-muted">Syllabus Progress</span>
                  <span className="font-semibold">{sub.completion_pct}%</span>
                </div>
                <div className="w-full h-2 rounded-full bg-subtle overflow-hidden">
                  <div
                    className="h-full bg-accent"
                    style={{ width: `${Math.min(100, sub.completion_pct)}%` }}
                  />
                </div>
                <p className="text-[11px] font-mono text-muted mt-1">
                  PYQ-Weighted: {sub.weighted_completion_pct}% ({sub.completed_topics}/
                  {sub.total_topics} topics)
                </p>
              </div>

              <div className="pt-3 border-t border-line flex items-center justify-between text-xs font-mono">
                <span className="inline-flex items-center gap-1 text-muted">
                  <FolderOpen className="w-3.5 h-3.5" /> {sub.materials_count} Vault files
                </span>
                <span
                  className={`px-2 py-0.5 rounded font-semibold ${
                    sub.recovery_classes_needed && sub.recovery_classes_needed > 0
                      ? "bg-crimson-bg text-crimson-text"
                      : sub.safe_skips > 0
                      ? "bg-sage-bg text-sage-text"
                      : "bg-amber-bg text-amber-text"
                  }`}
                >
                  Att: {sub.attendance_pct}%
                </span>
              </div>
            </div>
          </Link>
        ))}
      </section>

      {/* Attendance & Safe-Skip Tracker + Ad-hoc Logger */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-line pb-4">
          <div>
            <p className="text-xs font-mono uppercase text-muted">
              Exact Decimal Precision · Ad-Hoc &amp; Slotted Check-Ins
            </p>
            <h2 className="font-serif text-xl font-bold mt-0.5">
              Attendance &amp; Safe-Skip Ledger
            </h2>
          </div>

          <form
            onSubmit={handleLogAdhocAttendance}
            className="flex flex-wrap items-center gap-2"
          >
            <select
              value={attSubId}
              onChange={(e) => setAttSubId(Number(e.target.value))}
              className="px-2.5 py-1.5 rounded border border-line bg-canvas text-xs font-mono"
            >
              {subjects
                .filter((s) => s.is_enrolled)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code}
                  </option>
                ))}
            </select>
            <input
              type="date"
              value={attDate}
              onChange={(e) => setAttDate(e.target.value)}
              className="px-2.5 py-1.5 rounded border border-line bg-canvas text-xs font-mono"
            />
            <select
              value={attStatus}
              onChange={(e) =>
                setAttStatus(e.target.value as "attended" | "missed" | "cancelled")
              }
              className="px-2.5 py-1.5 rounded border border-line bg-canvas text-xs font-mono"
            >
              <option value="attended">Attended</option>
              <option value="missed">Missed</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <button
              type="submit"
              className="px-3 py-1.5 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono"
            >
              Log Ad-Hoc Class
            </button>
          </form>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-line font-mono text-muted uppercase">
                <th className="py-2 pr-3">Subject</th>
                <th className="py-2 pr-3">Attended / Conducted</th>
                <th className="py-2 pr-3">Cancelled</th>
                <th className="py-2 pr-3">Current %</th>
                <th className="py-2">Safe-Skip / Recovery Verdict</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {attendance.map((a) => (
                <tr key={a.subject_id}>
                  <td className="py-3 pr-3">
                    <span className="font-mono font-bold text-accent mr-2">
                      {a.subject_code}
                    </span>
                    <span className="font-medium">{a.subject_name}</span>
                  </td>
                  <td className="py-3 pr-3 font-mono">
                    {a.attended} / {a.conducted}
                  </td>
                  <td className="py-3 pr-3 font-mono text-muted">{a.cancelled}</td>
                  <td className="py-3 pr-3 font-mono font-bold">{a.attendance_pct}%</td>
                  <td className="py-3">
                    {a.is_above_threshold ? (
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded font-mono font-semibold ${
                          a.safe_skips > 0
                            ? "bg-sage-bg text-sage-text"
                            : "bg-amber-bg text-amber-text"
                        }`}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        {a.safe_skips > 0
                          ? `Safe to skip ${a.safe_skips} class${a.safe_skips > 1 ? "es" : ""}`
                          : `Exact threshold (${a.threshold_pct}%) — 0 skips`}
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded font-mono font-semibold bg-crimson-bg text-crimson-text">
                        <ShieldAlert className="w-3.5 h-3.5" />
                        {a.can_recover && a.recovery_classes_needed !== null
                          ? `Attend next ${a.recovery_classes_needed} consecutive classes to reach ${a.threshold_pct}%`
                          : "Cannot reach 100% threshold after missed class"}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* SGPA & "What Do I Need?" End-Sem Calculator */}
      {sgpa && (
        <section className="p-6 rounded-xl border border-line bg-paper space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line pb-4">
            <div className="flex items-center gap-2.5">
              <Calculator className="w-5 h-5 text-accent" />
              <div>
                <p className="text-xs font-mono uppercase text-muted">
                  Interactive What-If Grade Planner
                </p>
                <h2 className="font-serif text-xl font-bold">
                  SGPA &amp; &ldquo;What Do I Need in End-Sem?&rdquo; Calculator
                </h2>
              </div>
            </div>

            <div className="flex items-center gap-4">
              <div className="px-4 py-2 rounded-lg border border-line bg-canvas text-right">
                <p className="text-[10px] font-mono uppercase text-muted">Target SGPA</p>
                <p className="font-serif text-xl font-bold text-accent">
                  {sgpa.target_sgpa.toFixed(2)}
                </p>
              </div>
              <div className="px-4 py-2 rounded-lg border border-line bg-canvas text-right">
                <p className="text-[10px] font-mono uppercase text-muted">
                  Current Pace SGPA
                </p>
                <p className="font-serif text-xl font-bold">
                  {sgpa.projected_sgpa_at_current_pace.toFixed(2)}
                </p>
              </div>
              {Object.keys(simOverrides).length > 0 && (
                <button
                  onClick={() => void persistGradeTargets()}
                  className="px-3.5 py-2 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono"
                >
                  Save Changes
                </button>
              )}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-line font-mono text-muted uppercase">
                  <th className="py-2 pr-3">Subject</th>
                  <th className="py-2 pr-3">Credits</th>
                  <th className="py-2 pr-3">Internal Marks</th>
                  <th className="py-2 pr-3">Target Grade</th>
                  <th className="py-2 pr-3">Required End-Sem</th>
                  <th className="py-2">Feasibility</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {sgpa.subjects.map((row) => (
                  <tr key={row.subject_id}>
                    <td className="py-3 pr-3">
                      <span className="font-mono font-bold text-accent mr-1.5">
                        {row.subject_code}
                      </span>
                      {row.subject_name}
                    </td>
                    <td className="py-3 pr-3 font-mono">{row.credits}</td>
                    <td className="py-3 pr-3 font-mono">
                      <input
                        type="number"
                        step="0.5"
                        min={0}
                        max={row.internal_max_marks}
                        value={
                          simOverrides[row.subject_id]?.internal_marks ??
                          row.internal_marks
                        }
                        onChange={(e) =>
                          void handleSimulateChange(
                            row.subject_id,
                            "internal_marks",
                            Number(e.target.value)
                          )
                        }
                        className="w-20 px-2 py-1 rounded border border-line bg-canvas font-mono text-xs"
                      />{" "}
                      / {row.internal_max_marks}
                    </td>
                    <td className="py-3 pr-3">
                      <select
                        value={
                          simOverrides[row.subject_id]?.target_grade ?? row.target_grade
                        }
                        onChange={(e) =>
                          void handleSimulateChange(
                            row.subject_id,
                            "target_grade",
                            e.target.value
                          )
                        }
                        className="px-2.5 py-1 rounded border border-line bg-canvas font-mono text-xs"
                      >
                        {GRADES.map((g) => (
                          <option key={g} value={g}>
                            {g}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-3 pr-3 font-mono font-bold">
                      {row.required_end_sem_marks} / {row.end_sem_max_marks} (
                      {row.required_end_sem_pct}%)
                    </td>
                    <td className="py-3">
                      {row.is_achievable ? (
                        <span className="px-2.5 py-1 rounded bg-sage-bg text-sage-text font-mono font-semibold">
                          Achievable (Pace: {row.projected_grade_at_current_pace})
                        </span>
                      ) : (
                        <span className="px-2.5 py-1 rounded bg-crimson-bg text-crimson-text font-mono font-semibold">
                          Exceeds Max ({row.end_sem_max_marks})
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
