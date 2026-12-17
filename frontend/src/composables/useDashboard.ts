import { computed, onMounted, onUnmounted, ref } from "vue";

import {
  acknowledgeAlert,
  ApiError,
  createEvent,
  getDashboard,
  getEvents,
  getHeartProfiles,
  getReplayCases,
  getSeries,
  resolveReviewTask,
  runAnalysis,
} from "../api";
import { hashForView, viewFromHash } from "../navigation";
import type {
  DashboardMode,
  DashboardResponse,
  DashboardView,
  EventInput,
  ExperimentEvent,
  HeartProfilesResponse,
  ReplayCase,
  SeriesResponse,
  WaterMetricKey,
} from "../types";


function errorText(error: unknown): string {
  const category = error instanceof ApiError ? error.category : "unknown_error";
  const names: Record<string, string> = {
    network_error: "无法连接服务",
    request_timeout: "请求超时",
    invalid_response: "服务返回格式无效",
    dify_not_configured: "Dify API 尚未配置",
    live_window_not_found: "尚未形成实时分析窗口",
    heart_data_not_ready: "真实心率尚未达到分析条件",
    replay_case_not_found: "回放案例不可用",
    analysis_mode_invalid: "分析模式无效",
  };
  return names[category] ?? category;
}


export function useDashboard() {
  const mode = ref<DashboardMode>("live");
  const activeView = ref<DashboardView>(viewFromHash(window.location.hash));
  const selectedWaterMetric = ref<WaterMetricKey>("dissolved_oxygen_mg_l");
  const selectedOysterId = ref("O01");
  const overviewHours = ref<1 | 6 | 24>(6);
  const heartHours = ref<1 | 6 | 24>(24);
  const dashboard = ref<DashboardResponse | null>(null);
  const overviewSeries = ref<SeriesResponse | null>(null);
  const heartSeries = ref<SeriesResponse | null>(null);
  const overviewEvents = ref<ExperimentEvent[]>([]);
  const heartEvents = ref<ExperimentEvent[]>([]);
  const heartProfiles = ref<HeartProfilesResponse | null>(null);
  const replayCases = ref<ReplayCase[]>([]);
  const selectedCaseId = ref("");
  const dashboardError = ref("");
  const overviewSeriesError = ref("");
  const overviewEventsError = ref("");
  const heartSeriesError = ref("");
  const heartEventsError = ref("");
  const heartProfilesError = ref("");
  const loading = ref(true);
  const analysisRunning = ref(false);
  const actionBusy = ref(false);
  const eventDialogOpen = ref(false);
  const toast = ref<{ tone: "success" | "error"; message: string } | null>(null);
  let dashboardTimer: number | undefined;
  let overviewTimer: number | undefined;
  let heartLoadPromise: Promise<void> | null = null;

  const canRunAnalysis = computed(() => {
    if (!dashboard.value || analysisRunning.value) return false;
    return mode.value === "live"
      ? dashboard.value.capabilities.live_analysis_ready
      : dashboard.value.capabilities.replay_analysis_ready && Boolean(selectedCaseId.value);
  });

  const analysisDisabledReason = computed(() => {
    if (analysisRunning.value) return "分析正在运行";
    if (!dashboard.value) return "服务数据尚未载入";
    if (!dashboard.value.capabilities.dify_configured) return "Dify API 尚未配置";
    if (mode.value === "replay" && !selectedCaseId.value) return "请选择回放案例";
    if (mode.value === "live" && !dashboard.value.capabilities.heart_connected) {
      return "心率通道尚未接入，真实监测分析暂不可用";
    }
    return "当前窗口尚未满足分析条件";
  });

  async function loadDashboard(silent = false): Promise<void> {
    try {
      dashboard.value = await getDashboard(mode.value);
      dashboardError.value = "";
    } catch (error) {
      dashboardError.value = errorText(error);
      if (!silent) throw error;
    }
  }

  async function loadOverviewSeries(silent = false): Promise<void> {
    try {
      overviewSeries.value = await getSeries(overviewHours.value, mode.value);
      overviewSeriesError.value = "";
    } catch (error) {
      overviewSeriesError.value = errorText(error);
      if (!silent) throw error;
    }
  }

  async function loadOverviewEvents(silent = false): Promise<void> {
    try {
      overviewEvents.value = (await getEvents(overviewHours.value)).items;
      overviewEventsError.value = "";
    } catch (error) {
      overviewEventsError.value = errorText(error);
      if (!silent) throw error;
    }
  }

  async function loadOverviewContext(silent = false): Promise<void> {
    await Promise.allSettled([
      loadOverviewSeries(silent),
      loadOverviewEvents(silent),
    ]);
  }

  async function loadHeartSeries(silent = false): Promise<void> {
    try {
      heartSeries.value = await getSeries(heartHours.value, mode.value);
      heartSeriesError.value = "";
    } catch (error) {
      heartSeriesError.value = errorText(error);
      if (!silent) throw error;
    }
  }

  async function loadHeartEvents(silent = false): Promise<void> {
    try {
      heartEvents.value = (await getEvents(heartHours.value)).items;
      heartEventsError.value = "";
    } catch (error) {
      heartEventsError.value = errorText(error);
      if (!silent) throw error;
    }
  }

  async function loadHeartProfiles(silent = false): Promise<void> {
    try {
      heartProfiles.value = await getHeartProfiles(mode.value);
      heartProfilesError.value = "";
    } catch (error) {
      heartProfilesError.value = errorText(error);
      if (!silent) throw error;
    }
  }

  async function loadHeartView(): Promise<void> {
    if (heartLoadPromise) return heartLoadPromise;
    heartLoadPromise = Promise.allSettled([
      loadHeartSeries(true),
      loadHeartEvents(true),
      loadHeartProfiles(true),
    ]).then(() => undefined).finally(() => {
      heartLoadPromise = null;
    });
    return heartLoadPromise;
  }

  async function loadReplayCases(): Promise<void> {
    try {
      const response = await getReplayCases();
      replayCases.value = response.items;
      const preferred = response.items.find((item) => item.case_id === "C10_DO_DECLINE_6");
      selectedCaseId.value = preferred?.case_id ?? response.items[0]?.case_id ?? "";
    } catch (error) {
      showToast("error", errorText(error));
    }
  }

  async function refreshAll(silent = false): Promise<void> {
    if (!silent) loading.value = true;
    const results = await Promise.allSettled([
      loadDashboard(true),
      loadOverviewContext(true),
      replayCases.value.length ? Promise.resolve() : loadReplayCases(),
      activeView.value === "heart"
        ? loadHeartView()
        : Promise.resolve(),
    ]);
    if (!silent && results.every((item) => item.status === "rejected")) {
      showToast("error", "服务数据暂不可用");
    }
    loading.value = false;
  }

  async function setMode(value: DashboardMode): Promise<void> {
    mode.value = value;
    await loadDashboard(true);
    if (activeView.value === "heart") await loadHeartView();
  }

  async function setActiveView(view: DashboardView): Promise<void> {
    activeView.value = view;
    const hash = hashForView(view);
    if (window.location.hash !== hash) window.location.hash = hash;
    if (view === "heart") await loadHeartView();
  }

  async function setOverviewHours(value: 1 | 6 | 24): Promise<void> {
    overviewHours.value = value;
    await loadOverviewContext(true);
  }

  async function setHeartHours(value: 1 | 6 | 24): Promise<void> {
    heartHours.value = value;
    await loadHeartView();
  }

  async function executeAnalysis(): Promise<void> {
    if (!canRunAnalysis.value) return;
    analysisRunning.value = true;
    try {
      const response = await runAnalysis(
        mode.value === "live"
          ? { mode: "live" }
          : { mode: "replay", case_id: selectedCaseId.value },
      );
      showToast("success", response.reused ? "已载入现有分析" : "分析已完成");
      await loadDashboard(true);
      if (activeView.value === "heart") await loadHeartView();
    } catch (error) {
      showToast("error", errorText(error));
    } finally {
      analysisRunning.value = false;
    }
  }

  async function confirmAlert(alertId: string): Promise<void> {
    actionBusy.value = true;
    try {
      await acknowledgeAlert(alertId);
      showToast("success", "预警已确认");
      await loadDashboard(true);
    } catch (error) {
      showToast("error", errorText(error));
    } finally {
      actionBusy.value = false;
    }
  }

  async function resolveTask(
    taskId: string,
    decision: "approved" | "rejected",
  ): Promise<void> {
    actionBusy.value = true;
    try {
      await resolveReviewTask(taskId, decision, "网页人工复核");
      showToast("success", decision === "approved" ? "待办已批准" : "待办已拒绝");
      await loadDashboard(true);
    } catch (error) {
      showToast("error", errorText(error));
    } finally {
      actionBusy.value = false;
    }
  }

  async function submitEvent(input: EventInput): Promise<void> {
    actionBusy.value = true;
    try {
      await createEvent(input);
      eventDialogOpen.value = false;
      showToast("success", "事件已登记");
      await Promise.allSettled([
        loadDashboard(true),
        loadOverviewEvents(true),
        activeView.value === "heart"
          ? loadHeartEvents(true)
          : Promise.resolve(),
      ]);
    } catch (error) {
      showToast("error", errorText(error));
    } finally {
      actionBusy.value = false;
    }
  }

  function showToast(tone: "success" | "error", message: string): void {
    toast.value = { tone, message };
    window.setTimeout(() => {
      toast.value = null;
    }, 3200);
  }

  async function syncViewFromHash(): Promise<void> {
    const next = viewFromHash(window.location.hash);
    if (next === activeView.value) return;
    activeView.value = next;
    if (next === "heart") await loadHeartView();
  }

  const hashListener = () => {
    void syncViewFromHash();
  };

  onMounted(async () => {
    const canonicalHash = hashForView(activeView.value);
    if (window.location.hash !== canonicalHash) {
      window.history.replaceState(null, "", canonicalHash);
    }
    window.addEventListener("hashchange", hashListener);
    await refreshAll();
    dashboardTimer = window.setInterval(() => loadDashboard(true), 30_000);
    overviewTimer = window.setInterval(() => loadOverviewContext(true), 60_000);
  });

  onUnmounted(() => {
    window.removeEventListener("hashchange", hashListener);
    if (dashboardTimer !== undefined) window.clearInterval(dashboardTimer);
    if (overviewTimer !== undefined) window.clearInterval(overviewTimer);
  });

  return {
    mode,
    activeView,
    selectedWaterMetric,
    selectedOysterId,
    overviewHours,
    heartHours,
    dashboard,
    overviewSeries,
    heartSeries,
    overviewEvents,
    heartEvents,
    heartProfiles,
    replayCases,
    selectedCaseId,
    dashboardError,
    overviewSeriesError,
    overviewEventsError,
    heartSeriesError,
    heartEventsError,
    heartProfilesError,
    loading,
    analysisRunning,
    actionBusy,
    eventDialogOpen,
    toast,
    canRunAnalysis,
    analysisDisabledReason,
    refreshAll,
    setMode,
    setActiveView,
    setOverviewHours,
    setHeartHours,
    executeAnalysis,
    confirmAlert,
    resolveTask,
    submitEvent,
    hours: overviewHours,
    series: overviewSeries,
    seriesError: overviewSeriesError,
    setHours: setOverviewHours,
  };
}
