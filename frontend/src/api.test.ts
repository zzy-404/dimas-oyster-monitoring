import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, getDashboard, getHeartProfiles, getSeries, runAnalysis } from "./api";

describe("API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns typed dashboard JSON", async () => {
    const payload = { mode: "live", run_id: "run_001" };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(getDashboard("live")).resolves.toEqual(payload);
    expect(fetch).toHaveBeenCalledWith(
      "/api/v1/dashboard?mode=live",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
  });

  it("uses the backend detail for non-success responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "heart_data_not_ready" }), {
          status: 409,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(runAnalysis({ mode: "live" })).rejects.toMatchObject({
      category: "heart_data_not_ready",
      status: 409,
    } satisfies Partial<ApiError>);
  });

  it("loads the live heart profile snapshot", async () => {
    const payload = { window_id: null, baseline_ready: false, individuals: [] };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(getHeartProfiles()).resolves.toEqual(payload);
    expect(fetch).toHaveBeenCalledWith(
      "/api/v1/heart-profiles?mode=live",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
  });

  it("keeps replay heart data explicitly scoped to replay mode", async () => {
    const payload = { data_source: "replay", synthetic: true, individuals: [] };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ).mockResolvedValueOnce(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(getHeartProfiles("replay")).resolves.toEqual(payload);
    expect(fetch).toHaveBeenCalledWith(
      "/api/v1/heart-profiles?mode=replay",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );

    await expect(getSeries(1, "replay")).resolves.toEqual(payload);
    expect(fetch).toHaveBeenCalledWith(
      "/api/v1/series?hours=1&mode=replay",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
  });

  it("classifies invalid JSON without exposing response text", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("private response", {
          status: 200,
          headers: { "Content-Type": "text/plain" },
        }),
      ),
    );

    await expect(getDashboard("live")).rejects.toMatchObject({
      category: "invalid_response",
    } satisfies Partial<ApiError>);
  });
});
