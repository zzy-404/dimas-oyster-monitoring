import { describe, expect, it } from "vitest";

import {
  canPlotDeviation,
  defaultOysterId,
  orderedDeviationRows,
  symmetricRobustZExtent,
} from "./heartChart";
import type { HeartIndividualProfile } from "../types";


function profile(
  oysterId: string,
  robustZ: number | null,
  quality: HeartIndividualProfile["quality_flag"] = "good",
): HeartIndividualProfile {
  return {
    oyster_id: oysterId,
    bpm_mean: robustZ === null ? null : 16,
    bpm_min: null,
    bpm_max: null,
    bpm_std: null,
    valid_minutes: robustZ === null ? 0 : 10,
    expected_minutes: 10,
    missing_rate: robustZ === null ? 1 : 0,
    signal_quality: quality === "poor" ? 0.3 : 0.9,
    quality_flag: quality,
    baseline_bpm: robustZ === null ? null : 15,
    baseline_mad: robustZ === null ? null : 1,
    deviation_pct: robustZ === null ? null : 6.67,
    robust_z: robustZ,
    direction: robustZ === null ? "unknown" : "stable",
    abnormal: false,
  };
}


describe("heart chart helpers", () => {
  it("uses a zero-centred axis without clipping the largest deviation", () => {
    expect(symmetricRobustZExtent([null, -0.4, 1.6])).toEqual([-1.8, 1.8]);
    expect(symmetricRobustZExtent([null, null])).toEqual([-1, 1]);
  });

  it("plots only baseline-ready profiles with usable quality", () => {
    expect(canPlotDeviation(true, profile("O01", 0.2))).toBe(true);
    expect(canPlotDeviation(false, profile("O01", 0.2))).toBe(false);
    expect(canPlotDeviation(true, profile("O01", 0.2, "poor"))).toBe(false);
    expect(canPlotDeviation(true, profile("O01", null))).toBe(false);
  });

  it("keeps O01 to O08 in fixed positions and fills missing rows", () => {
    const rows = orderedDeviationRows([profile("O03", 1.2)], true);
    expect(rows).toHaveLength(8);
    expect(rows.map((row) => row.oysterId)).toEqual([
      "O01", "O02", "O03", "O04", "O05", "O06", "O07", "O08",
    ]);
    expect(rows[2]).toMatchObject({ oysterId: "O03", comparable: true, robustZ: 1.2 });
    expect(rows[0]).toMatchObject({ oysterId: "O01", comparable: false, robustZ: null });
  });

  it("selects the first good or usable individual", () => {
    expect(defaultOysterId([profile("O01", null, "poor"), profile("O03", 0.2)])).toBe("O03");
    expect(defaultOysterId([])).toBe("O01");
  });
});
