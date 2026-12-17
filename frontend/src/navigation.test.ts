import { describe, expect, it } from "vitest";

import { hashForView, viewFromHash } from "./navigation";


describe("dashboard navigation", () => {
  it("maps known hashes and falls back to the overview", () => {
    expect(viewFromHash("")).toBe("overview");
    expect(viewFromHash("#overview")).toBe("overview");
    expect(viewFromHash("#heart")).toBe("heart");
    expect(viewFromHash("#unknown")).toBe("overview");
  });

  it("creates stable hashes for both views", () => {
    expect(hashForView("overview")).toBe("#overview");
    expect(hashForView("heart")).toBe("#heart");
  });
});
