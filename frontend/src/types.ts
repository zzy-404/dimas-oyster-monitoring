export type DashboardMode = "live" | "replay";
export type DashboardView = "overview" | "heart";

export type AutomaticAnalysisState =
  | "idle"
  | "running"
  | "succeeded"
  | "waiting"
  | "failed"
  | "disabled";

export interface AutomaticAnalysisStatus {
  enabled: boolean;
  state: AutomaticAnalysisState;
  interval_seconds: number;
  last_attempt_at: string | null;
  last_success_at: string | null;
  last_window_id: string | null;
  last_error_category: string | null;
  last_reused: boolean | null;
}

export interface WaterView {
  status: "empty" | "available";
  observed_at: string | null;
  age_seconds: number | null;
  stale: boolean;
  metrics: {
    temperature_c: number | null;
    salinity_ppt: number | null;
    ph: number | null;
    dissolved_oxygen_mg_l: number | null;
  };
  auxiliary: {
    conductivity_ms_cm: number | null;
    tds_mg_l: number | null;
  };
}

export type WaterMetricKey = keyof WaterView["metrics"];

export interface HeartChannel {
  oyster_id: string;
  sensor_channel: number;
  bpm: number | null;
  signal_quality: number | null;
  status: "valid" | "low_quality" | "missing";
  flags: string[];
  observed_at: string | null;
}

export interface HeartRateView {
  status: "available" | "not_connected";
  observed_at: string | null;
  channels: HeartChannel[];
}

export interface HeartIndividualProfile {
  oyster_id: string;
  bpm_mean: number | null;
  bpm_min: number | null;
  bpm_max: number | null;
  bpm_std: number | null;
  valid_minutes: number;
  expected_minutes: number;
  missing_rate: number;
  signal_quality: number | null;
  quality_flag: "good" | "usable" | "poor" | "missing";
  baseline_bpm: number | null;
  baseline_mad: number | null;
  deviation_pct: number | null;
  robust_z: number | null;
  direction: "elevated" | "depressed" | "stable" | "unknown";
  abnormal: boolean;
}

export interface HeartProfilesResponse {
  data_source: DashboardMode;
  synthetic: boolean;
  generated_at: string;
  window_id: string | null;
  window_start: string | null;
  window_end: string | null;
  expected_oyster_count: number;
  minimum_valid_oyster_count: number;
  valid_oyster_count: number;
  abnormal_oyster_count: number;
  abnormal_ratio: number;
  median_robust_z: number | null;
  group_direction: "elevated" | "depressed" | "mixed" | "stable" | "unknown";
  baseline_ready: boolean;
  individuals: HeartIndividualProfile[];
}

export interface DeviceView {
  status: "online" | "data_lag" | "offline" | "interface_error" | "unknown";
  platform_status: string | null;
  sync_status: string;
  last_attempt_at: string | null;
  last_success_at: string | null;
  last_observed_at: string | null;
  last_error_category: string | null;
}

export interface EvidenceItem {
  source: string;
  variable: string;
  observation: string;
  supports: string;
  reliability: "low" | "moderate" | "high";
}

export interface AnalysisResult {
  schema_version: "dimas.result.v1";
  window_id: string;
  analysis_route: string;
  status: string;
  risk_type: string;
  evidence_strength: string;
  summary: string;
  action: string;
  needs_human_review: boolean;
  event_context_used: boolean;
  eligible_for_detection_metric: boolean;
  trigger_reasons: string[];
  evidence: EvidenceItem[];
  agent_outputs: Record<string, unknown>;
  memory_candidate: Record<string, unknown> | null;
  processing: {
    data_source: DashboardMode;
    force_full_analysis: boolean;
    llm_invoked: boolean;
    llm_call_count: number;
  };
}

export interface AnalysisRun {
  analysis_id: string;
  window_id: string;
  run_id: string;
  tank_id: string;
  data_source: DashboardMode;
  workflow_version: string;
  status: "running" | "succeeded" | "failed" | "invalid";
  started_at: string;
  finished_at: string | null;
  latency_ms: number | null;
  request_sha256: string;
  result: AnalysisResult | null;
  error_category: string | null;
}

export interface AlertItem {
  alert_id: string;
  analysis_id: string;
  window_id: string;
  run_id: string;
  tank_id: string;
  risk_type: string;
  status: "open" | "acknowledged";
  title: string;
  summary: string;
  created_at: string;
  acknowledged_at: string | null;
}

export interface ReviewTaskItem {
  task_id: string;
  analysis_id: string;
  window_id: string;
  run_id: string;
  tank_id: string;
  task_type: "human_review" | "memory_candidate";
  status: "pending" | "approved" | "rejected";
  title: string;
  reason: string;
  created_at: string;
  resolved_at: string | null;
  resolution_note: string | null;
}

export interface DashboardResponse {
  generated_at: string;
  mode: DashboardMode;
  run_id: string;
  water: WaterView;
  heart_rate: HeartRateView;
  device: DeviceView;
  analysis: AnalysisRun | null;
  alerts: { open_count: number; items: AlertItem[] };
  review_tasks: { pending_count: number; items: ReviewTaskItem[] };
  automatic_analysis?: AutomaticAnalysisStatus;
  capabilities: {
    dify_configured: boolean;
    live_analysis_ready: boolean;
    replay_analysis_ready: boolean;
    heart_connected: boolean;
  };
}

export interface WaterSeriesPoint {
  observed_at: string;
  temperature_c: number | null;
  salinity_ppt: number | null;
  ph: number | null;
  dissolved_oxygen_mg_l: number | null;
  conductivity_ms_cm: number | null;
  tds_mg_l: number | null;
}

export interface HeartSeriesPoint extends HeartChannel {
  observed_at: string;
}

export interface SeriesResponse {
  hours: 1 | 6 | 24;
  start: string;
  end: string;
  water: WaterSeriesPoint[];
  heart_rate: HeartSeriesPoint[];
}

export interface ReplayCase {
  case_id: string;
  title: string;
  relative_path: string;
  payload_schema: "dimas.window.v2";
  window_id: string;
  expected_entry_route: string;
  verified_status: string;
  verified_risk_type: string;
  needs_human_review: boolean;
  display_focus: string;
  source_sha256: string;
}

export interface ExperimentEvent {
  event_id: string;
  run_id: string;
  tank_id: string;
  event_type: string;
  phase: string;
  visible_to_agents: boolean;
  event_start: string;
  event_end: string | null;
  note: string;
  created_at: string;
}

export interface EventInput {
  event_type: string;
  phase: string;
  visible_to_agents: boolean;
  event_start: string;
  event_end: string | null;
  note: string;
}

export interface AnalysisRequest {
  mode: DashboardMode;
  window_id?: string;
  case_id?: string;
}
