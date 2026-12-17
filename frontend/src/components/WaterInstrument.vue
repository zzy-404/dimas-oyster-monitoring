<script setup lang="ts">
import { ChevronRight, Droplets, FlaskConical, Thermometer, Waves } from "lucide-vue-next";
import type { Component } from "vue";

import { WATER_METRICS } from "../charts/waterChart";
import { formatMetric, formatShanghaiTime } from "../format";
import type { WaterMetricKey, WaterView } from "../types";

const props = withDefaults(defineProps<{
  water: WaterView;
  selectedMetric?: WaterMetricKey;
}>(), {
  selectedMetric: "dissolved_oxygen_mg_l",
});

const emit = defineEmits<{ metricChange: [value: WaterMetricKey] }>();

const icons: Record<WaterMetricKey, Component> = {
  temperature_c: Thermometer,
  salinity_ppt: Waves,
  ph: FlaskConical,
  dissolved_oxygen_mg_l: Droplets,
};
</script>

<template>
  <section class="water-instrument" aria-labelledby="water-title">
    <div class="instrument-heading">
      <div>
        <p class="section-kicker">当前采样</p>
        <h2 id="water-title">水质参数</h2>
      </div>
      <div class="sample-stamp" :class="{ stale: water.stale }">
        <span>{{ water.stale ? "历史值" : "最新值" }}</span>
        <time>{{ formatShanghaiTime(water.observed_at) }}</time>
      </div>
    </div>

    <div class="metric-selector" role="group" aria-label="选择水质趋势参数">
      <button
        v-for="metric in WATER_METRICS"
        :key="metric.key"
        data-testid="water-metric"
        type="button"
        :data-tone="metric.tone"
        :aria-pressed="selectedMetric === metric.key"
        :class="{ active: selectedMetric === metric.key }"
        @click="emit('metricChange', metric.key)"
      >
        <span class="metric-label">
          <component :is="icons[metric.key]" :size="17" :stroke-width="1.7" aria-hidden="true" />
          {{ metric.label }}
        </span>
        <span class="metric-reading">
          <strong>{{ formatMetric(props.water.metrics[metric.key], metric.digits) }}</strong>
          <small>{{ metric.unit }}</small>
        </span>
        <ChevronRight class="metric-arrow" :size="16" aria-hidden="true" />
      </button>
    </div>

    <div class="auxiliary-list">
      <span>电导率 <strong>{{ formatMetric(water.auxiliary.conductivity_ms_cm, 2) }}</strong> mS/cm</span>
      <span>TDS <strong>{{ formatMetric(water.auxiliary.tds_mg_l, 0) }}</strong> mg/L</span>
      <span>数据龄期 <strong>{{ water.age_seconds === null ? '—' : water.age_seconds }}</strong> s</span>
    </div>
  </section>
</template>

<style scoped>
.water-instrument { min-width: 0; }
.instrument-heading { min-height: 54px; display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.instrument-heading h2 { margin: 0; font-family: var(--font-display); font-size: 19px; font-weight: 650; }
.sample-stamp { color: var(--success); display: grid; justify-items: end; gap: 2px; font-size: 10px; }
.sample-stamp.stale { color: var(--warning); }
.sample-stamp span { font-weight: 700; }
.sample-stamp time { color: var(--text-muted); font-family: var(--font-data); }
.metric-selector { border-top: 1px solid var(--border-strong); }
.metric-selector button {
  width: 100%; min-height: 76px; padding: 11px 8px; border: 0; border-bottom: 1px solid var(--border);
  background: transparent; color: var(--text); display: grid; grid-template-columns: 1fr auto 18px;
  align-items: center; gap: 8px; text-align: left; cursor: pointer; position: relative;
}
.metric-selector button::before { content: ""; position: absolute; inset: 10px auto 10px 0; width: 3px; background: transparent; }
.metric-selector button:hover { background: var(--surface-muted); }
.metric-selector button.active { background: var(--surface); }
.metric-selector button[data-tone="temp"].active::before { background: var(--temp); }
.metric-selector button[data-tone="salt"].active::before { background: var(--salt); }
.metric-selector button[data-tone="ph"].active::before { background: var(--ph); }
.metric-selector button[data-tone="do"].active::before { background: var(--do); }
.metric-label { display: flex; align-items: center; gap: 7px; color: var(--text-muted); font-size: 12px; font-weight: 650; }
.metric-reading { display: inline-flex; align-items: baseline; gap: 5px; white-space: nowrap; }
.metric-reading strong { font-family: var(--font-data); font-size: 23px; font-weight: 650; }
.metric-reading small { min-width: 32px; color: var(--text-muted); font-family: var(--font-data); font-size: 9px; }
.metric-arrow { color: var(--border-strong); }
.active .metric-arrow { color: var(--text); }
.auxiliary-list { display: grid; gap: 6px; padding: 13px 8px 0; color: var(--text-muted); font-size: 10px; }
.auxiliary-list strong { color: var(--text); font-family: var(--font-data); }
@media (max-width: 1179px) {
  .metric-selector { display: block; border-left: 0; }
  .metric-selector button { border-right: 0; }
  .auxiliary-list { grid-template-columns: 1fr; }
}
@media (max-width: 767px) {
  .metric-selector { grid-template-columns: 1fr; }
  .metric-selector button { min-height: 66px; }
  .auxiliary-list { grid-template-columns: 1fr 1fr; }
}
</style>
