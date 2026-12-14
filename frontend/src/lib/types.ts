export interface MealWindow {
  meal: string;
  start: string;
  end: string;
}

export interface UserProfile {
  id: number;
  full_name: string;
  college_name: string;
  college_email: string | null;
  semester: string;
  wake_up_prep_buffer_mins: number;
  sleep_anchor_cap_time: string | null;
  chronotype: "morning" | "afternoon" | "night";
  attendance_threshold: number;
  enrolled_lab_batch: string | null;
  mess_meal_windows: MealWindow[];
  hackathon_domains: string[];
  negative_theme_weights: Record<string, number>;
  campus_city: string;
  campus_lat: number | null;
  campus_lng: number | null;
  offline_travel_radius_km: number;
  enabled_dashboard_modules: Record<string, boolean>;
  google_calendar_id: string | null;
  onboarding_completed: boolean;
  updated_at: string;
}

export interface SubjectSummary {
  id: number;
  code: string;
  name: string;
  slug: string;
  credits: number;
  is_elective: boolean;
  is_enrolled: boolean;
  lab_batch: string | null;
  difficulty: number;
  target_grade: string;
  internal_marks: number;
  internal_max_marks: number;
  end_sem_max_marks: number;
  crunch_mode_active: boolean;
  total_topics: number;
  completed_topics: number;
  completion_pct: number;
  weighted_completion_pct: number;
  materials_count: number;
  links_count: number;
  attended_classes: number;
  conducted_classes: number;
  attendance_pct: number;
  safe_skips: number;
  recovery_classes_needed: number | null;
  can_recover_attendance: boolean;
}

export interface TimetableSlot {
  id: number;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  is_elective: boolean;
  is_enrolled: boolean;
  day_of_week: number;
  start_time: string;
  end_time: string;
  slot_type: "lecture" | "lab" | "tutorial";
  room: string | null;
  batch_filter: string | null;
}

export interface ScheduleOverride {
  id: number;
  override_date: string;
  slot_id: number | null;
  subject_id: number | null;
  action: "cancel" | "reschedule" | "holiday" | "room_change";
  details: Record<string, unknown>;
  source_notice_text: string | null;
  is_confirmed: boolean;
  created_at: string;
}

export interface EffectiveDaySlot {
  slot_id: number | null;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  start_time: string;
  end_time: string;
  slot_type: string;
  room: string | null;
  batch_filter: string | null;
  status: "active" | "cancelled" | "rescheduled" | "extra" | "room_changed";
  override_note: string | null;
  attendance_status: "attended" | "missed" | "cancelled" | null;
}

export interface WakeUpCalculation {
  target_date: string;
  is_holiday: boolean;
  has_classes: boolean;
  first_class_time: string | null;
  prep_buffer_mins: number;
  sleep_anchor_cap_time: string | null;
  raw_wake_up_time: string | null;
  recommended_wake_up_time: string;
  capped_by_sleep_anchor: boolean;
  explanation: string;
}

export interface DayTimetable {
  target_date: string;
  day_of_week: number;
  day_name: string;
  is_holiday: boolean;
  holiday_reason: string | null;
  active_class_hours: number;
  day_weight: "Free" | "Light" | "Moderate" | "Heavy";
  wake_up: WakeUpCalculation;
  slots: EffectiveDaySlot[];
  overrides: ScheduleOverride[];
}

export interface SyllabusTopic {
  id: number;
  unit_id: number;
  title: string;
  is_completed: boolean;
  exam_weight: "high_pyq" | "medium" | "low";
  estimated_mins: number;
  order_index: number;
}

export interface SyllabusUnit {
  id: number;
  subject_id: number;
  unit_number: number;
  slug: string;
  title: string;
  order_index: number;
  completion_pct: number;
  topics: SyllabusTopic[];
}

export interface LectureLink {
  id: number;
  subject_id: number;
  unit_id: number | null;
  topic_id: number | null;
  title: string;
  url: string;
  platform: string;
  notes: string | null;
}

export interface StudyMaterial {
  id: number;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  unit_id: number;
  unit_title: string;
  filename: string;
  relative_local_path: string;
  file_type: "pdf" | "markdown" | "image" | "slides" | "other";
  file_size_bytes: number;
  tags: string[];
  uploaded_at: string;
}

export interface SubjectAttendanceStats {
  subject_id: number;
  subject_code: string;
  subject_name: string;
  threshold_pct: number;
  attended: number;
  missed: number;
  cancelled: number;
  conducted: number;
  attendance_pct: number;
  is_above_threshold: boolean;
  safe_skips: number;
  recovery_classes_needed: number | null;
  can_recover: boolean;
  status_badge: "safe" | "warning" | "critical";
}

export interface TodayAttendanceCheckinItem {
  slot_id: number | null;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  start_time: string | null;
  end_time: string | null;
  slot_type: string;
  room: string | null;
  logged_status: "attended" | "missed" | "cancelled" | null;
  current_attendance_pct: number;
  safe_skips: number;
  recovery_classes_needed: number | null;
}

export interface SubjectGradeRequirement {
  subject_id: number;
  subject_code: string;
  subject_name: string;
  credits: number;
  internal_marks: number;
  internal_max_marks: number;
  end_sem_max_marks: number;
  target_grade: string;
  target_grade_points: number;
  target_total_cutoff: number;
  required_end_sem_marks: number;
  required_end_sem_pct: number;
  is_achievable: boolean;
  projected_grade_at_current_pace: string;
  projected_grade_points_at_current_pace: number;
}

export interface SGPACalculationResponse {
  total_enrolled_credits: number;
  target_sgpa: number;
  projected_sgpa_at_current_pace: number;
  grade_scale: Record<string, { cutoff_pct: number; points: number }>;
  subjects: SubjectGradeRequirement[];
}

export interface SubjectDetail {
  summary: SubjectSummary;
  units: SyllabusUnit[];
  lecture_links: LectureLink[];
  study_materials: StudyMaterial[];
  attendance: SubjectAttendanceStats;
  grade_requirement: SubjectGradeRequirement;
}

export interface HealthStatus {
  status: string;
  phase: number;
  local_data_dir: string;
  vault_dir_exists: boolean;
  sqlite_journal_mode: string;
  gemini_key_configured: boolean;
  gemini_model_id: string;
  gemini_fallback_models: string[];
  upcoming_events_preview: Array<{
    id: number;
    title: string;
    event_type: string;
    event_date: string;
  }>;
}

export interface MonthlyTask {
  id: number;
  title: string;
  subject_id: number | null;
  subject_code: string | null;
  subject_name: string | null;
  unit_id: number | null;
  estimated_hours: number;
  remaining_hours: number;
  deadline: string;
  cognitive_load: "heavy" | "medium" | "light";
  task_type: "assignment" | "lab" | "revision" | "pyq_practice" | "micro" | "project";
  status: "todo" | "in_progress" | "done";
  completed_hours: number;
  crunch_boosted: boolean;
  created_at: string;
}

export interface DailyScheduleBlock {
  id: number;
  schedule_date: string;
  start_time: string;
  end_time: string;
  duration_mins: number;
  block_type: "class" | "meal" | "study" | "task" | "recovery" | "hackathon_prep";
  title: string;
  task_id: number | null;
  subject_id: number | null;
  subject_code: string | null;
  hackathon_id: number | null;
  status: "planned" | "completed" | "skipped" | "moved";
  notes: string | null;
}

export interface AdaptiveDayRoutine {
  schedule_date: string;
  day_name: string;
  is_holiday: boolean;
  holiday_reason: string | null;
  day_weight: "Free" | "Light" | "Moderate" | "Heavy";
  scheduled_class_hours: number;
  planned_study_hours: number;
  recommended_wake_up_time: string;
  crunch_active_subjects: string[];
  campus_gaps_detected: number;
  blocks: DailyScheduleBlock[];
}

export interface AcademicEvent {
  id: number;
  title: string;
  event_type: "exam" | "holiday" | "practical" | "assignment" | "viva";
  subject_id: number | null;
  subject_code: string | null;
  subject_name: string | null;
  event_date: string;
  end_date: string | null;
  start_time: string | null;
  end_time: string | null;
  is_completed: boolean;
  google_calendar_event_id: string | null;
  reminder_state: Record<string, boolean>;
  description: string | null;
}

export interface AssignmentTrackerItem {
  source: "academic_event" | "monthly_task";
  id: number;
  title: string;
  item_type: string;
  subject_id: number | null;
  subject_code: string | null;
  subject_name: string | null;
  due_date: string;
  days_remaining: number;
  urgency_level: "overdue" | "critical_48h" | "soon_7d" | "upcoming" | "completed";
  is_completed: boolean;
  estimated_hours: number | null;
}

export interface ExamCrunchAlert {
  event_id: number;
  exam_title: string;
  event_type: string;
  exam_date: string;
  days_until_exam: number;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  completion_pct: number;
  weighted_completion_pct: number;
  remaining_topics: number;
  remaining_high_pyq_topics: number;
  remaining_estimated_hours: number;
  slippage_risk_pct: number;
  risk_level: "low" | "moderate" | "high" | "critical";
  crunch_mode_active: boolean;
  headline: string;
}

export interface CrunchModeToggleResponse {
  subject_id: number;
  subject_code: string;
  crunch_mode_active: boolean;
  synthesized_pyq_tasks: number;
  rebalanced_days: number;
  message: string;
}

export interface IntegrationsStatus {
  google_calendar: {
    client_secret_configured: boolean;
    client_secret_path: string;
    connected: boolean;
    calendar_name: string;
    google_calendar_id: string | null;
    redirect_uri: string;
  };
  n8n: {
    exam_reminders_configured: boolean;
    morning_digest_configured: boolean;
    weekly_iou_configured: boolean;
    hackathon_alert_configured: boolean;
    workflow_templates: string[];
  };
}

export interface N8nWorkflowTemplate {
  filename: string;
  name: string;
  nodes_count: number;
  tags: string[];
  workflow: Record<string, unknown>;
}

// Phase 3 — Agno AI Agents
export interface AgentStatus {
  gemini_key_configured: boolean;
  primary_model: string;
  fallback_models: string[];
  agno_db_path: string;
}

export interface ParsedSubjectItem {
  code: string;
  name: string;
  credits: number;
  is_elective: boolean;
  lab_batch: string | null;
}

export interface ParsedTimetableSlot {
  subject_code: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  slot_type: "lecture" | "lab" | "tutorial";
  room: string | null;
  batch_filter: string | null;
}

export interface TimetableParseProposal {
  subjects: ParsedSubjectItem[];
  slots: ParsedTimetableSlot[];
  warnings: string[];
  summary: string;
}

export interface ProposedScheduleOverride {
  override_date: string;
  subject_code: string | null;
  slot_id: number | null;
  action: "cancel" | "reschedule" | "holiday" | "room_change";
  new_start_time: string | null;
  new_end_time: string | null;
  new_room: string | null;
  reason: string;
}

export interface NoticeOverrideProposal {
  overrides: ProposedScheduleOverride[];
  confidence_note: string;
  summary: string;
}

export interface ToolActionLog {
  tool_name: string;
  arguments: Record<string, unknown>;
  result_summary: string;
}

export interface RescheduleChatResponse {
  reply: string;
  model_used: string;
  session_id: string;
  actions_executed: ToolActionLog[];
  affected_dates: string[];
  updated_routines: AdaptiveDayRoutine[];
}

export interface ProposedIOUSplitItem {
  contact_name: string;
  matched_contact_id: number | null;
  amount_inr: number;
  direction: "i_owe" | "they_owe";
  note: string | null;
}

export interface SplitProposal {
  total_amount_inr: number;
  paid_by: "me" | "other";
  category: "food" | "groceries" | "utilities" | "transport" | "printouts" | "trip" | "other";
  entry_date: string | null;
  note: string;
  splits: ProposedIOUSplitItem[];
  summary: string;
  arithmetic_warnings: string[];
}

// Phase 4 — Online ML Engine & Passive Focus Timer
export interface StudySession {
  id: number;
  subject_id: number | null;
  subject_code: string | null;
  task_id: number | null;
  task_type: string;
  started_at: string;
  ended_at: string;
  planned_mins: number;
  actual_mins: number;
  completed_without_early_exit: boolean;
  hour_of_day: number;
  day_type: string;
  is_synthetic: boolean;
}

export interface DailyHabitHistoryPoint {
  summary_date: string;
  day_type: string;
  scheduled_class_hours: number;
  predicted_study_hours: number;
  total_study_hours: number;
  beat_ai_won: boolean | null;
}

export interface BeatTheAIToday {
  summary_date: string;
  day_type: string;
  is_holiday: boolean;
  scheduled_class_hours: number;
  predicted_study_hours: number;
  logged_study_hours: number;
  progress_pct: number;
  remaining_to_beat_hours: number;
  beat_ai_won: boolean;
  win_streak: number;
  recommended_block_mins: number;
  headline: string;
  history_14d: DailyHabitHistoryPoint[];
}

export interface SessionLogResponse {
  session: StudySession;
  beat_ai_today: BeatTheAIToday;
  updated_time_ratio: number;
  updated_focus_prob: number;
  updated_optimal_block_mins: number;
}

export interface PeakFocusCell {
  day_of_week: number;
  day_name: string;
  hour_of_day: number;
  focus_probability: number;
}

export interface HourlyFocusPoint {
  hour_of_day: number;
  label: string;
  avg_focus_probability: number;
}

export interface SubjectMLMetric {
  subject_id: number;
  subject_code: string;
  subject_name: string;
  difficulty: number;
  time_estimation_ratio: number;
  sample_count: number;
  optimal_block_mins: number;
  crunch_mode_active: boolean;
}

export interface SlippageRiskMetric {
  event_id: number;
  exam_title: string;
  exam_date: string;
  days_until_exam: number;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  completion_pct: number;
  remaining_raw_hours: number;
  remaining_corrected_hours: number;
  predicted_capacity_hours: number;
  slippage_risk_pct: number;
  risk_level: string;
}

export interface MLInsights {
  beat_ai_today: BeatTheAIToday;
  peak_focus_heatmap: PeakFocusCell[];
  hourly_focus_curve: HourlyFocusPoint[];
  top_focus_windows: string[];
  subject_metrics: SubjectMLMetric[];
  slippage_risks: SlippageRiskMetric[];
  model_metadata: {
    seeded_at?: string;
    last_updated_at?: string;
    synthetic_days?: number;
    synthetic_sessions?: number;
    online_updates?: Record<string, number>;
    sklearn_baseline_metrics?: {
      study_hours_mae?: number;
      peak_focus_accuracy?: number;
    };
    artifacts?: string[];
  };
}

// Phase 5 — Hostel IOU Ledger & Hackathon Radar
export interface LedgerContact {
  id: number;
  name: string;
  nickname: string | null;
  upi_id: string | null;
  phone_optional: string | null;
}

export interface IOUEntry {
  id: number;
  contact_id: number;
  contact_name: string;
  amount_inr: number;
  direction: "i_owe" | "they_owe";
  category: string;
  note: string | null;
  entry_date: string;
  group_split_id: string | null;
  is_recurring: boolean;
  recurrence_day: number | null;
  last_generated_month: string | null;
  client_offline_id: string | null;
}

export interface Settlement {
  id: number;
  contact_id: number;
  contact_name: string;
  amount_inr: number;
  direction: "i_paid" | "they_paid";
  settlement_date: string;
  method: "upi" | "cash" | "offset";
  note: string | null;
}

export interface ContactLedgerSummary {
  contact: LedgerContact;
  total_they_owe_inr: number;
  total_i_owe_inr: number;
  total_i_paid_inr: number;
  total_they_paid_inr: number;
  net_balance_inr: number;
  balance_label: string;
  entries: IOUEntry[];
  settlements: Settlement[];
}

export interface LedgerSummary {
  total_they_owe_inr: number;
  total_i_owe_inr: number;
  net_overall_inr: number;
  contacts_count: number;
  recurring_templates_count: number;
  contacts: ContactLedgerSummary[];
}

export interface SimplifiedTransfer {
  from_person: string;
  to_person: string;
  amount_inr: number;
}

export interface DebtSimplifyResponse {
  original_count: number;
  minimized_count: number;
  transfers: SimplifiedTransfer[];
}

export interface UPILinkResponse {
  contact_id: number;
  contact_name: string;
  upi_id: string | null;
  amount_inr: number;
  direction: "i_owe" | "they_owe" | "settled";
  note: string;
  upi_uri: string | null;
}

export interface ReceiptCardResponse {
  contact_id: number;
  contact_name: string;
  net_balance_inr: number;
  balance_label: string;
  upi_uri: string | null;
  itemized_text: string;
  png_download_url: string;
  exported_png_filename: string;
}

export interface Hackathon {
  id: number;
  external_id: string;
  title: string;
  source_platform: string;
  url: string;
  description: string;
  themes: string[];
  mode: "online" | "offline" | "hybrid";
  city: string | null;
  lat: number | null;
  lng: number | null;
  distance_km: number | null;
  within_travel_radius: boolean;
  registration_deadline: string | null;
  hours_to_deadline: number | null;
  deadline_urgent_48h: boolean;
  start_date: string;
  end_date: string;
  domain_match_score: number;
  clash_status: "green" | "yellow" | "red";
  clash_details: string | null;
  user_status: "new" | "interested" | "registered" | "ignored";
  google_calendar_event_id: string | null;
}

export interface HackathonActionResponse {
  hackathon: Hackathon;
  prep_block_created: boolean;
  prep_block_summary: string | null;
  negative_weights_updated: Record<string, number>;
  gcal_synced: boolean;
  n8n_dispatched: boolean;
}
