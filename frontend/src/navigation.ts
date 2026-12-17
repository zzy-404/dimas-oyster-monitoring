import type { DashboardView } from "./types";


export function viewFromHash(hash: string): DashboardView {
  return hash === "#heart" ? "heart" : "overview";
}


export function hashForView(view: DashboardView): string {
  return view === "heart" ? "#heart" : "#overview";
}
