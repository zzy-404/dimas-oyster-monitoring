import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import type {
  HeartIndividualProfile,
  HeartProfilesResponse,
  HeartRateView,
} from "../types";
import HeartArchiveView from "./HeartArchiveView.vue";


function emptyHeart(): HeartRateView {
  return {
    status: "not_connected",
    observed_at: null,
    channels: Array.from({ length: 8 }, (_, index) => ({
      oyster_id: `O${String(index + 1).padStart(2, "0")}`,
      sensor_channel: index,
      bpm: null,
      signal_quality: null,
      status: "missing" as const,
      flags: ["channel_missing"],
      observed_at: null,
    })),
  };
}

function emptyIndividual(oysterId: string): HeartIndividualProfile {
  return {
    oyster_id: oysterId,
    bpm_mean: null,
    bpm_min: null,
    bpm_max: null,
    bpm_std: null,
    valid_minutes: 0,
    expected_minutes: 10,
    missing_rate: 1,
    signal_quality: null,
    quality_flag: "missing",
    baseline_bpm: null,
    baseline_mad: null,
    deviation_pct: null,
    robust_z: null,
    direction: "unknown",
    abnormal: false,
  };
}

function emptyProfiles(): HeartProfilesResponse {
  return {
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
    individuals: Array.from({ length: 8 }, (_, index) => emptyIndividual(`O${String(index + 1).padStart(2, "0")}`)),
  };
}


describe("HeartArchiveView", () => {
  it("keeps current values and deviations empty before real heart data", () => {
    const wrapper = mount(HeartArchiveView, {
      props: {
        mode: "live",
        heart: emptyHeart(),
        series: null,
        profiles: emptyProfiles(),
        events: [],
        selectedOysterId: "O01",
        hours: 24,
        seriesError: "",
        profilesError: "",
        eventsError: "",
      },
    });

    expect(wrapper.findAll('[data-testid="heart-channel"]')).toHaveLength(8);
    expect(wrapper.text()).toContain("心率通道尚未接入");
    expect(wrapper.text()).toContain("个体基线建立中");
    expect(wrapper.find('[data-testid="heart-deviation-empty"]').exists()).toBe(true);
    expect(wrapper.text()).not.toMatch(/\b0\s*BPM\b/);
    expect(wrapper.text()).not.toContain("稳健 z 分数 0");
  });

  it("labels replay heart profiles as software demo data", () => {
    const wrapper = mount(HeartArchiveView, {
      props: {
        mode: "replay",
        heart: emptyHeart(),
        series: null,
        profiles: emptyProfiles(),
        events: [],
        selectedOysterId: "O01",
        hours: 24,
        seriesError: "",
        profilesError: "",
        eventsError: "",
      },
    });

    expect(wrapper.text()).toContain("软件演示数据");
    expect(wrapper.text()).toContain("真实监测切换后不保留");
    expect(wrapper.find('[data-testid="heart-deviation-empty"]').exists()).toBe(true);
  });
});
