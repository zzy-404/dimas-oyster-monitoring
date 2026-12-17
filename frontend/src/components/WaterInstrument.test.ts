import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import type { WaterView } from "../types";
import WaterInstrument from "./WaterInstrument.vue";


const water: WaterView = {
  status: "available",
  observed_at: "2026-08-01T01:00:00Z",
  age_seconds: 20,
  stale: false,
  metrics: {
    temperature_c: 25.4,
    salinity_ppt: 24.8,
    ph: 8.12,
    dissolved_oxygen_mg_l: 6.35,
  },
  auxiliary: { conductivity_ms_cm: 38.2, tds_mg_l: 24000 },
};


describe("WaterInstrument", () => {
  it("uses all four metrics as accessible chart selectors", async () => {
    const wrapper = mount(WaterInstrument, {
      props: { water, selectedMetric: "dissolved_oxygen_mg_l" },
    });
    const buttons = wrapper.findAll('[data-testid="water-metric"]');

    expect(buttons).toHaveLength(4);
    expect(buttons[3].attributes("aria-pressed")).toBe("true");
    await buttons[0].trigger("click");
    expect(wrapper.emitted("metricChange")?.[0]).toEqual(["temperature_c"]);
  });

  it("keeps missing data distinct from numeric zero", () => {
    const empty = structuredClone(water);
    empty.metrics.temperature_c = null;
    const wrapper = mount(WaterInstrument, {
      props: { water: empty, selectedMetric: "temperature_c" },
    });

    expect(wrapper.text()).toContain("—");
    expect(wrapper.text()).not.toContain("0.0 °C");
  });
});
