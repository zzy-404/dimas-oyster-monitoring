import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import HeartGrid from "./HeartGrid.vue";
import type { HeartRateView } from "../types";


function emptyHeart(): HeartRateView {
  return {
    status: "not_connected",
    observed_at: null,
    channels: Array.from({ length: 8 }, (_, index) => ({
      oyster_id: `O${String(index + 1).padStart(2, "0")}`,
      sensor_channel: index,
      bpm: null,
      signal_quality: null,
      status: "missing",
      flags: ["channel_missing"],
      observed_at: null,
    })),
  };
}


describe("HeartGrid", () => {
  it("renders eight stable empty channel cells without fake zero BPM", () => {
    const wrapper = mount(HeartGrid, { props: { heart: emptyHeart() } });

    expect(wrapper.findAll('[data-testid="heart-channel"]')).toHaveLength(8);
    expect(wrapper.text()).toContain("O01");
    expect(wrapper.text()).toContain("O08");
    expect(wrapper.text()).toContain("未接入");
    expect(wrapper.text()).not.toContain("0 BPM");
  });

  it("opens only valid oyster profiles", async () => {
    const heart = emptyHeart();
    heart.channels[2] = {
      ...heart.channels[2],
      bpm: 17,
      signal_quality: 0.94,
      status: "valid",
      flags: [],
      observed_at: "2026-08-01T01:00:00Z",
    };
    const wrapper = mount(HeartGrid, { props: { heart } });
    const channels = wrapper.findAll('[data-testid="heart-channel"]');

    await channels[0].trigger("click");
    expect(wrapper.emitted("select")).toBeUndefined();
    await channels[2].trigger("click");
    expect(wrapper.emitted("select")?.[0]).toEqual(["O03"]);
  });
});
