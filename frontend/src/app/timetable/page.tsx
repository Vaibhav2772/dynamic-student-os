"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  ArrowRightLeft,
  Calendar,
  CheckCircle2,
  Filter,
  ListTodo,
  Plus,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  SunMedium,
  Trash2,
} from "lucide-react";
import { NoticeQuickDropCard } from "@/components/agents/NoticeQuickDropCard";
import { ReschedulerChatBar } from "@/components/agents/ReschedulerChatBar";
import { TimetableAIImporter } from "@/components/agents/TimetableAIImporter";
import { api, formatHHMM, formatLocalISODate, notifyWorkspaceUpdated } from "@/lib/api";
import type {
  AdaptiveDayRoutine,
  DayTimetable,
  MonthlyTask,
  SubjectSummary,
  TimetableSlot,
  UserProfile,
} from "@/lib/types";

const DAY_LABELS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export default function TimetableAndRoutinePage() {
  const [selectedDate, setSelectedDate] = useState(() => formatLocalISODate());
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [subjects, setSubjects] = useState<SubjectSummary[]>([]);
  const [allSlots, setAllSlots] = useState<TimetableSlot[]>([]);
  const [weekDays, setWeekDays] = useState<DayTimetable[]>([]);
  const [activeDay, setActiveDay] = useState<DayTimetable | null>(null);
  const [routine, setRoutine] = useState<AdaptiveDayRoutine | null>(null);
  const [tasks, setTasks] = useState<MonthlyTask[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // Elective & Batch enrollment state
  const [enrolledIds, setEnrolledIds] = useState<number[]>([]);
  const [labBatch, setLabBatch] = useState<string>("B1");

  // Move Block state
  const [moveTargetDate, setMoveTargetDate] = useState(() => formatLocalISODate());

  // Monthly Task form
  const [taskTitle, setTaskTitle] = useState("");
  const [taskSubId, setTaskSubId] = useState<string>("");
  const [taskHours, setTaskHours] = useState("2.0");
  const [taskDeadline, setTaskDeadline] = useState(() => formatLocalISODate());
  const [taskLoad, setTaskLoad] = useState<"heavy" | "medium" | "light">("medium");
  const [taskType, setTaskType] = useState<
    "assignment" | "lab" | "revision" | "pyq_practice" | "micro" | "project"
  >("revision");

  // New Slot form
  const [slotSubId, setSlotSubId] = useState<number>(0);
  const [slotDow, setSlotDow] = useState<number>(0);
  const [slotStart, setSlotStart] = useState("09:00");
  const [slotEnd, setSlotEnd] = useState("10:00");
  const [slotType, setSlotType] = useState<"lecture" | "lab" | "tutorial">("lecture");
  const [slotRoom, setSlotRoom] = useState("");
  const [slotBatch, setSlotBatch] = useState("");

  // Schedule Override form
  const [ovAction, setOvAction] = useState<
    "cancel" | "reschedule" | "room_change" | "holiday"
  >("cancel");
  const [ovSlotId, setOvSlotId] = useState<string>("");
  const [ovSubjectId, setOvSubjectId] = useState<string>("");
  const [ovNewStart, setOvNewStart] = useState("15:00");
  const [ovNewEnd, setOvNewEnd] = useState("16:00");
  const [ovNewRoom, setOvNewRoom] = useState("LH-302");
  const [ovReason, setOvReason] = useState("");

  const loadData = useCallback(async () => {
    setErrorMsg(null);
    try {
      const [prof, subs, slots, dayRes, weekRes, routineRes, tasksRes] =
        await Promise.all([
          api.getProfile(),
          api.getSubjects(false),
          api.getSlots(false, false),
          api.getDayTimetable(selectedDate),
          api.getWeekTimetable(selectedDate),
          api.getDayRoutine(selectedDate, true),
          api.getTasks(true),
        ]);
      setProfile(prof);
      setSubjects(subs);
      setAllSlots(slots);
      setActiveDay(dayRes);
      setWeekDays(weekRes);
      setRoutine(routineRes);
      setTasks(tasksRes);

      setEnrolledIds(subs.filter((s) => s.is_enrolled).map((s) => s.id));
      setLabBatch(prof.enrolled_lab_batch ?? "");
      if (subs.length > 0 && slotSubId === 0) {
        setSlotSubId(subs[0].id);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load schedule");
    }
  }, [selectedDate, slotSubId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRegenerateDay = async () => {
    try {
      const res = await api.generateDayRoutine(selectedDate);
      setRoutine(res);
      setStatusMsg(`Auto-scheduled ${selectedDate} (${res.day_weight} load profile).`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Auto-schedule failed");
    }
  };

  const handleRebalanceWeek = async () => {
    try {
      await api.generateWeekRoutine(selectedDate, true);
      setStatusMsg("Rebalanced 7-day adaptive schedule across monthly tasks.");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Week rebalance failed");
    }
  };

  const handleBlockStatus = async (
    blockId: number,
    status: "completed" | "skipped" | "planned"
  ) => {
    try {
      await api.updateBlock(blockId, { status });
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Block update failed");
    }
  };

  const handleMoveBlock = async (blockId: number) => {
    try {
      const moved = await api.moveBlock(blockId, moveTargetDate, "auto");
      setStatusMsg(
        `Moved "${moved.title}" to ${moved.schedule_date} (${formatHHMM(
          moved.start_time
        )}–${formatHHMM(moved.end_time)}).`
      );
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not relocate block");
    }
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!taskTitle.trim()) return;
    setErrorMsg(null);
    try {
      await api.createTask({
        title: taskTitle.trim(),
        subject_id: taskSubId ? Number(taskSubId) : null,
        estimated_hours: Number(taskHours) || 2.0,
        deadline: taskDeadline,
        cognitive_load: taskLoad,
        task_type: taskType,
      });
      setTaskTitle("");
      setStatusMsg("Added task to Monthly Allocator Pool — click Auto-Schedule to slice.");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Task creation failed");
    }
  };

  const handleSaveEnrollment = async () => {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.updateEnrollment(enrolledIds, labBatch.trim() ? labBatch.trim() : null);
      setStatusMsg("Elective & lab batch filter applied.");
      notifyWorkspaceUpdated();
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to update enrollment");
    }
  };

  const handleAddSlot = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.createSlot({
        subject_id: slotSubId,
        day_of_week: slotDow,
        start_time: `${slotStart}:00`,
        end_time: `${slotEnd}:00`,
        slot_type: slotType,
        room: slotRoom.trim() || null,
        batch_filter: slotBatch.trim() || null,
      });
      setStatusMsg("Added slot to master timetable.");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not create slot");
    }
  };

  const handleCreateOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const details: Record<string, unknown> = {};
      if (ovReason.trim()) details.reason = ovReason.trim();
      if (ovAction === "reschedule") {
        details.new_start_time = ovNewStart;
        details.new_end_time = ovNewEnd;
        if (ovNewRoom.trim()) details.new_room = ovNewRoom.trim();
      } else if (ovAction === "room_change") {
        details.new_room = ovNewRoom.trim();
      }

      await api.createOverride({
        override_date: selectedDate,
        slot_id: ovSlotId ? Number(ovSlotId) : null,
        subject_id: ovSubjectId ? Number(ovSubjectId) : null,
        action: ovAction,
        details,
        is_confirmed: true,
      });
      setStatusMsg(`Override (${ovAction}) applied and day routine recomputed.`);
      setOvReason("");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Override failed");
    }
  };

  const toggleSubjectEnrollment = (id: number) => {
    setEnrolledIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-line pb-6">
        <div>
          <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
            Modules 1 &amp; 2 · Smart Timetable &amp; Load-Aware Adaptive Routine
          </p>
          <h1 className="font-serif text-3xl font-bold mt-1">
            Timetable, Auto-Scheduler &amp; Task Pool
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Calendar className="w-4 h-4 text-muted" />
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="px-3 py-1.5 rounded-md border border-line bg-paper font-mono text-sm"
          />
          <button
            onClick={() => void handleRegenerateDay()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono"
          >
            <Sparkles className="w-3.5 h-3.5" /> Auto-Schedule Day
          </button>
          <button
            onClick={() => void handleRebalanceWeek()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-line bg-paper hover:bg-subtle text-xs font-mono"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Rebalance Week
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

      {/* Phase 3 Agno AI Productivity Row: Notice Quick-Drop & NL Rescheduler */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <NoticeQuickDropCard
          referenceDate={selectedDate}
          onApplied={async () => {
            await loadData();
          }}
        />
        <ReschedulerChatBar
          referenceDate={selectedDate}
          onScheduleUpdated={async () => {
            await loadData();
          }}
        />
      </div>

      {/* Collapsible Multimodal Timetable PDF/Image Importer */}
      <TimetableAIImporter
        onImported={async () => {
          await loadData();
        }}
      />

      {/* Dynamic Wake-Up Banner */}
      {activeDay && (
        <section className="p-6 rounded-xl border border-line bg-paper flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs uppercase px-2.5 py-0.5 rounded bg-subtle">
                {activeDay.day_name} · {activeDay.target_date}
              </span>
              <span
                className={`font-mono text-xs font-semibold px-2.5 py-0.5 rounded ${
                  activeDay.day_weight === "Heavy"
                    ? "bg-crimson-bg text-crimson-text"
                    : activeDay.day_weight === "Moderate"
                    ? "bg-amber-bg text-amber-text"
                    : "bg-sage-bg text-sage-text"
                }`}
              >
                {activeDay.day_weight} ({activeDay.active_class_hours}h classes ·{" "}
                {routine?.planned_study_hours ?? 0}h study)
              </span>
              {routine && routine.crunch_active_subjects.length > 0 && (
                <span className="font-mono text-xs font-semibold px-2.5 py-0.5 rounded bg-accent text-white">
                  Crunch Priority: {routine.crunch_active_subjects.join(", ")}
                </span>
              )}
            </div>
            <h2 className="font-serif text-xl font-bold">
              Dynamic Wake-Up &amp; Circadian Anchor
            </h2>
            <p className="text-sm text-muted">{activeDay.wake_up.explanation}</p>
          </div>

          <div className="flex items-center gap-5 px-5 py-4 rounded-lg border border-line bg-canvas shrink-0">
            <SunMedium className="w-7 h-7 text-accent" />
            <div>
              <p className="text-[11px] font-mono uppercase text-muted">
                Wake-Up Target (Buffer {profile?.wake_up_prep_buffer_mins ?? 45}m)
              </p>
              <p className="font-mono text-2xl font-bold">
                {formatHHMM(activeDay.wake_up.recommended_wake_up_time)}
              </p>
            </div>
          </div>
        </section>
      )}

      {/* Adaptive Daily Routine Timeline + Monthly Task Pool */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Adaptive Daily Timeline */}
        <section className="lg:col-span-7 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
            <div>
              <p className="text-[11px] font-mono uppercase text-muted">
                Classes + Mess Windows + Gap Micro-Tasks + Deep Work
              </p>
              <h3 className="font-serif text-xl font-bold">
                Adaptive Routine for {selectedDate}
              </h3>
            </div>
            <div className="flex items-center gap-1.5 text-xs font-mono">
              <span className="text-muted">Move target:</span>
              <input
                type="date"
                value={moveTargetDate}
                onChange={(e) => setMoveTargetDate(e.target.value)}
                className="px-2 py-1 rounded border border-line bg-canvas text-xs"
              />
            </div>
          </div>

          {!routine || routine.blocks.length === 0 ? (
            <p className="text-sm text-muted py-4">
              Click &ldquo;Auto-Schedule Day&rdquo; to generate conflict-free blocks.
            </p>
          ) : (
            <div className="space-y-2.5">
              {routine.blocks.map((blk) => {
                const badgeStyle =
                  blk.block_type === "class"
                    ? "bg-subtle text-ink"
                    : blk.block_type === "meal"
                    ? "bg-amber-bg text-amber-text"
                    : blk.block_type === "recovery"
                    ? "bg-sage-bg text-sage-text"
                    : "bg-accent-soft text-accent";
                const movable = !["class", "meal"].includes(blk.block_type);

                return (
                  <div
                    key={blk.id}
                    className={`p-3.5 rounded-lg border border-line bg-canvas flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      blk.status === "completed" || blk.status === "skipped"
                        ? "opacity-60"
                        : ""
                    }`}
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold">
                          {formatHHMM(blk.start_time)} – {formatHHMM(blk.end_time)}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase font-semibold ${badgeStyle}`}
                        >
                          {blk.block_type}
                        </span>
                        <span className="text-[11px] font-mono text-muted">
                          {blk.duration_mins}m
                        </span>
                      </div>
                      <p
                        className={`text-sm font-medium ${
                          blk.status === "completed" ? "line-through" : ""
                        }`}
                      >
                        {blk.title}
                      </p>
                      {blk.notes && (
                        <p className="text-[11px] font-mono text-muted">{blk.notes}</p>
                      )}
                    </div>

                    {movable && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          onClick={() =>
                            void handleBlockStatus(
                              blk.id,
                              blk.status === "completed" ? "planned" : "completed"
                            )
                          }
                          className="px-2 py-1 rounded border border-line bg-paper hover:border-sage-text text-xs font-mono inline-flex items-center gap-1"
                          title="Mark block completed"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5 text-sage-text" />
                          {blk.status === "completed" ? "Undo" : "Done"}
                        </button>
                        <button
                          onClick={() => void handleMoveBlock(blk.id)}
                          className="px-2 py-1 rounded border border-line bg-paper hover:border-accent text-xs font-mono inline-flex items-center gap-1"
                          title={`Move block to ${moveTargetDate}`}
                        >
                          <ArrowRightLeft className="w-3.5 h-3.5" /> Move
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* Monthly Task Allocator Pool */}
        <section className="lg:col-span-5 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="flex items-center gap-2 border-b border-line pb-3">
            <ListTodo className="w-4 h-4 text-accent" />
            <div>
              <p className="text-[11px] font-mono uppercase text-muted">
                Sliced Automatically Across Free &amp; Light Windows
              </p>
              <h3 className="font-serif text-xl font-bold">Monthly Task Pool</h3>
            </div>
          </div>

          <form onSubmit={handleCreateTask} className="space-y-2.5 text-xs">
            <input
              type="text"
              placeholder="Task title (e.g. Solve COA Cache Numericals)"
              value={taskTitle}
              onChange={(e) => setTaskTitle(e.target.value)}
              className="w-full px-3 py-2 rounded border border-line bg-canvas"
            />
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              <select
                value={taskSubId}
                onChange={(e) => setTaskSubId(e.target.value)}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="">General</option>
                {subjects
                  .filter((s) => s.is_enrolled)
                  .map((s) => (
                    <option key={s.id} value={String(s.id)}>
                      {s.code}
                    </option>
                  ))}
              </select>
              <input
                type="number"
                step="0.5"
                min="0.25"
                max="40"
                value={taskHours}
                onChange={(e) => setTaskHours(e.target.value)}
                placeholder="Hrs"
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              />
              <input
                type="date"
                value={taskDeadline}
                onChange={(e) => setTaskDeadline(e.target.value)}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              />
            </div>
            <div className="flex gap-2">
              <select
                value={taskLoad}
                onChange={(e) =>
                  setTaskLoad(e.target.value as "heavy" | "medium" | "light")
                }
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="heavy">Heavy Load</option>
                <option value="medium">Medium Load</option>
                <option value="light">Light / Micro</option>
              </select>
              <select
                value={taskType}
                onChange={(e) =>
                  setTaskType(
                    e.target.value as
                      | "assignment"
                      | "lab"
                      | "revision"
                      | "pyq_practice"
                      | "micro"
                      | "project"
                  )
                }
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="revision">Revision</option>
                <option value="pyq_practice">PYQ Practice</option>
                <option value="assignment">Assignment</option>
                <option value="lab">Lab</option>
                <option value="micro">Micro (Gap)</option>
                <option value="project">Project</option>
              </select>
              <button
                type="submit"
                className="flex-1 px-3 py-1.5 rounded bg-accent hover:bg-accent-hover text-white font-mono uppercase"
              >
                + Task
              </button>
            </div>
          </form>

          <div className="space-y-2 max-h-96 overflow-y-auto pr-1 pt-2 border-t border-line">
            {tasks.map((tk) => (
              <div
                key={tk.id}
                className={`p-3 rounded-lg border border-line bg-canvas flex items-center justify-between gap-2 text-xs ${
                  tk.status === "done" ? "opacity-55" : ""
                }`}
              >
                <label className="flex items-start gap-2 cursor-pointer min-w-0">
                  <input
                    type="checkbox"
                    checked={tk.status === "done"}
                    onChange={() =>
                      void api
                        .updateTask(tk.id, {
                          status: tk.status === "done" ? "todo" : "done",
                        })
                        .then(() => loadData())
                    }
                    className="mt-0.5 accent-[#B23A2E]"
                  />
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {tk.subject_code && (
                        <span className="font-mono font-bold text-accent">
                          {tk.subject_code}
                        </span>
                      )}
                      {tk.crunch_boosted && (
                        <span className="px-1.5 py-0.2 rounded bg-crimson-bg text-crimson-text font-mono text-[10px]">
                          CRUNCH
                        </span>
                      )}
                      <span
                        className={`font-medium truncate ${
                          tk.status === "done" ? "line-through" : ""
                        }`}
                      >
                        {tk.title}
                      </span>
                    </div>
                    <p className="font-mono text-[11px] text-muted mt-0.5">
                      {tk.completed_hours}/{tk.estimated_hours}h · {tk.cognitive_load} ·
                      due {tk.deadline}
                    </p>
                  </div>
                </label>

                <button
                  onClick={() => void api.deleteTask(tk.id).then(() => loadData())}
                  className="text-crimson-text p-1 shrink-0"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Weekly Class Strip */}
      <section className="space-y-3">
        <h3 className="font-serif text-lg font-bold">
          Weekly Class Grid (Enrolled Subjects &amp; Batch {labBatch || "All"})
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-7 gap-3">
          {weekDays.map((day) => {
            const isSelected = day.target_date === selectedDate;
            return (
              <div
                key={day.target_date}
                onClick={() => setSelectedDate(day.target_date)}
                className={`p-3.5 rounded-xl border cursor-pointer transition space-y-2.5 ${
                  isSelected
                    ? "border-accent bg-paper shadow-sm"
                    : "border-line bg-paper/70 hover:border-ink/40"
                }`}
              >
                <div className="flex items-center justify-between border-b border-line pb-2">
                  <div>
                    <p className="font-serif font-bold text-sm">{day.day_name.slice(0, 3)}</p>
                    <p className="font-mono text-[11px] text-muted">
                      {day.target_date.slice(5)}
                    </p>
                  </div>
                  <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-canvas border border-line">
                    Wake {formatHHMM(day.wake_up.recommended_wake_up_time)}
                  </span>
                </div>

                {day.slots.length === 0 ? (
                  <p className="text-xs text-muted font-mono py-2">Free / 0h</p>
                ) : (
                  <div className="space-y-1.5">
                    {day.slots.map((s, i) => (
                      <div
                        key={`${s.slot_id ?? "ex"}-${i}`}
                        className={`p-2 rounded border border-line bg-canvas text-xs space-y-0.5 ${
                          s.status === "cancelled" ? "line-through opacity-50" : ""
                        }`}
                      >
                        <div className="flex items-center justify-between font-mono text-[11px]">
                          <span className="font-bold text-accent">{s.subject_code}</span>
                          <span>{formatHHMM(s.start_time)}</span>
                        </div>
                        <p className="truncate text-[11px] text-muted">
                          {s.room ?? s.slot_type}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Elective & Lab Batch Enrollment Filter */}
        <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="flex items-center gap-2 border-b border-line pb-3">
            <Filter className="w-4 h-4 text-accent" />
            <h3 className="font-serif text-lg font-bold">
              Elective &amp; Lab Batch Filter
            </h3>
          </div>
          <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
            {subjects.map((sub) => (
              <label
                key={sub.id}
                className="flex items-center justify-between p-2.5 rounded-lg border border-line bg-canvas cursor-pointer"
              >
                <div className="flex items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={enrolledIds.includes(sub.id)}
                    onChange={() => toggleSubjectEnrollment(sub.id)}
                    className="accent-[#B23A2E]"
                  />
                  <span className="font-mono text-xs font-bold">{sub.code}</span>
                  <span className="text-sm">{sub.name}</span>
                </div>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-subtle">
                  {sub.is_elective ? "Elective" : "Core"}
                </span>
              </label>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <div className="flex items-center gap-2">
              <label className="text-xs font-mono text-muted">Lab Batch:</label>
              <input
                type="text"
                value={labBatch}
                onChange={(e) => setLabBatch(e.target.value)}
                placeholder="e.g. B1"
                className="px-2.5 py-1.5 rounded border border-line bg-canvas font-mono text-xs w-36"
              />
            </div>
            <button
              onClick={handleSaveEnrollment}
              className="px-4 py-2 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase tracking-wider"
            >
              Apply Enrollment Filter
            </button>
          </div>
        </section>

        {/* Date Schedule Overrides */}
        <section className="lg:col-span-6 p-6 rounded-xl border border-line bg-paper space-y-4">
          <div className="flex items-center gap-2 border-b border-line pb-3">
            <SlidersHorizontal className="w-4 h-4 text-accent" />
            <h3 className="font-serif text-lg font-bold">
              Date Override for {selectedDate}
            </h3>
          </div>

          <form onSubmit={handleCreateOverride} className="space-y-3 text-sm">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-mono text-muted mb-1">Action</label>
                <select
                  value={ovAction}
                  onChange={(e) =>
                    setOvAction(
                      e.target.value as "cancel" | "reschedule" | "room_change" | "holiday"
                    )
                  }
                  className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
                >
                  <option value="cancel">Cancel Class Slot</option>
                  <option value="reschedule">Reschedule / Extra Class</option>
                  <option value="room_change">Room Change</option>
                  <option value="holiday">Declare Full Holiday</option>
                </select>
              </div>

              {ovAction !== "holiday" && (
                <div>
                  <label className="block text-xs font-mono text-muted mb-1">
                    Target Day Slot
                  </label>
                  <select
                    value={ovSlotId}
                    onChange={(e) => setOvSlotId(e.target.value)}
                    className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
                  >
                    <option value="">— Extra / Subject-wide —</option>
                    {activeDay?.slots
                      .filter((s) => s.slot_id !== null)
                      .map((s) => (
                        <option key={s.slot_id} value={String(s.slot_id)}>
                          {s.subject_code} ({formatHHMM(s.start_time)})
                        </option>
                      ))}
                  </select>
                </div>
              )}
            </div>

            {ovAction !== "holiday" && !ovSlotId && (
              <select
                value={ovSubjectId}
                onChange={(e) => setOvSubjectId(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
              >
                <option value="">Select Subject</option>
                {subjects
                  .filter((s) => s.is_enrolled)
                  .map((s) => (
                    <option key={s.id} value={String(s.id)}>
                      {s.code} — {s.name}
                    </option>
                  ))}
              </select>
            )}

            {ovAction === "reschedule" && (
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="time"
                  value={ovNewStart}
                  onChange={(e) => setOvNewStart(e.target.value)}
                  className="px-2.5 py-1.5 rounded border border-line bg-canvas font-mono text-xs"
                />
                <input
                  type="time"
                  value={ovNewEnd}
                  onChange={(e) => setOvNewEnd(e.target.value)}
                  className="px-2.5 py-1.5 rounded border border-line bg-canvas font-mono text-xs"
                />
                <input
                  type="text"
                  value={ovNewRoom}
                  onChange={(e) => setOvNewRoom(e.target.value)}
                  className="px-2.5 py-1.5 rounded border border-line bg-canvas font-mono text-xs"
                />
              </div>
            )}

            {ovAction === "room_change" && (
              <input
                type="text"
                value={ovNewRoom}
                onChange={(e) => setOvNewRoom(e.target.value)}
                className="w-full px-3 py-1.5 rounded border border-line bg-canvas font-mono text-xs"
              />
            )}

            <input
              type="text"
              value={ovReason}
              onChange={(e) => setOvReason(e.target.value)}
              placeholder="Notice note / reason"
              className="w-full px-3 py-1.5 rounded border border-line bg-canvas text-xs"
            />

            <button
              type="submit"
              className="px-4 py-2 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase tracking-wider"
            >
              Apply Date Override
            </button>
          </form>

          {activeDay && activeDay.overrides.length > 0 && (
            <div className="pt-3 border-t border-line space-y-2">
              {activeDay.overrides.map((ov) => (
                <div
                  key={ov.id}
                  className="flex items-center justify-between p-2.5 rounded border border-line bg-canvas text-xs"
                >
                  <span className="font-mono">
                    <strong>{ov.action}</strong>{" "}
                    {ov.details?.reason ? `— ${String(ov.details.reason)}` : ""}
                  </span>
                  <button
                    onClick={() =>
                      void api.deleteOverride(ov.id).then(() => loadData())
                    }
                    className="text-crimson-text hover:underline inline-flex items-center gap-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Undo
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Master Department Timetable Editor */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
        <h3 className="font-serif text-lg font-bold border-b border-line pb-3">
          Master Department Timetable Slots ({allSlots.length})
        </h3>

        {subjects.length > 0 && (
          <form
            onSubmit={handleAddSlot}
            className="grid grid-cols-1 sm:grid-cols-7 gap-2.5 items-end p-4 rounded-lg border border-line bg-canvas"
          >
            <div className="sm:col-span-2">
              <select
                value={slotSubId}
                onChange={(e) => setSlotSubId(Number(e.target.value))}
                className="w-full px-2.5 py-1.5 rounded border border-line bg-paper text-xs"
              >
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </select>
            </div>
            <select
              value={slotDow}
              onChange={(e) => setSlotDow(Number(e.target.value))}
              className="px-2.5 py-1.5 rounded border border-line bg-paper text-xs"
            >
              {DAY_LABELS.map((d, idx) => (
                <option key={d} value={idx}>
                  {d}
                </option>
              ))}
            </select>
            <input
              type="time"
              value={slotStart}
              onChange={(e) => setSlotStart(e.target.value)}
              className="px-2 py-1.5 rounded border border-line bg-paper font-mono text-xs"
            />
            <input
              type="time"
              value={slotEnd}
              onChange={(e) => setSlotEnd(e.target.value)}
              className="px-2 py-1.5 rounded border border-line bg-paper font-mono text-xs"
            />
            <div className="flex gap-1">
              <input
                type="text"
                placeholder="Room"
                value={slotRoom}
                onChange={(e) => setSlotRoom(e.target.value)}
                className="w-1/2 px-2 py-1.5 rounded border border-line bg-paper font-mono text-xs"
              />
              <input
                type="text"
                placeholder="B1"
                value={slotBatch}
                onChange={(e) => setSlotBatch(e.target.value)}
                className="w-1/2 px-2 py-1.5 rounded border border-line bg-paper font-mono text-xs"
              />
            </div>
            <div className="flex gap-1.5">
              <select
                value={slotType}
                onChange={(e) =>
                  setSlotType(e.target.value as "lecture" | "lab" | "tutorial")
                }
                className="px-2 py-1.5 rounded border border-line bg-paper text-xs"
              >
                <option value="lecture">Lec</option>
                <option value="lab">Lab</option>
                <option value="tutorial">Tut</option>
              </select>
              <button
                type="submit"
                className="flex-1 inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono"
              >
                <Plus className="w-3.5 h-3.5" /> Add
              </button>
            </div>
          </form>
        )}

        {allSlots.length === 0 ? (
          <p className="text-xs text-muted">
            No master timetable slots yet. Add slots above or import via AI / JSON.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-line font-mono text-muted uppercase">
                  <th className="py-2 pr-3">Day</th>
                  <th className="py-2 pr-3">Time</th>
                  <th className="py-2 pr-3">Subject</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Room / Batch</th>
                  <th className="py-2 pr-3">Filter Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {allSlots.map((sl) => {
                  const subEnrolled = enrolledIds.includes(sl.subject_id);
                  const batchMatch =
                    !sl.batch_filter ||
                    !labBatch.trim() ||
                    sl.batch_filter.toUpperCase() === labBatch.trim().toUpperCase();
                  const activeForUser = subEnrolled && batchMatch;

                  return (
                    <tr key={sl.id} className={activeForUser ? "" : "opacity-55"}>
                      <td className="py-2.5 pr-3 font-mono font-semibold">
                        {DAY_LABELS[sl.day_of_week] ?? `Day ${sl.day_of_week}`}
                      </td>
                      <td className="py-2.5 pr-3 font-mono">
                        {formatHHMM(sl.start_time)}–{formatHHMM(sl.end_time)}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="font-mono font-bold text-accent mr-1.5">
                          {sl.subject_code}
                        </span>
                        <span>{sl.subject_name}</span>
                      </td>
                      <td className="py-2.5 pr-3 font-mono uppercase text-[11px]">
                        {sl.slot_type}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-muted">
                        {sl.room ?? "—"}
                        {sl.batch_filter ? ` · Batch ${sl.batch_filter}` : ""}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`px-2 py-0.5 rounded font-mono text-[10px] uppercase ${
                            activeForUser
                              ? "bg-sage-bg text-sage-text"
                              : "bg-subtle text-muted"
                          }`}
                        >
                          {activeForUser
                            ? "Active"
                            : !subEnrolled
                            ? "Unenrolled"
                            : `Other Batch (${sl.batch_filter})`}
                        </span>
                      </td>
                      <td className="py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() =>
                            void api
                              .deleteSlot(sl.id)
                              .then(() => {
                                setStatusMsg("Removed slot from master timetable.");
                                return loadData();
                              })
                              .catch((err) =>
                                setErrorMsg(
                                  err instanceof Error ? err.message : "Delete failed"
                                )
                              )
                          }
                          className="inline-flex items-center gap-1 text-crimson-text hover:underline font-mono"
                          title="Delete slot"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> Delete
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
