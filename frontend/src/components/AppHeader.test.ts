import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import AppHeader from "./AppHeader.vue";


const props = {
  activeView: "overview" as const,
  runId: "run_001",
  device: {
    status: "unknown" as const,
    platform_status: null,
    sync_status: "unknown",
    last_attempt_at: null,
    last_success_at: null,
    last_observed_at: null,
    last_error_category: null,
  },
  replayCases: [],
  selectedCaseId: "",
  canAnalyze: true,
  analyzing: false,
  analysisDisabledReason: "",
  automaticAnalysis: {
    enabled: true,
    state: "waiting" as const,
    interval_seconds: 600,
    last_attempt_at: null,
    last_success_at: null,
    last_window_id: null,
    last_error_category: "live_window_not_found",
    last_reused: null,
  },
};


describe("AppHeader analysis controls", () => {
  it("hides manual analysis in live monitoring mode", () => {
    const wrapper = mount(AppHeader, {
      props: { ...props, mode: "live" as const },
    });

    expect(wrapper.find("button.command-button").exists()).toBe(false);
    expect(wrapper.find(".auto-analysis-status").exists()).toBe(true);
  });

  it("keeps manual analysis in replay mode", () => {
    const wrapper = mount(AppHeader, {
      props: { ...props, mode: "replay" as const },
    });

    expect(wrapper.find("button.command-button").exists()).toBe(true);
    expect(wrapper.find(".case-select").exists()).toBe(true);
  });
});
