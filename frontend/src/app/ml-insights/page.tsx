"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BrainCircuit, Clock, RefreshCw, Sparkles, TrendingUp } from "lucide-react";
import { BeatTheAICard } from "@/components/ml/BeatTheAICard";
import { api } from "@/lib/api";
import type { MLInsights, StudySession } from "@/lib/types";

const DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const TOOLTIP_STYLE = {
  backgroundColor: "var(--bg-paper)",
  borderColor: "var(--border-line)",
  color: "var(--text-ink)",
  borderRadius: "8px",
  fontSize: "12px",
};

export default function MLInsightsPage() {
  const [insights, setInsights] = useState<MLInsights | null>(null);
  const [sessions, setSessions] = useState<StudySession[]>([]);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setErrorMsg(null);
    try {
      const [insRes, sessRes] = await Promise.all([
        api.getMLInsights(),
        api.getStudySessions(15),
      ]);
      setInsights(insRes);
      setSessions(sessRes);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load ML insights");
    }
  }, []);

  useEffect(() => {
    void loadData();
    const handler = () => void loadData();
    window.addEventListener("student-os:session-logged", handler);
    return () => window.removeEventListener("student-os:session-logged", handler);
  }, [loadData]);

  const handleReseed = async () => {
    setBusy(true);
    setStatusMsg(null);
    try {
      await api.seedSyntheticML(120);
      setStatusMsg("Re-trained 120-day cold-start baseline & River online pipelines.");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Synthetic seeding failed");
    } finally {
      setBusy(false);
    }
  };

  const handleNightlyRollover = async () => {
    setBusy(true);
    setStatusMsg(null);
    try {
      const res = await api.rolloverDayModelA();
      setStatusMsg(
        `Model A learn_one() completed for ${res.summary_date}: actual ${res.actual_study_hours}h (prediction updated ${res.predicted_before_learn}h → ${res.predicted_after_learn}h).`
      );
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Rollover learn failed");
    } finally {
      setBusy(false);
    }
  };

  // Index 7 x 24 heatmap cells cleanly for rendering
  const heatmapLookup = new Map<string, number>();
  insights?.peak_focus_heatmap.forEach((cell) => {
    heatmapLookup.set(`${cell.day_of_week}-${cell.hour_of_day}`, cell.focus_probability);
  });

  const historyChartData =
    insights?.beat_ai_today.history_14d.map((pt) => ({
      date: pt.summary_date.slice(5),
      actual: pt.total_study_hours,
      predicted: pt.predicted_study_hours,
      dayType: pt.day_type,
    })) ?? [];

  const hourlyCurveData =
    insights?.hourly_focus_curve.map((pt) => ({
      hour: pt.label,
      focusPct: Math.round(pt.avg_focus_probability * 100),
    })) ?? [];

  const subjectRatioData =
    insights?.subject_metrics.map((s) => ({
      code: s.subject_code,
      ratio: Number(s.time_estimation_ratio.toFixed(2)),
      blockMins: s.optimal_block_mins,
    })) ?? [];

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-line pb-6">
        <div>
          <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
            Module 5 · Hybrid scikit-learn Cold-Start + River Online Learning
          </p>
          <h1 className="font-serif text-3xl font-bold mt-1">
            ML Habit Engine &amp; Focus Analytics
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => void handleNightlyRollover()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-line bg-paper hover:bg-subtle text-xs font-mono"
          >
            <TrendingUp className="w-3.5 h-3.5 text-accent" />
            Run Model A learn_one()
          </button>
          <button
            onClick={() => void handleReseed()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Re-Seed 120-Day Baseline
          </button>
        </div>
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

      {/* Top Row: Beat-the-AI Challenge + Online Model Telemetry */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7">
          <BeatTheAICard />
        </div>

        <section className="lg:col-span-5 p-6 rounded-xl border border-line bg-paper space-y-3">
          <div className="flex items-center gap-2 border-b border-line pb-2.5">
            <BrainCircuit className="w-4 h-4 text-accent" />
            <h2 className="font-serif text-lg font-bold">
              River Online Pipelines &amp; Telemetry
            </h2>
          </div>
          {insights && (
            <div className="grid grid-cols-2 gap-2.5 text-xs font-mono">
              <div className="p-2.5 rounded bg-canvas border border-line">
                <p className="text-[10px] text-muted uppercase">Baseline Days</p>
                <p className="text-base font-bold mt-0.5">
                  {insights.model_metadata.synthetic_days ?? 120}d
                </p>
              </div>
              <div className="p-2.5 rounded bg-canvas border border-line">
                <p className="text-[10px] text-muted uppercase">Sklearn MAE / Acc</p>
                <p className="text-base font-bold mt-0.5">
                  {insights.model_metadata.sklearn_baseline_metrics?.study_hours_mae ?? "—"}h /{" "}
                  {Math.round(
                    (insights.model_metadata.sklearn_baseline_metrics?.peak_focus_accuracy ?? 0) *
                      100
                  )}
                  %
                </p>
              </div>
              <div className="col-span-2 p-2.5 rounded bg-canvas border border-line flex items-center justify-between">
                <span className="text-[11px] text-muted">Online learn_one() Updates</span>
                <span className="font-semibold">
                  A:{insights.model_metadata.online_updates?.model_a ?? 0} · B:
                  {insights.model_metadata.online_updates?.model_b ?? 0} · C:
                  {insights.model_metadata.online_updates?.model_c ?? 0} · D:
                  {insights.model_metadata.online_updates?.model_d ?? 0}
                </span>
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Model A: 14-Day Predicted vs Actual Study Hours */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
        <div className="border-b border-line pb-3">
          <p className="text-[11px] font-mono uppercase text-muted">
            Model A · Beat the AI 14-Day Trajectory
          </p>
          <h2 className="font-serif text-xl font-bold">
            Predicted vs. Actual Daily Study Hours
          </h2>
        </div>

        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={historyChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis unit="h" tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelStyle={{ color: "var(--text-ink)", fontWeight: 600 }}
              />
              <Legend />
              <Bar dataKey="actual" name="Actual Study (h)" fill="#B23A2E" radius={[4, 4, 0, 0]} />
              <Line
                type="monotone"
                dataKey="predicted"
                name="AI Predicted (h)"
                stroke="#275E43"
                strokeWidth={2.5}
                dot={{ r: 3 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </section>

      {/* Model C: Non-Monotonic Peak Focus Curve + 7x24 Heatmap */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
          <div>
            <p className="text-[11px] font-mono uppercase text-muted">
              Model C · OneHot + Cyclical Harmonic LogisticRegression
            </p>
            <h2 className="font-serif text-xl font-bold">
              Peak Focus Window Curve &amp; 7&times;24 Heatmap
            </h2>
          </div>
          {insights && (
            <div className="flex flex-wrap gap-1.5">
              {insights.top_focus_windows.map((win) => (
                <span
                  key={win}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sage-bg text-sage-text text-xs font-mono font-semibold"
                >
                  <Sparkles className="w-3 h-3" /> {win}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={hourlyCurveData}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
              <XAxis dataKey="hour" interval={2} tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelStyle={{ color: "var(--text-ink)", fontWeight: 600 }}
              />
              <Area
                type="monotone"
                dataKey="focusPct"
                name="Completion Probability (%)"
                stroke="#B23A2E"
                fill="#B23A2E"
                fillOpacity={0.2}
                strokeWidth={2}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        {/* 7x24 Editorial Heatmap Grid */}
        <div className="overflow-x-auto">
          <div className="min-w-[680px] space-y-1">
            <div className="grid grid-cols-[44px_repeat(24,minmax(0,1fr))] gap-1 text-[10px] font-mono text-muted text-center">
              <span />
              {Array.from({ length: 24 }, (_, h) => (
                <span key={h}>{h % 3 === 0 ? `${h}h` : ""}</span>
              ))}
            </div>
            {DAY_SHORT.map((dayName, dow) => (
              <div
                key={dayName}
                className="grid grid-cols-[44px_repeat(24,minmax(0,1fr))] gap-1 items-center"
              >
                <span className="text-[11px] font-mono text-muted">{dayName}</span>
                {Array.from({ length: 24 }, (_, h) => {
                  const prob = heatmapLookup.get(`${dow}-${h}`) ?? 0.5;
                  const pct = Math.round(prob * 100);
                  const opacity = Math.max(0.12, Math.min(0.95, prob));
                  return (
                    <div
                      key={h}
                      title={`${dayName} ${String(h).padStart(2, "0")}:00 — ${pct}% focus completion`}
                      className="h-5 rounded-sm border border-line/40"
                      style={{
                        backgroundColor:
                          prob >= 0.68
                            ? `rgba(39, 94, 67, ${opacity})`
                            : prob >= 0.48
                            ? `rgba(178, 58, 46, ${opacity * 0.65})`
                            : `rgba(138, 79, 14, ${opacity * 0.45})`,
                      }}
                    />
                  );
                })}
              </div>
            ))}
          </div>
          <p className="text-[11px] font-mono text-muted mt-2">
            Green cells = high probability of finishing uninterrupted sessions (auto-prioritized by
            Scheduler). Hover any cell for exact hour probability.
          </p>
        </div>
      </section>

      {/* Models B & D: Time-Estimation Corrector + Optimal Block Size + Slippage Risk */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="border-b border-line pb-3">
            <p className="text-[11px] font-mono uppercase text-muted">
              Models B &amp; D · Clipped [0.3, 3.0] Ratio &amp; Adaptive Block Size
            </p>
            <h2 className="font-serif text-xl font-bold">
              Time-Estimation Bias &amp; Optimal Focus Blocks
            </h2>
          </div>

          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={subjectRatioData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
                <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                <YAxis domain={[0.5, 1.8]} tick={{ fontSize: 11 }} />
                <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelStyle={{ color: "var(--text-ink)", fontWeight: 600 }}
              />
                <ReferenceLine y={1.0} stroke="#275E43" strokeDasharray="4 4" />
                <Bar
                  dataKey="ratio"
                  name="Actual / Planned Ratio"
                  fill="#B23A2E"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="space-y-1.5 text-xs">
            {insights?.subject_metrics.map((s) => (
              <div
                key={s.subject_id}
                className="p-2.5 rounded border border-line bg-canvas flex items-center justify-between font-mono"
              >
                <span>
                  <strong className="text-accent">{s.subject_code}</strong> · {s.subject_name}
                </span>
                <span>
                  {s.time_estimation_ratio.toFixed(2)}x ·{" "}
                  <strong>{s.optimal_block_mins}m</strong> block
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="flex items-center justify-between border-b border-line pb-3">
            <div>
              <p className="text-[11px] font-mono uppercase text-muted">
                Model D · Exam Readiness &amp; Slippage Forecast
              </p>
              <h2 className="font-serif text-xl font-bold">Syllabus Slippage Risk</h2>
            </div>
            <Link
              href="/calendar"
              className="text-xs font-mono text-accent hover:underline"
            >
              Open Crunch Mode →
            </Link>
          </div>

          {!insights || insights.slippage_risks.length === 0 ? (
            <p className="text-sm text-muted">No upcoming exams within the next 21 days.</p>
          ) : (
            <div className="space-y-2.5">
              {insights.slippage_risks.map((sr) => (
                <div
                  key={sr.event_id}
                  className="p-3.5 rounded-lg border border-line bg-canvas space-y-1.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">
                      <strong className="font-mono text-accent mr-1.5">
                        {sr.subject_code}
                      </strong>
                      {sr.exam_title}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded font-mono font-semibold ${
                        sr.risk_level === "critical" || sr.risk_level === "high"
                          ? "bg-crimson-bg text-crimson-text"
                          : sr.risk_level === "moderate"
                          ? "bg-amber-bg text-amber-text"
                          : "bg-sage-bg text-sage-text"
                      }`}
                    >
                      {sr.slippage_risk_pct}% risk
                    </span>
                  </div>
                  <p className="font-mono text-[11px] text-muted">
                    {sr.days_until_exam}d left · {sr.completion_pct}% done · Needs{" "}
                    {sr.remaining_corrected_hours}h (Model B adjusted) vs{" "}
                    {sr.predicted_capacity_hours}h capacity
                  </p>
                </div>
              ))}
            </div>
          )}

          {/* Recent Focus Sessions */}
          <div className="pt-3 border-t border-line space-y-2">
            <p className="text-xs font-mono uppercase text-muted flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5" /> Recent Focus Timer Sessions
            </p>
            {sessions.length === 0 ? (
              <p className="text-xs text-muted">
                Use the top Focus Timer bar to log sessions passively—every completion updates
                River Models B, C, and D immediately.
              </p>
            ) : (
              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                {sessions.map((sess) => (
                  <div
                    key={sess.id}
                    className="p-2 rounded border border-line bg-canvas flex items-center justify-between text-[11px] font-mono"
                  >
                    <span>
                      <strong>{sess.subject_code ?? "General"}</strong> · {sess.task_type} (
                      {sess.actual_mins}m / {sess.planned_mins}m)
                    </span>
                    <span
                      className={
                        sess.completed_without_early_exit
                          ? "text-sage-text"
                          : "text-amber-text"
                      }
                    >
                      {sess.completed_without_early_exit ? "Completed" : "Early Exit"}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
