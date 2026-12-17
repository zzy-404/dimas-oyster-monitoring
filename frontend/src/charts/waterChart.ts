import type { ExperimentEvent, WaterMetricKey } from "../types";


export interface WaterMetricDefinition {
  key: WaterMetricKey;
  label: string;
  unit: string;
  digits: number;
  color: string;
  tone: "temp" | "salt" | "ph" | "do";
}


export const WATER_METRICS: readonly WaterMetricDefinition[] = [
  { key: "temperature_c", label: "水温", unit: "°C", digits: 1, color: "#DF5F52", tone: "temp" },
  { key: "salinity_ppt", label: "盐度", unit: "ppt", digits: 2, color: "#3E7FC0", tone: "salt" },
  { key: "ph", label: "pH", unit: "", digits: 2, color: "#B4770C", tone: "ph" },
  { key: "dissolved_oxygen_mg_l", label: "溶解氧", unit: "mg/L", digits: 2, color: "#158C78", tone: "do" },
] as const;


export function waterMetric(key: WaterMetricKey): WaterMetricDefinition {
  const definition = WATER_METRICS.find((item) => item.key === key);
  if (!definition) throw new Error(`未知水质参数：${key}`);
  return definition;
}


export interface ExtremaPoint {
  index: number;
  value: number;
}


export function metricExtrema(values: Array<number | null>): {
  min: ExtremaPoint | null;
  max: ExtremaPoint | null;
  validCount: number;
} {
  const valid = values.flatMap((value, index) =>
    value !== null && Number.isFinite(value) ? [{ index, value }] : [],
  );
  if (!valid.length) return { min: null, max: null, validCount: 0 };
  return {
    min: valid.reduce((best, item) => item.value < best.value ? item : best),
    max: valid.reduce((best, item) => item.value > best.value ? item : best),
    validCount: valid.length,
  };
}


export function filterEventsInRange(
  events: ExperimentEvent[],
  start: string,
  end: string,
): ExperimentEvent[] {
  const startMs = Date.parse(start);
  const endMs = Date.parse(end);
  if (!Number.isFinite(startMs) || !Number.isFinite(endMs) || startMs >= endMs) return [];
  return events.filter((event) => {
    const eventStart = Date.parse(event.event_start);
    const eventEnd = event.event_end === null ? eventStart : Date.parse(event.event_end);
    return Number.isFinite(eventStart)
      && Number.isFinite(eventEnd)
      && eventStart <= endMs
      && eventEnd >= startMs;
  });
}
