<script setup lang="ts">
import { CalendarPlus, Play, RefreshCw } from "lucide-vue-next";

import { formatShanghaiTime, statusLabel } from "../format";
import type {
  AutomaticAnalysisStatus,
  DashboardMode,
  DashboardView,
  DeviceView,
  ReplayCase,
} from "../types";

const props = defineProps<{
  activeView: DashboardView;
  mode: DashboardMode;
  runId: string;
  device: DeviceView;
  replayCases: ReplayCase[];
  selectedCaseId: string;
  canAnalyze: boolean;
  analyzing: boolean;
  analysisDisabledReason: string;
  automaticAnalysis?: AutomaticAnalysisStatus;
}>();

const emit = defineEmits<{
  viewChange: [value: DashboardView];
  modeChange: [value: DashboardMode];
  selectedCaseChange: [value: string];
  refresh: [];
  analyze: [];
  addEvent: [];
}>();
</script>

<template>
  <header class="app-header">
    <div class="brand-block">
      <div class="brand-mark" aria-hidden="true">D</div>
      <div>
        <h1>DI-MAS 潮汐日志</h1>
        <p>牡蛎生理与水环境联合观测</p>
      </div>
    </div>

    <nav class="app-nav" aria-label="主要视图">
      <button
        type="button"
        :class="{ active: activeView === 'overview' }"
        :aria-current="activeView === 'overview' ? 'page' : undefined"
        @click="emit('viewChange', 'overview')"
      >
        监测总览
      </button>
      <button
        type="button"
        :class="{ active: activeView === 'heart' }"
        :aria-current="activeView === 'heart' ? 'page' : undefined"
        @click="emit('viewChange', 'heart')"
      >
        心率档案
      </button>
    </nav>

    <div class="header-center">
      <div class="mode-switch" aria-label="监测模式">
        <button type="button" :aria-pressed="mode === 'live'" :class="{ active: mode === 'live' }" @click="emit('modeChange', 'live')">真实监测</button>
        <button type="button" :aria-pressed="mode === 'replay'" :class="{ active: mode === 'replay' }" @click="emit('modeChange', 'replay')">演示回放</button>
      </div>
      <select
        v-if="activeView === 'overview' && mode === 'replay'"
        class="case-select"
        aria-label="回放案例"
        :value="selectedCaseId"
        @change="emit('selectedCaseChange', ($event.target as HTMLSelectElement).value)"
      >
        <option v-for="item in replayCases" :key="item.case_id" :value="item.case_id">{{ item.title }}</option>
      </select>
    </div>

    <div class="status-cluster">
      <div class="device-status" :class="`device-status--${device.status}`">
        <span class="status-dot" aria-hidden="true" />
        <div>
          <strong>{{ statusLabel(device.status) }}</strong>
          <small>{{ formatShanghaiTime(device.last_observed_at) }}</small>
        </div>
      </div>
      <code>{{ props.runId }}</code>
    </div>

    <div class="header-actions">
      <button class="icon-button" type="button" title="刷新数据" aria-label="刷新数据" @click="emit('refresh')"><RefreshCw :size="18" aria-hidden="true" /></button>
      <button v-if="mode === 'live'" class="icon-button" type="button" title="登记事件" aria-label="登记事件" @click="emit('addEvent')"><CalendarPlus :size="18" aria-hidden="true" /></button>
      <div v-if="mode === 'live'" class="auto-analysis-status" :data-state="automaticAnalysis?.state ?? 'disabled'">
        <span class="auto-analysis-dot" aria-hidden="true" />
        <div>
          <strong>{{ automaticAnalysis?.enabled ? "自动分析" : "自动分析未启用" }}</strong>
          <small v-if="automaticAnalysis?.enabled">每 {{ Math.round((automaticAnalysis.interval_seconds || 600) / 60) }} 分钟检查</small>
          <small v-else>等待服务配置</small>
        </div>
      </div>
      <button
        v-else
        class="command-button"
        type="button"
        :disabled="!canAnalyze"
        :title="canAnalyze ? '运行分析' : analysisDisabledReason"
        @click="emit('analyze')"
      >
        <RefreshCw v-if="analyzing" class="spin" :size="17" aria-hidden="true" />
        <Play v-else :size="17" fill="currentColor" aria-hidden="true" />
        {{ analyzing ? "分析中" : "运行分析" }}
      </button>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  min-height: 82px; padding: 11px 24px; border-bottom: 1px solid var(--border-strong); background: var(--surface);
  display: grid; grid-template-columns: auto auto minmax(240px, 1fr) auto auto; align-items: center; gap: 18px;
  position: sticky; top: 0; z-index: 20;
}
.brand-block { display: flex; align-items: center; gap: 10px; min-width: 230px; }
.brand-mark { width: 34px; height: 34px; border-radius: 50%; background: var(--text); color: var(--surface); display: grid; place-items: center; font-family: var(--font-display); font-size: 17px; }
.brand-block h1 { margin: 0; font-family: var(--font-display); font-size: 19px; line-height: 1.1; }
.brand-block p { margin: 4px 0 0; color: var(--text-muted); font-size: 10px; }
.app-nav { align-self: stretch; display: flex; align-items: stretch; }
.app-nav button { padding: 0 12px; border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--text-muted); cursor: pointer; font-weight: 650; }
.app-nav button.active { border-bottom-color: var(--text); color: var(--text); }
.header-center { display: flex; justify-content: center; align-items: center; gap: 9px; min-width: 0; }
.mode-switch { display: inline-grid; grid-template-columns: 1fr 1fr; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; }
.mode-switch button { min-height: 34px; padding: 0 11px; border: 0; border-right: 1px solid var(--border); background: var(--surface); color: var(--text-muted); cursor: pointer; white-space: nowrap; }
.mode-switch button:last-child { border-right: 0; }
.mode-switch button.active { background: var(--text); color: var(--surface); }
.case-select { width: min(260px, 23vw); min-height: 36px; border: 1px solid var(--border); border-radius: 4px; background: var(--surface); color: var(--text); padding: 0 30px 0 9px; }
.status-cluster { display: flex; align-items: center; gap: 10px; }
.status-cluster code { color: var(--text-muted); font-size: 9px; }
.device-status { display: flex; align-items: center; gap: 7px; min-width: 106px; }
.device-status strong, .device-status small { display: block; }
.device-status strong { font-size: 11px; }
.device-status small { margin-top: 2px; color: var(--text-muted); font-size: 9px; font-family: var(--font-data); }
.status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--text-muted); box-shadow: 0 0 0 3px var(--surface-muted); }
.device-status--online .status-dot { background: var(--success); }
.device-status--data_lag .status-dot { background: var(--warning); }
.device-status--offline .status-dot, .device-status--interface_error .status-dot { background: var(--danger); }
.header-actions { display: flex; align-items: center; gap: 6px; }
.auto-analysis-status { display: flex; align-items: center; gap: 7px; min-width: 110px; }
.auto-analysis-status strong, .auto-analysis-status small { display: block; }
.auto-analysis-status strong { font-size: 11px; }
.auto-analysis-status small { margin-top: 2px; color: var(--text-muted); font-size: 9px; font-family: var(--font-data); }
.auto-analysis-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--warning); box-shadow: 0 0 0 3px var(--warning-soft); }
.auto-analysis-status[data-state="succeeded"] .auto-analysis-dot { background: var(--success); box-shadow: 0 0 0 3px var(--success-soft); }
.auto-analysis-status[data-state="running"] .auto-analysis-dot { background: var(--analysis); box-shadow: 0 0 0 3px var(--analysis-soft); }
.auto-analysis-status[data-state="failed"] .auto-analysis-dot { background: var(--danger); box-shadow: 0 0 0 3px var(--danger-soft); }
.auto-analysis-status[data-state="disabled"] .auto-analysis-dot { background: var(--text-muted); box-shadow: 0 0 0 3px var(--surface-muted); }
@media (max-width: 1390px) {
  .app-header { grid-template-columns: auto auto 1fr auto; }
  .status-cluster { display: none; }
}
@media (max-width: 1100px) {
  .app-header { position: static; grid-template-columns: 1fr auto; gap: 10px; padding: 11px 14px; }
  .app-nav { grid-column: 1 / -1; grid-row: 2; min-height: 40px; }
  .header-center { grid-column: 1 / -1; grid-row: 3; justify-content: stretch; }
  .mode-switch { flex: 0 0 auto; }
  .case-select { flex: 1; width: auto; }
  .header-actions { grid-column: 2; grid-row: 1; }
}
@media (max-width: 520px) {
  .brand-block { min-width: 0; }
  .brand-block p { display: none; }
  .brand-block h1 { font-size: 16px; }
  .header-actions .icon-button:first-child { display: none; }
  .command-button { padding-inline: 9px; }
  .header-center { flex-direction: column; align-items: stretch; }
}
</style>
