<script setup lang="ts">
import { RefreshCw, ServerOff } from "lucide-vue-next";
import { computed } from "vue";

import ActionQueue from "./components/ActionQueue.vue";
import AnalysisPanel from "./components/AnalysisPanel.vue";
import AppHeader from "./components/AppHeader.vue";
import AppToast from "./components/AppToast.vue";
import EventDialog from "./components/EventDialog.vue";
import HeartArchiveView from "./components/HeartArchiveView.vue";
import HeartGrid from "./components/HeartGrid.vue";
import TrendPanel from "./components/TrendPanel.vue";
import WaterInstrument from "./components/WaterInstrument.vue";
import { useDashboard } from "./composables/useDashboard";
import { formatShanghaiTime } from "./format";
import type { DeviceView } from "./types";

const {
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
} = useDashboard();

const unknownDevice: DeviceView = {
  status: "unknown",
  platform_status: null,
  sync_status: "unknown",
  last_attempt_at: null,
  last_success_at: null,
  last_observed_at: null,
  last_error_category: null,
};

const device = computed(() => dashboard.value?.device ?? unknownDevice);

function selectReplayCase(value: string): void {
  selectedCaseId.value = value;
}

async function openHeartProfile(oysterId: string): Promise<void> {
  selectedOysterId.value = oysterId;
  await setActiveView("heart");
}
</script>

<template>
  <div class="app-shell">
    <AppHeader
      :active-view="activeView"
      :mode="mode"
      :run-id="dashboard?.run_id ?? '等待服务'"
      :device="device"
      :replay-cases="replayCases"
      :selected-case-id="selectedCaseId"
      :can-analyze="canRunAnalysis"
      :analyzing="analysisRunning"
      :analysis-disabled-reason="analysisDisabledReason"
      :automatic-analysis="dashboard?.automatic_analysis"
      @view-change="setActiveView"
      @mode-change="setMode"
      @selected-case-change="selectReplayCase"
      @refresh="refreshAll()"
      @analyze="executeAnalysis"
      @add-event="eventDialogOpen = true"
    />

    <main v-if="dashboard && activeView === 'overview'" class="dashboard-main dashboard-main--overview">
      <div v-if="dashboardError" class="service-notice" role="status">
        {{ dashboardError }}，当前显示上次成功数据
      </div>

      <div class="overview-grid">
        <WaterInstrument
          class="overview-instrument"
          :water="dashboard.water"
          :selected-metric="selectedWaterMetric"
          @metric-change="selectedWaterMetric = $event"
        />
        <TrendPanel
          class="overview-trend"
          :series="overviewSeries"
          :hours="overviewHours"
          :metric="selectedWaterMetric"
          :events="overviewEvents"
          :mode="mode"
          :error="overviewSeriesError"
          :events-error="overviewEventsError"
          @hours-change="setOverviewHours"
        />
        <aside class="overview-side">
          <AnalysisPanel :analysis="dashboard.analysis" :mode="mode" />
          <ActionQueue
            :alerts="dashboard.alerts.items"
            :tasks="dashboard.review_tasks.items"
            :busy="actionBusy"
            @acknowledge="confirmAlert"
            @resolve="resolveTask"
          />
        </aside>
        <HeartGrid
          class="overview-heart"
          :heart="dashboard.heart_rate"
          @select="openHeartProfile"
        />
      </div>

      <footer class="dashboard-footer">
        <span>{{ mode === 'live' ? '真实监测' : '演示回放' }}</span>
        <span>页面更新 {{ formatShanghaiTime(dashboard.generated_at) }}</span>
        <span>工作流 DI-MAS-B6-v1.6.1</span>
      </footer>
    </main>

    <main v-else-if="dashboard" class="dashboard-main dashboard-main--heart">
      <HeartArchiveView
        :mode="mode"
        :heart="dashboard.heart_rate"
        :series="heartSeries"
        :profiles="heartProfiles"
        :events="heartEvents"
        :selected-oyster-id="selectedOysterId"
        :hours="heartHours"
        :series-error="heartSeriesError"
        :profiles-error="heartProfilesError"
        :events-error="heartEventsError"
        @select="selectedOysterId = $event"
        @hours-change="setHeartHours"
        @switch-live="setMode('live')"
      />
    </main>

    <main v-else class="service-empty">
      <RefreshCw v-if="loading" class="spin" :size="34" aria-hidden="true" />
      <ServerOff v-else :size="38" :stroke-width="1.4" aria-hidden="true" />
      <h2>{{ loading ? "正在连接实验服务" : "实验服务暂不可用" }}</h2>
      <p v-if="!loading">{{ dashboardError || "请检查 FastAPI 服务状态" }}</p>
      <button v-if="!loading" class="command-button" type="button" @click="refreshAll()">
        <RefreshCw :size="17" aria-hidden="true" />重新连接
      </button>
    </main>

    <EventDialog
      :open="eventDialogOpen"
      :busy="actionBusy"
      @close="eventDialogOpen = false"
      @submit="submitEvent"
    />

    <Transition name="toast">
      <AppToast v-if="toast" :tone="toast.tone" :message="toast.message" />
    </Transition>
  </div>
</template>
