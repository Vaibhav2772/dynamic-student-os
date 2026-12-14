"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Check, Pause, Play, RotateCcw, Square, Timer } from "lucide-react";
import { api } from "@/lib/api";
import type { SubjectSummary } from "@/lib/types";

export function FocusTimerBar() {
  const [subjects, setSubjects] = useState<SubjectSummary[]>([]);
  const [subjectId, setSubjectId] = useState<string>("");
  const [taskType, setTaskType] = useState<string>("revision");
  const [plannedMins, setPlannedMins] = useState<number>(45);
  const [remainingSecs, setRemainingSecs] = useState<number>(45 * 60);
  const [running, setRunning] = useState(false);
  const [startedAtIso, setStartedAtIso] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const runningOrDirtyRef = useRef(false);

  useEffect(() => {
    runningOrDirtyRef.current = running || Boolean(startedAtIso);
  }, [running, startedAtIso]);

  const loadSubjectsAndBlock = useCallback(() => {
    void Promise.all([api.getSubjects(true), api.getBeatAIToday()])
      .then(([subs, beat]) => {
        setSubjects(subs);
        setSubjectId((prev) => {
          if (prev && subs.some((s) => String(s.id) === prev)) return prev;
          return subs.length > 0 ? String(subs[0].id) : "";
        });
        if (!runningOrDirtyRef.current && beat.recommended_block_mins >= 20) {
          setPlannedMins(beat.recommended_block_mins);
          setRemainingSecs(beat.recommended_block_mins * 60);
        }
      })
      .catch(() => {
        // Backend offline or empty workspace — keep timer functional with defaults
      });
  }, []);

  useEffect(() => {
    loadSubjectsAndBlock();
    const onUpdate = () => loadSubjectsAndBlock();
    window.addEventListener("student-os:workspace-updated", onUpdate);
    return () => window.removeEventListener("student-os:workspace-updated", onUpdate);
  }, [loadSubjectsAndBlock]);

  const persistSession = useCallback(
    async (completedWithoutEarlyExit: boolean, elapsedSecs: number) => {
      setSaving(true);
      try {
        const actualMins = Math.max(
          1,
          completedWithoutEarlyExit
            ? plannedMins
            : Math.round((elapsedSecs / 60) * 10) / 10
        );
        const res = await api.logStudySession({
          subject_id: subjectId ? Number(subjectId) : null,
          task_type: taskType,
          planned_mins: plannedMins,
          actual_mins: actualMins,
          completed_without_early_exit: completedWithoutEarlyExit,
          started_at: startedAtIso ?? undefined,
          ended_at: new Date().toISOString(),
        });
        setToast(
          completedWithoutEarlyExit
            ? `Logged ${actualMins}m · Models B/C/D updated (Next optimal: ${res.updated_optimal_block_mins}m)`
            : `Early exit (${actualMins}m) logged · Peak Focus updated`
        );
        setTimeout(() => setToast(null), 5000);
        window.dispatchEvent(new CustomEvent("student-os:session-logged"));
      } catch {
        setToast("Could not sync timer session to backend.");
        setTimeout(() => setToast(null), 4000);
      } finally {
        setSaving(false);
      }
    },
    [plannedMins, subjectId, taskType, startedAtIso]
  );

  useEffect(() => {
    if (!running) {
      if (intervalRef.current) clearInterval(intervalRef.current);
      return;
    }
    intervalRef.current = setInterval(() => {
      setRemainingSecs((prev) => {
        if (prev <= 1) {
          setRunning(false);
          void persistSession(true, plannedMins * 60);
          return plannedMins * 60;
        }
        return prev - 1;
      });
    }, 1000);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [running, plannedMins, persistSession]);

  const handleDurationChange = (mins: number) => {
    if (running) return;
    setPlannedMins(mins);
    setRemainingSecs(mins * 60);
    setStartedAtIso(null);
  };

  const handleStartPause = () => {
    if (!running && !startedAtIso) {
      setStartedAtIso(new Date().toISOString());
    }
    setRunning((r) => !r);
  };

  const handleFinishNow = async (completedCleanly: boolean) => {
    setRunning(false);
    const elapsed = Math.max(60, plannedMins * 60 - remainingSecs);
    await persistSession(completedCleanly, elapsed);
    setRemainingSecs(plannedMins * 60);
    setStartedAtIso(null);
  };

  const handleReset = () => {
    setRunning(false);
    setRemainingSecs(plannedMins * 60);
    setStartedAtIso(null);
  };

  const mm = String(Math.floor(remainingSecs / 60)).padStart(2, "0");
  const ss = String(remainingSecs % 60).padStart(2, "0");
  const isDirty = running || remainingSecs < plannedMins * 60;

  return (
    <div className="sticky top-0 z-20 border-b border-line bg-paper/95 backdrop-blur px-4 sm:px-8 py-2.5">
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 font-mono text-xs font-semibold text-accent">
            <Timer className="w-4 h-4" />
            <span className="text-base tracking-tight text-ink font-bold">
              {mm}:{ss}
            </span>
          </span>

          <select
            value={subjectId}
            onChange={(e) => setSubjectId(e.target.value)}
            disabled={running}
            className="px-2 py-1 rounded border border-line bg-canvas text-xs font-mono max-w-[140px]"
            aria-label="Focus subject"
          >
            <option value="">General Study</option>
            {subjects.map((s) => (
              <option key={s.id} value={String(s.id)}>
                {s.code}
              </option>
            ))}
          </select>

          <select
            value={taskType}
            onChange={(e) => setTaskType(e.target.value)}
            disabled={running}
            className="px-2 py-1 rounded border border-line bg-canvas text-xs font-mono"
            aria-label="Task type"
          >
            <option value="revision">Revision</option>
            <option value="pyq_practice">PYQ</option>
            <option value="assignment">Assignment</option>
            <option value="lab">Lab</option>
            <option value="micro">Micro</option>
          </select>

          <div className="hidden sm:flex items-center gap-1">
            {[25, 45, 60].map((m) => (
              <button
                key={m}
                type="button"
                disabled={running}
                onClick={() => handleDurationChange(m)}
                className={`px-2 py-0.5 rounded text-[11px] font-mono border transition ${
                  plannedMins === m
                    ? "bg-accent text-white border-accent"
                    : "bg-canvas border-line text-muted hover:text-ink"
                }`}
              >
                {m}m
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {toast && (
            <span className="text-[11px] font-mono px-2.5 py-1 rounded bg-sage-bg text-sage-text">
              {toast}
            </span>
          )}

          <button
            type="button"
            onClick={handleStartPause}
            disabled={saving}
            className="inline-flex items-center gap-1 px-3 py-1 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono"
          >
            {running ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            {running ? "Pause" : "Focus"}
          </button>

          <button
            type="button"
            disabled={saving}
            onClick={() => void handleFinishNow(true)}
            title="Log completed focus block to River online models"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-sage-text/40 bg-sage-bg text-sage-text text-xs font-mono"
          >
            <Check className="w-3.5 h-3.5" /> Log Done
          </button>

          {isDirty && (
            <>
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleFinishNow(false)}
                title="Stop early and record early-exit signal"
                className="inline-flex items-center gap-1 px-2 py-1 rounded border border-amber-text/40 bg-amber-bg text-amber-text text-xs font-mono"
              >
                <Square className="w-3 h-3" /> Early Exit
              </button>
              <button
                type="button"
                onClick={handleReset}
                className="p-1 rounded border border-line bg-canvas text-muted hover:text-ink"
                title="Reset timer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
