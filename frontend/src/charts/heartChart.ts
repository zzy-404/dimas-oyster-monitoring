import type { HeartIndividualProfile } from "../types";


export const OYSTER_IDS = Array.from(
  { length: 8 },
  (_, index) => `O${String(index + 1).padStart(2, "0")}`,
);


export interface DeviationRow {
  oysterId: string;
  profile: HeartIndividualProfile | null;
  comparable: boolean;
  robustZ: number | null;
}


export function symmetricRobustZExtent(values: Array<number | null>): [number, number] {
  const maxAbs = values.reduce<number>((current, value) =>
    value === null || !Number.isFinite(value)
      ? current
      : Math.max(current, Math.abs(value)), 0);
  const bound = Math.ceil(Math.max(1, maxAbs * 1.1) * 10) / 10;
  return [-bound, bound];
}


export function canPlotDeviation(
  baselineReady: boolean,
  profile: HeartIndividualProfile | null,
): boolean {
  return baselineReady
    && profile !== null
    && (profile.quality_flag === "good" || profile.quality_flag === "usable")
    && profile.robust_z !== null
    && Number.isFinite(profile.robust_z);
}


export function orderedDeviationRows(
  profiles: HeartIndividualProfile[],
  baselineReady: boolean,
): DeviationRow[] {
  const byOyster = new Map(profiles.map((profile) => [profile.oyster_id, profile]));
  return OYSTER_IDS.map((oysterId) => {
    const profile = byOyster.get(oysterId) ?? null;
    const comparable = canPlotDeviation(baselineReady, profile);
    return {
      oysterId,
      profile,
      comparable,
      robustZ: comparable ? profile?.robust_z ?? null : null,
    };
  });
}


export function defaultOysterId(profiles: HeartIndividualProfile[]): string {
  return profiles.find((profile) =>
    (profile.quality_flag === "good" || profile.quality_flag === "usable")
    && profile.bpm_mean !== null,
  )?.oyster_id ?? "O01";
}
