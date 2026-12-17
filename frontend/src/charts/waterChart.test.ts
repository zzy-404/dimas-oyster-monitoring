import { describe, expect, it } from "vitest";

import { filterEventsInRange, metricExtrema, WATER_METRICS } from "./waterChart";
import type { ExperimentEvent } from "../types";


const event = (eventStart: string, eventEnd: string | null = null): ExperimentEvent => ({
  event_id: eventStart,
  run_id: "run_001",
  tank_id: "tank01",
  event_type: "feeding",
  phase: "during",
  visible_to_agents: true,
  event_start: eventStart,
  event_end: eventEnd,
  note: "",
  created_at: eventStart,
});


describe("water chart helpers", () => {
  it("defines exactly the four paper water metrics", () => {
    expect(WATER_METRICS.map((item) => item.key)).toEqual([
      "temperature_c",
      "salinity_ppt",
      "ph",
      "dissolved_oxygen_mg_l",
    ]);
  });

  it("ignores missing values when locating extrema", () => {
    expect(metricExtrema([null, 2.4, 1.8, null, 3.1])).toEqual({
      min: { index: 2, value: 1.8 },
      max: { index: 4, value: 3.1 },
      validCount: 3,
    });
    expect(metricExtrema([null, null])).toEqual({ min: null, max: null, validCount: 0 });
  });

  it("keeps only events that overlap the visible interval", () => {
    const events = [
      event("2026-08-01T00:10:00Z"),
      event("2026-08-01T00:50:00Z", "2026-08-01T01:10:00Z"),
      event("2026-08-01T02:00:00Z"),
    ];
    expect(filterEventsInRange(events, "2026-08-01T01:00:00Z", "2026-08-01T01:30:00Z"))
      .toEqual([events[1]]);
  });
});
