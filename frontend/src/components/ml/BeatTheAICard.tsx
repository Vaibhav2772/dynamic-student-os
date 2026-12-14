"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, BrainCircuit, Flame, Trophy } from "lucide-react";
import { api } from "@/lib/api";
import type { BeatTheAIToday } from "@/lib/types";

interface BeatTheAICardProps {
  compact?: boolean;
}

export function BeatTheAICard({ compact = false }: BeatTheAICardProps) {
  const [data, setData] = useState<BeatTheAIToday | null>(null);

  const refresh = useCallback(async () => {
    try {
      const res = await api.getBeatAIToday();
      setData(res);
    } catch {
      // ignore if backend unavailable
    }
  }, []);

  useEffect(() => {
    void refresh();
    const handler = () => void refresh();
    window.addEventListener("student-os:session-logged", handler);
    return () => window.removeEventListener("student-os:session-logged", handler);
  }, [refresh]);

  if (!data) {
    return null;
  }

  return (
    <section
      className={`rounded-xl border bg-paper space-y-3.5 ${
        data.beat_ai_won ? "border-sage-text/50" : "border-accent/40"
      } ${compact ? "p-5" : "p-6"}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-0.5">
          <p className="text-[11px] font-mono uppercase tracking-wider text-accent font-semibold inline-flex items-center gap-1.5">
            <BrainCircuit className="w-3.5 h-3.5" />
            Beat the AI Challenge · {data.is_holiday ? "Holiday Mode" : `${data.day_type} day`}
          </p>
          <h2 className="font-serif text-xl font-bold">{data.headline}</h2>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-amber-bg text-amber-text font-mono text-xs font-semibold">
            <Flame className="w-3.5 h-3.5" />
            {data.win_streak}-day streak
          </span>
          {data.beat_ai_won && (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-sage-bg text-sage-text font-mono text-xs font-semibold">
              <Trophy className="w-3.5 h-3.5" /> Won Today
            </span>
          )}
        </div>
      </div>

      {/* Live Progress Bar */}
      <div className="space-y-1.5">
        <div className="flex justify-between text-xs font-mono">
          <span>
            Logged: <strong>{data.logged_study_hours.toFixed(2)}h</strong>
          </span>
          <span>
            AI Target: <strong>{data.predicted_study_hours.toFixed(2)}h</strong> ({data.progress_pct}
            %)
          </span>
        </div>
        <div className="w-full h-3 rounded-full bg-subtle overflow-hidden">
          <div
            className={`h-full transition-all duration-300 ${
              data.beat_ai_won ? "bg-sage-text" : "bg-accent"
            }`}
            style={{ width: `${Math.min(100, data.progress_pct)}%` }}
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono text-muted pt-1">
        <span>
          Optimal Focus Block (Model D):{" "}
          <strong className="text-ink">{data.recommended_block_mins} mins</strong>
        </span>
        <Link
          href="/ml-insights"
          className="inline-flex items-center gap-1 text-accent hover:underline"
        >
          Peak Focus Heatmap &amp; ML Insights <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>
    </section>
  );
}
