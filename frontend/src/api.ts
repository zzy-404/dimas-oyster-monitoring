import type {
  AlertItem,
  AnalysisRequest,
  AnalysisRun,
  DashboardMode,
  DashboardResponse,
  EventInput,
  ExperimentEvent,
  HeartProfilesResponse,
  ReplayCase,
  ReviewTaskItem,
  SeriesResponse,
} from "./types";

export class ApiError extends Error {
  readonly category: string;
  readonly status: number | null;

  constructor(category: string, status: number | null = null) {
    super(category);
    this.name = "ApiError";
    this.category = category;
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs = 15_000,
): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    let response: Response;
    try {
      response = await fetch(path, {
        ...options,
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...options.headers,
        },
        signal: controller.signal,
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        throw new ApiError("request_timeout");
      }
      throw new ApiError("network_error");
    }
    const contentType = response.headers.get("Content-Type") ?? "";
    if (!contentType.includes("application/json")) {
      throw new ApiError("invalid_response", response.status);
    }
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      throw new ApiError("invalid_response", response.status);
    }
    if (!response.ok) {
      const detail =
        typeof payload === "object" && payload !== null && "detail" in payload
          ? String((payload as { detail: unknown }).detail)
          : "http_error";
      throw new ApiError(detail, response.status);
    }
    return payload as T;
  } finally {
    window.clearTimeout(timeout);
  }
}

export const getDashboard = (mode: DashboardMode) =>
  request<DashboardResponse>(`/api/v1/dashboard?mode=${mode}`);

export const getSeries = (hours: 1 | 6 | 24, mode: DashboardMode = "live") =>
  request<SeriesResponse>(`/api/v1/series?hours=${hours}&mode=${mode}`);

export const getHeartProfiles = (mode: DashboardMode = "live") =>
  request<HeartProfilesResponse>(`/api/v1/heart-profiles?mode=${mode}`);

export const getReplayCases = () =>
  request<{ count: number; items: ReplayCase[] }>("/api/v1/replay-cases");

export const runAnalysis = (input: AnalysisRequest) =>
  request<{ reused: boolean; analysis: AnalysisRun }>(
    "/api/v1/analysis/run",
    { method: "POST", body: JSON.stringify(input) },
    210_000,
  );

export const getAlerts = () =>
  request<{ open_count: number; items: AlertItem[] }>("/api/v1/alerts");

export const acknowledgeAlert = (alertId: string) =>
  request<{ status: string; alert_id: string }>(
    `/api/v1/alerts/${encodeURIComponent(alertId)}/acknowledge`,
    { method: "PATCH" },
  );

export const getReviewTasks = () =>
  request<{ pending_count: number; items: ReviewTaskItem[] }>(
    "/api/v1/review-tasks",
  );

export const resolveReviewTask = (
  taskId: string,
  decision: "approved" | "rejected",
  note: string,
) =>
  request<{ status: string; task_id: string }>(
    `/api/v1/review-tasks/${encodeURIComponent(taskId)}`,
    { method: "PATCH", body: JSON.stringify({ decision, note }) },
  );

export const getEvents = (hours = 24) =>
  request<{ count: number; items: ExperimentEvent[] }>(
    `/api/v1/events?hours=${hours}`,
  );

export const createEvent = (input: EventInput) =>
  request<ExperimentEvent>("/api/v1/events", {
    method: "POST",
    body: JSON.stringify(input),
  });
