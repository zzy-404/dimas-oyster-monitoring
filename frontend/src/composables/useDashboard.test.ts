import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent, h } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../api";
import type {
  DashboardResponse,
  ExperimentEvent,
  HeartProfilesResponse,
  SeriesResponse,
} from "../types";
import { useDashboard } from "./useDashboard";


vi.mock("../api", () => ({
  acknowledgeAlert: vi.fn(),
  createEvent: vi.fn(),
  getDashboard: vi.fn(),
  getEvents: vi.fn(),
  getHeartProfiles: vi.fn(),
  getReplayCases: vi.fn(),
  getSeries: vi.fn(),
  resolveReviewTask: vi.fn(),
  runAnalysis: vi.fn(),
  ApiError: class ApiError extends Error {
    category: string;
    constructor(category: string) {
      super(category);
      this.category = category;
    }
  },
}));


const dashboard: DashboardResponse = {
  generated_at: "2026-08-01T01:00:00Z",
  mode: "live",
  run_id: "run_001",
  water: {
    status: "empty",
    observed_at: null,
    age_seconds: null,
    stale: true,
    metrics: {
      temperature_c: null,
      salinity_ppt: null,
      ph: null,
      dissolved_oxygen_mg_l: null,
    },
    auxiliary: { conductivity_ms_cm: null, tds_mg_l: null },
  },
  heart_rate: { status: "not_connected", observed_at: null, channels: [] },
  device: {
    status: "unknown",
    platform_status: null,
    sync_status: "unknown",
    last_attempt_at: null,
    last_success_at: null,
    last_observed_at: null,
    last_error_category: null,
  },
  analysis: null,
  alerts: { open_count: 0, items: [] },
  review_tasks: { pending_count: 0, items: [] },
  capabilities: {
    dify_configured: true,
    live_analysis_ready: false,
    replay_analysis_ready: true,
    heart_connected: false,
  },
};

const emptySeries = (hours: 1 | 6 | 24): SeriesResponse => ({
  hours,
  start: "2026-08-01T00:00:00Z",
  end: "2026-08-01T01:00:00Z",
  water: [],
  heart_rate: [],
});

const profiles: HeartProfilesResponse = {
  data_source: "live",
  synthetic: false,
  generated_at: "2026-08-01T01:00:00Z",
  window_id: null,
  window_start: null,
  window_end: null,
  expected_oyster_count: 8,
  minimum_valid_oyster_count: 6,
  valid_oyster_count: 0,
  abnormal_oyster_count: 0,
  abnormal_ratio: 0,
  median_robust_z: null,
  group_direction: "unknown",
  baseline_ready: false,
  individuals: [],
};

const event: ExperimentEvent = {
  event_id: "event-001",
  run_id: "run_001",
  tank_id: "tank01",
  event_type: "feeding",
  phase: "during",
  visible_to_agents: true,
  event_start: "2026-08-01T00:30:00Z",
  event_end: null,
  note: "",
  created_at: "2026-08-01T00:30:00Z",
};


describe("useDashboard dual-view loading", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.location.hash = "#overview";
    vi.mocked(api.getDashboard).mockResolvedValue(dashboard);
    vi.mocked(api.getSeries).mockImplementation(async (hours) => emptySeries(hours));
    vi.mocked(api.getEvents).mockResolvedValue({ count: 0, items: [] });
    vi.mocked(api.getHeartProfiles).mockResolvedValue(profiles);
    vi.mocked(api.getReplayCases).mockResolvedValue({ count: 0, items: [] });
    vi.mocked(api.createEvent).mockResolvedValue(event);
  });

  it("loads live heart data only after the heart view is opened", async () => {
    let state!: ReturnType<typeof useDashboard>;
    const Host = defineComponent({
      setup() {
        state = useDashboard();
        return () => h("div");
      },
    });
    const wrapper = mount(Host);
    await flushPromises();

    expect(api.getSeries).toHaveBeenCalledWith(6, "live");
    expect(api.getHeartProfiles).not.toHaveBeenCalled();

    await state.setActiveView("heart");
    await flushPromises();
    expect(api.getHeartProfiles).toHaveBeenCalledWith("live");
    expect(api.getHeartProfiles).toHaveBeenCalledTimes(1);
    expect(api.getSeries).toHaveBeenCalledWith(24, "live");
    expect(api.getEvents).toHaveBeenCalledWith(24);

    await state.setActiveView("overview");
    await state.setMode("replay");
    await state.setActiveView("heart");
    await flushPromises();
    expect(api.getHeartProfiles).toHaveBeenCalledWith("replay");
    expect(api.getHeartProfiles).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  it("keeps overview and heart ranges independent and refreshes events after registration", async () => {
    let state!: ReturnType<typeof useDashboard>;
    const Host = defineComponent({
      setup() {
        state = useDashboard();
        return () => h("div");
      },
    });
    const wrapper = mount(Host);
    await flushPromises();

    await state.setOverviewHours(1);
    await state.setActiveView("heart");
    await flushPromises();
    expect(state.overviewHours.value).toBe(1);
    expect(state.heartHours.value).toBe(24);

    vi.mocked(api.getEvents).mockClear();
    await state.setActiveView("overview");
    await state.submitEvent({
      event_type: "feeding",
      phase: "during",
      visible_to_agents: true,
      event_start: event.event_start,
      event_end: null,
      note: "",
    });
    expect(api.getEvents).toHaveBeenCalledWith(1);
    wrapper.unmount();
  });
});
