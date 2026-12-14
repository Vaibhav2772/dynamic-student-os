import type {
  AcademicEvent,
  AdaptiveDayRoutine,
  AgentStatus,
  AssignmentTrackerItem,
  BeatTheAIToday,
  CrunchModeToggleResponse,
  DailyScheduleBlock,
  DayTimetable,
  DebtSimplifyResponse,
  ExamCrunchAlert,
  Hackathon,
  HackathonActionResponse,
  HealthStatus,
  IntegrationsStatus,
  IOUEntry,
  LectureLink,
  LedgerContact,
  LedgerSummary,
  MLInsights,
  MonthlyTask,
  N8nWorkflowTemplate,
  NoticeOverrideProposal,
  ParsedSubjectItem,
  ParsedTimetableSlot,
  ProposedScheduleOverride,
  ReceiptCardResponse,
  RescheduleChatResponse,
  ScheduleOverride,
  SessionLogResponse,
  Settlement,
  SGPACalculationResponse,
  SplitProposal,
  StudyMaterial,
  StudySession,
  SubjectAttendanceStats,
  SubjectDetail,
  SubjectSummary,
  SyllabusTopic,
  SyllabusUnit,
  TimetableParseProposal,
  TimetableSlot,
  TodayAttendanceCheckinItem,
  UPILinkResponse,
  UserProfile,
} from "./types";
import { loadCachedWeekTimetable, saveWeekTimetableOffline } from "./offline-db";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

export class ApiHttpError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
  }
}

export function notifyWorkspaceUpdated(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("student-os:workspace-updated"));
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!(init?.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        if (typeof errBody.detail === "string") {
          detail = errBody.detail;
        } else if (typeof errBody.detail === "object" && errBody.detail.message) {
          detail = errBody.detail.fallback_hint
            ? `${errBody.detail.message} — ${errBody.detail.fallback_hint}`
            : String(errBody.detail.message);
        } else {
          detail = JSON.stringify(errBody.detail);
        }
      }
    } catch {
      // ignore non-json error body
    }
    throw new ApiHttpError(res.status, detail);
  }

  return res.json() as Promise<T>;
}

export function formatHHMM(timeStr: string | null | undefined): string {
  if (!timeStr) return "—";
  return timeStr.slice(0, 5);
}

export function formatLocalISODate(d: Date = new Date()): string {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function getVaultFileUrl(materialId: number, download = false): string {
  return `${API_BASE}/api/vault/${materialId}/file${download ? "?download=true" : ""}`;
}

export const api = {
  getHealth: () => request<HealthStatus>("/api/health"),

  // Profile & Onboarding
  getProfile: () => request<UserProfile>("/api/profile"),
  updateProfile: (payload: Record<string, unknown>) =>
    request<UserProfile>("/api/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  seedDemo: (reset = false) =>
    request<{ seeded: boolean; message: string; subjects_count: number }>(
      `/api/profile/seed-demo?reset=${reset}`,
      { method: "POST" }
    ),
  exportSemesterJson: () => request<Record<string, unknown>>("/api/profile/export-json"),
  importSemesterJson: (payload: Record<string, unknown>, replace = false) =>
    request<{ imported: boolean; imported_subjects: number; imported_slots: number }>(
      `/api/profile/import-json?replace=${replace}`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  // Timetable & Dynamic Wake-Up
  getSlots: (enrolledOnly = false, applyBatchFilter = false) =>
    request<TimetableSlot[]>(
      `/api/timetable/slots?enrolled_only=${enrolledOnly}&apply_batch_filter=${applyBatchFilter}`
    ),
  createSlot: (payload: Record<string, unknown>) =>
    request<TimetableSlot>("/api/timetable/slots", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteSlot: (slotId: number) =>
    request<{ deleted: boolean }>(`/api/timetable/slots/${slotId}`, {
      method: "DELETE",
    }),
  updateEnrollment: (enrolled_subject_ids: number[], enrolled_lab_batch: string | null) =>
    request<Record<string, unknown>>("/api/timetable/enrollment", {
      method: "PUT",
      body: JSON.stringify({ enrolled_subject_ids, enrolled_lab_batch }),
    }),
  getDayTimetable: (isoDate: string) => request<DayTimetable>(`/api/timetable/day/${isoDate}`),
  getWeekTimetable: async (startDate?: string): Promise<DayTimetable[]> => {
    try {
      const days = await request<DayTimetable[]>(
        `/api/timetable/week${startDate ? `?start_date=${startDate}` : ""}`
      );
      await saveWeekTimetableOffline(days);
      return days;
    } catch (err) {
      if (!(err instanceof ApiHttpError)) {
        const cached = await loadCachedWeekTimetable();
        if (cached && cached.days.length > 0) {
          return cached.days;
        }
      }
      throw err;
    }
  },
  createOverride: (payload: Record<string, unknown>) =>
    request<ScheduleOverride>("/api/timetable/overrides", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteOverride: (overrideId: number) =>
    request<{ deleted: boolean }>(`/api/timetable/overrides/${overrideId}`, {
      method: "DELETE",
    }),

  // Subjects, Units, Topics, Links & SGPA
  getSubjects: (enrolledOnly = false) =>
    request<SubjectSummary[]>(`/api/subjects?enrolled_only=${enrolledOnly}`),
  getSubjectDetail: (subjectId: number) => request<SubjectDetail>(`/api/subjects/${subjectId}`),
  createSubject: (payload: Record<string, unknown>) =>
    request<SubjectSummary>("/api/subjects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateSubject: (subjectId: number, payload: Record<string, unknown>) =>
    request<SubjectSummary>(`/api/subjects/${subjectId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  createUnit: (subjectId: number, payload: { unit_number: number; title: string }) =>
    request<SyllabusUnit>(`/api/subjects/${subjectId}/units`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteUnit: (unitId: number) =>
    request<{ deleted: boolean }>(`/api/subjects/units/${unitId}`, {
      method: "DELETE",
    }),
  createTopic: (
    unitId: number,
    payload: { title: string; exam_weight: string; estimated_mins?: number }
  ) =>
    request<SyllabusTopic>(`/api/subjects/units/${unitId}/topics`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateTopic: (topicId: number, payload: Record<string, unknown>) =>
    request<{
      topic: SyllabusTopic;
      subject_id: number;
      completion_pct: number;
      weighted_completion_pct: number;
    }>(`/api/subjects/topics/${topicId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteTopic: (topicId: number) =>
    request<{ deleted: boolean }>(`/api/subjects/topics/${topicId}`, {
      method: "DELETE",
    }),
  createLink: (
    subjectId: number,
    payload: {
      unit_id?: number | null;
      topic_id?: number | null;
      title: string;
      url: string;
      platform: string;
      notes?: string;
    }
  ) =>
    request<LectureLink>(`/api/subjects/${subjectId}/links`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteLink: (linkId: number) =>
    request<{ deleted: boolean }>(`/api/subjects/links/${linkId}`, {
      method: "DELETE",
    }),
  calculateSGPA: (
    overrides?: Array<{ subject_id: number; internal_marks?: number; target_grade?: string }>
  ) =>
    overrides && overrides.length > 0
      ? request<SGPACalculationResponse>("/api/subjects/sgpa/calculate", {
          method: "POST",
          body: JSON.stringify({ overrides }),
        })
      : request<SGPACalculationResponse>("/api/subjects/sgpa/calculate"),

  // Local Material Vault
  searchVault: (params?: { subject_id?: number; unit_id?: number; q?: string }) => {
    const sp = new URLSearchParams();
    if (params?.subject_id) sp.set("subject_id", String(params.subject_id));
    if (params?.unit_id) sp.set("unit_id", String(params.unit_id));
    if (params?.q) sp.set("q", params.q);
    const qs = sp.toString();
    return request<StudyMaterial[]>(`/api/vault${qs ? `?${qs}` : ""}`);
  },
  uploadMaterial: (formData: FormData) =>
    request<StudyMaterial>("/api/vault/upload", {
      method: "POST",
      body: formData,
    }),
  deleteMaterial: (materialId: number) =>
    request<{ deleted: boolean }>(`/api/vault/${materialId}`, {
      method: "DELETE",
    }),

  // Attendance
  getAttendanceSummary: (enrolledOnly = true) =>
    request<SubjectAttendanceStats[]>(`/api/attendance/summary?enrolled_only=${enrolledOnly}`),
  getTodayAttendance: (isoDate?: string) =>
    request<TodayAttendanceCheckinItem[]>(
      `/api/attendance/today${isoDate ? `?target_date=${isoDate}` : ""}`
    ),
  logAttendance: (payload: {
    subject_id: number;
    class_date: string;
    slot_id: number | null;
    status: "attended" | "missed" | "cancelled";
  }) =>
    request<{ stats: SubjectAttendanceStats }>("/api/attendance/log", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Adaptive Routine & Monthly Task Allocator (Phase 2)
  getDayRoutine: (isoDate: string, autoGenerate = true) =>
    request<AdaptiveDayRoutine>(
      `/api/routine/day/${isoDate}?auto_generate=${autoGenerate}`
    ),
  generateDayRoutine: (isoDate: string) =>
    request<AdaptiveDayRoutine>(`/api/routine/generate/${isoDate}`, {
      method: "POST",
    }),
  generateWeekRoutine: (startDate?: string, rebalance = true) =>
    request<AdaptiveDayRoutine[]>(
      `/api/routine/generate-week?rebalance=${rebalance}${
        startDate ? `&start_date=${startDate}` : ""
      }`,
      { method: "POST" }
    ),
  updateBlock: (blockId: number, payload: Record<string, unknown>) =>
    request<DailyScheduleBlock>(`/api/routine/blocks/${blockId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  moveBlock: (
    blockId: number,
    target_date: string,
    preferred_window: "morning" | "afternoon" | "evening" | "auto" = "auto"
  ) =>
    request<DailyScheduleBlock>(`/api/routine/blocks/${blockId}/move`, {
      method: "POST",
      body: JSON.stringify({ target_date, preferred_window }),
    }),
  getTasks: (includeDone = true) =>
    request<MonthlyTask[]>(`/api/routine/tasks?include_done=${includeDone}`),
  createTask: (payload: Record<string, unknown>) =>
    request<MonthlyTask>("/api/routine/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateTask: (taskId: number, payload: Record<string, unknown>) =>
    request<MonthlyTask>(`/api/routine/tasks/${taskId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteTask: (taskId: number) =>
    request<{ deleted: boolean }>(`/api/routine/tasks/${taskId}`, {
      method: "DELETE",
    }),

  // Academic Calendar, Assignments & Exam Crunch Mode (Phase 2)
  getAcademicEvents: (eventType?: string) =>
    request<AcademicEvent[]>(
      `/api/calendar/events${eventType ? `?event_type=${eventType}` : ""}`
    ),
  createAcademicEvent: (payload: Record<string, unknown>) =>
    request<AcademicEvent>("/api/calendar/events", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateAcademicEvent: (eventId: number, payload: Record<string, unknown>) =>
    request<AcademicEvent>(`/api/calendar/events/${eventId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteAcademicEvent: (eventId: number) =>
    request<{ deleted: boolean }>(`/api/calendar/events/${eventId}`, {
      method: "DELETE",
    }),
  getAssignments: () => request<AssignmentTrackerItem[]>("/api/calendar/assignments"),
  getCrunchAlerts: (windowDays = 14) =>
    request<ExamCrunchAlert[]>(`/api/calendar/crunch-alerts?window_days=${windowDays}`),
  toggleCrunchMode: (subjectId: number, active: boolean) =>
    request<CrunchModeToggleResponse>(`/api/calendar/crunch-mode/${subjectId}`, {
      method: "POST",
      body: JSON.stringify({ active, auto_rebalance_days: 7 }),
    }),

  // Google Calendar & n8n Integrations (Phase 2)
  getIntegrationsStatus: () => request<IntegrationsStatus>("/api/integrations/status"),
  getGoogleCalendarAuthUrl: () =>
    request<{ configured: boolean; auth_url: string | null; message?: string }>(
      "/api/integrations/google-calendar/auth-url"
    ),
  syncGoogleCalendar: () =>
    request<{ synced: boolean; synced_count: number; reason?: string }>(
      "/api/integrations/google-calendar/sync",
      { method: "POST" }
    ),
  dispatchExamReminders: () =>
    request<{ triggered_count: number; reminders: Array<Record<string, unknown>> }>(
      "/api/integrations/n8n/dispatch-exam-reminders",
      { method: "POST" }
    ),
  dispatchMorningDigest: () =>
    request<{ digest: Record<string, unknown>; webhook: Record<string, unknown> }>(
      "/api/integrations/n8n/morning-digest",
      { method: "POST" }
    ),
  getN8nTemplates: () =>
    request<N8nWorkflowTemplate[]>("/api/integrations/n8n/templates"),

  // Agno AI Agents (Phase 3)
  getAgentsStatus: () => request<AgentStatus>("/api/agents/status"),
  parseTimetable: (formData: FormData) =>
    request<{ model_used: string; proposal: TimetableParseProposal }>(
      "/api/agents/parse-timetable",
      { method: "POST", body: formData }
    ),
  applyParsedTimetable: (payload: {
    subjects: ParsedSubjectItem[];
    slots: ParsedTimetableSlot[];
    enrolled_subject_codes?: string[] | null;
    enrolled_lab_batch?: string | null;
    replace_existing_slots?: boolean;
  }) =>
    request<{
      applied: boolean;
      created_subjects: number;
      updated_subjects: number;
      created_slots: number;
      skipped_conflicts: Array<Record<string, unknown>>;
    }>("/api/agents/apply-timetable", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  parseNotice: (formData: FormData) =>
    request<{ model_used: string; proposal: NoticeOverrideProposal }>(
      "/api/agents/parse-notice",
      { method: "POST", body: formData }
    ),
  applyNoticeOverrides: (payload: {
    overrides: ProposedScheduleOverride[];
    source_notice_text?: string | null;
  }) =>
    request<{
      applied_count: number;
      affected_dates: string[];
    }>("/api/agents/apply-notice-overrides", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rescheduleChat: (payload: {
    message: string;
    reference_date?: string;
    session_id?: string;
  }) =>
    request<RescheduleChatResponse>("/api/agents/reschedule-chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  parseIou: (formData: FormData) =>
    request<{ model_used: string; proposal: SplitProposal }>(
      "/api/agents/parse-iou",
      { method: "POST", body: formData }
    ),

  // Online ML Engine & Passive Focus Timer (Phase 4)
  logStudySession: (payload: {
    subject_id?: number | null;
    task_id?: number | null;
    task_type?: string;
    planned_mins: number;
    actual_mins: number;
    completed_without_early_exit: boolean;
    started_at?: string;
    ended_at?: string;
    hour_of_day?: number;
  }) =>
    request<SessionLogResponse>("/api/ml/sessions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getStudySessions: (limit = 20) =>
    request<StudySession[]>(`/api/ml/sessions?limit=${limit}`),
  seedSyntheticML: (numDays = 120) =>
    request<{ seeded: boolean; backfilled_habit_days: number }>(
      `/api/ml/seed-synthetic?num_days=${numDays}`,
      { method: "POST" }
    ),
  rolloverDayModelA: (summaryDate?: string) =>
    request<{
      summary_date: string;
      actual_study_hours: number;
      predicted_before_learn: number;
      predicted_after_learn: number;
      beat_ai_won: boolean;
    }>(
      `/api/ml/rollover-day${summaryDate ? `?summary_date=${summaryDate}` : ""}`,
      { method: "POST" }
    ),
  getBeatAIToday: (targetDate?: string) =>
    request<BeatTheAIToday>(
      `/api/ml/beat-ai/today${targetDate ? `?target_date=${targetDate}` : ""}`
    ),
  getMLInsights: (targetDate?: string) =>
    request<MLInsights>(
      `/api/ml/insights${targetDate ? `?target_date=${targetDate}` : ""}`
    ),

  // Hostel IOU & Split Ledger (Phase 5)
  getLedgerContacts: () => request<LedgerContact[]>("/api/ledger/contacts"),
  createLedgerContact: (payload: {
    name: string;
    nickname?: string | null;
    upi_id?: string | null;
    phone_optional?: string | null;
  }) =>
    request<LedgerContact>("/api/ledger/contacts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getLedgerSummary: () => request<LedgerSummary>("/api/ledger/summary"),
  createIouEntry: (payload: Record<string, unknown>) =>
    request<IOUEntry>("/api/ledger/entries", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  batchSyncOfflineIous: (entries: Array<Record<string, unknown>>) =>
    request<{ synced_count: number }>("/api/ledger/entries/batch-sync", {
      method: "POST",
      body: JSON.stringify(entries),
    }),
  createGroupSplit: (payload: Record<string, unknown>) =>
    request<{ group_split_id: string; entries_created: number }>(
      "/api/ledger/group-split",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  deleteIouEntry: (entryId: number) =>
    request<{ deleted: boolean }>(`/api/ledger/entries/${entryId}`, {
      method: "DELETE",
    }),
  createSettlement: (payload: Record<string, unknown>) =>
    request<Settlement>("/api/ledger/settlements", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  processRecurringSplits: () =>
    request<{ processed_month: string; generated_count: number }>(
      "/api/ledger/recurring/process",
      { method: "POST" }
    ),
  simplifyDebts: (payload: Record<string, unknown>) =>
    request<DebtSimplifyResponse>("/api/ledger/simplify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getUpiLink: (contactId: number, amountInr?: number) =>
    request<UPILinkResponse>(
      `/api/ledger/upi-link/${contactId}${amountInr ? `?amount_inr=${amountInr}` : ""}`
    ),
  getReceiptCard: (contactId: number) =>
    request<ReceiptCardResponse>(`/api/ledger/receipt-card/${contactId}`),
  dispatchWeeklyIouDigest: () =>
    request<{ webhook: Record<string, unknown> }>(
      "/api/ledger/dispatch-weekly-digest",
      { method: "POST" }
    ),

  // Hackathon Radar (Phase 5)
  getHackathons: (params?: {
    mode?: string;
    clash_status?: string;
    include_ignored?: boolean;
    within_radius_only?: boolean;
  }) => {
    const sp = new URLSearchParams();
    if (params?.mode) sp.set("mode", params.mode);
    if (params?.clash_status) sp.set("clash_status", params.clash_status);
    if (params?.include_ignored) sp.set("include_ignored", "true");
    if (params?.within_radius_only) sp.set("within_radius_only", "true");
    const qs = sp.toString();
    return request<Hackathon[]>(`/api/hackathons${qs ? `?${qs}` : ""}`);
  },
  parseHackathonUrl: (urlOrText: string, autoSave = true) =>
    request<{ model_used: string; saved_hackathon: Hackathon | null }>(
      "/api/hackathons/parse-url",
      {
        method: "POST",
        body: JSON.stringify({
          url_or_text: urlOrText,
          fetch_url_metadata: true,
          auto_save: autoSave,
        }),
      }
    ),
  performHackathonAction: (
    hackathonId: number,
    action: "interested" | "registered" | "ignored" | "new"
  ) =>
    request<HackathonActionResponse>(`/api/hackathons/${hackathonId}/action`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
};
