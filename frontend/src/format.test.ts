import { describe, expect, it } from "vitest";

import { formatMetric, formatShanghaiTime, statusLabel } from "./format";

describe("formatters", () => {
  it("keeps missing metrics distinct from zero", () => {
    expect(formatMetric(null, 1)).toBe("—");
    expect(formatMetric(0, 1)).toBe("0.0");
    expect(formatMetric(25.86, 1)).toBe("25.9");
  });

  it("formats UTC timestamps in Asia/Shanghai", () => {
    expect(formatShanghaiTime("2026-07-31T00:00:00Z")).toContain("08:00:00");
    expect(formatShanghaiTime(null)).toBe("暂无上报");
  });

  it("maps stable status names", () => {
    expect(statusLabel("online")).toBe("在线");
    expect(statusLabel("sensor_check")).toBe("传感器复核");
    expect(statusLabel("unknown-value")).toBe("unknown-value");
  });
});
