<script setup lang="ts">
import { LineChart } from "echarts/charts";
import {
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
import type { EChartsType } from "echarts/core";
import { Waves } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import { filterEventsInRange, metricExtrema, waterMetric } from "../charts/waterChart";
import { formatMetric, formatShortTime } from "../format";
import type {
  DashboardMode,
  ExperimentEvent,
  SeriesResponse,
  WaterMetricKey,
} from "../types";

echarts.use([
  LineChart,
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  CanvasRenderer,
]);

const props = withDefaults(defineProps<{
  series: SeriesResponse | null;
  hours: 1 | 6 | 24;
  error: string;
  metric?: WaterMetricKey;
  events?: ExperimentEvent[];
  mode?: DashboardMode;
  eventsError?: string;
}>(), {
  metric: "dissolved_oxygen_mg_l",
  events: () => [],
  mode: "live",
  eventsError: "",
});

const emit = defineEmits<{ hoursChange: [value: 1 | 6 | 24] }>();
const chartRoot = ref<HTMLDivElement | null>(null);
let chart: EChartsType | null = null;
let observer: ResizeObserver | null = null;

const definition = computed(() => waterMetric(props.metric));
const values = computed(() => (props.series?.water ?? []).map((point) => point[props.metric]));
const extrema = computed(() => metricExtrema(values.value));
const hasLine = computed(() => extrema.value.validCount >= 2);

function eventLabel(event: ExperimentEvent): string {
  const labels: Record<string, string> = {
    feeding: "喂食",
    partial_water_change: "温和换水",
    freshwater_addition: "淡水加入",
    aerator_state_change: "增氧设备变化",
    chiller_state_change: "冷水机变化",
    filter_maintenance: "过滤维护",
    sensor_maintenance: "传感器维护",
    oyster_handling: "牡蛎操作",
    other: "其他事件",
  };
  return labels[event.event_type] ?? event.event_type;
}

function option(): EChartsOption {
  const points = props.series?.water ?? [];
  const metric = definition.value;
  const visibleEvents = props.mode === "live" && props.series
    ? filterEventsInRange(props.events, props.series.start, props.series.end)
    : [];
  let latestIndex = -1;
  values.value.forEach((value, index) => {
    if (value !== null) latestIndex = index;
  });
  const markPoints: Array<{
    name: string;
    coord: [string, number];
    value: string;
    symbol: string;
    symbolSize?: number;
  }> = [];
  if (extrema.value.min) {
    markPoints.push({
      name: "最低",
      coord: [points[extrema.value.min.index].observed_at, extrema.value.min.value],
      value: formatMetric(extrema.value.min.value, metric.digits),
      symbol: "emptyCircle",
    });
  }
  if (extrema.value.max && extrema.value.max.index !== extrema.value.min?.index) {
    markPoints.push({
      name: "最高",
      coord: [points[extrema.value.max.index].observed_at, extrema.value.max.value],
      value: formatMetric(extrema.value.max.value, metric.digits),
      symbol: "emptyCircle",
    });
  }
  const latestValue = latestIndex >= 0 ? values.value[latestIndex] : null;
  if (latestIndex >= 0 && latestValue !== null) {
    markPoints.push({
      name: "最新",
      coord: [points[latestIndex].observed_at, latestValue],
      value: "最新",
      symbol: "circle",
      symbolSize: 9,
    });
  }
  return {
    animationDuration: 220,
    textStyle: { fontFamily: "Segoe UI, Microsoft YaHei, sans-serif", color: "#5F706B" },
    tooltip: {
      trigger: "axis",
      confine: true,
      backgroundColor: "#FBFDFC",
      borderColor: "#C4CECB",
      valueFormatter: (value) => `${formatMetric(Number(value), metric.digits)} ${metric.unit}`.trim(),
    },
    grid: { left: 62, right: 28, top: 42, bottom: 48 },
    xAxis: {
      type: "time",
      min: props.series?.start,
      max: props.series?.end,
      axisLine: { lineStyle: { color: "#C4CECB" } },
      axisTick: { show: false },
      axisLabel: {
        color: "#74827E",
        fontSize: 10,
        hideOverlap: true,
        formatter: (value: number) => formatShortTime(new Date(value).toISOString()),
      },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      name: metric.unit ? `${metric.label} · ${metric.unit}` : metric.label,
      nameTextStyle: { color: metric.color, fontSize: 11, fontWeight: 600 },
      scale: true,
      splitNumber: 5,
      axisLabel: { color: "#74827E", fontSize: 10 },
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: "#D8E1DE", type: "dashed" } },
    },
    series: [{
      name: metric.label,
      type: "line",
      data: points.map((point) => [point.observed_at, point[props.metric]]),
      connectNulls: false,
      smooth: false,
      showSymbol: points.length <= 30,
      symbolSize: 5,
      lineStyle: { width: 2.2, color: metric.color },
      itemStyle: { color: metric.color },
      markPoint: {
        symbolSize: 8,
        label: { show: true, position: "top", color: "#5F706B", fontSize: 10 },
        data: markPoints,
      },
      markLine: {
        silent: true,
        symbol: ["none", "none"],
        lineStyle: { color: "#74827E", type: "dashed", width: 1 },
        label: { color: "#5F706B", fontSize: 9, formatter: (item) => String(item.name ?? "事件") },
        data: visibleEvents.map((event) => ({ name: eventLabel(event), xAxis: event.event_start })),
      },
      markArea: {
        silent: true,
        itemStyle: { color: "rgba(21, 140, 120, 0.08)" },
        data: visibleEvents.flatMap((event) => {
          const eventEnd = event.event_end;
          return eventEnd === null ? [] : [[
            { name: eventLabel(event), xAxis: event.event_start },
            { xAxis: eventEnd },
          ]];
        }),
      },
    }],
  };
}

async function renderChart(): Promise<void> {
  await nextTick();
  if (!chartRoot.value || !hasLine.value) {
    observer?.disconnect();
    chart?.dispose();
    chart = null;
    return;
  }
  chart = chart ?? echarts.init(chartRoot.value, undefined, { renderer: "canvas" });
  chart.setOption(option(), true);
  chart.resize();
  if ("ResizeObserver" in window && !observer) {
    observer = new ResizeObserver(() => chart?.resize());
    observer.observe(chartRoot.value);
  }
}

watch(
  [() => props.series, () => props.metric, () => props.events, () => props.mode],
  renderChart,
  { deep: true },
);

onMounted(() => {
  void renderChart();
  window.addEventListener("resize", renderChart);
});

onBeforeUnmount(() => {
  observer?.disconnect();
  window.removeEventListener("resize", renderChart);
  chart?.dispose();
});
</script>

<template>
  <section class="trend-panel" :aria-labelledby="`trend-${metric}`">
    <div class="section-heading compact">
      <div>
        <p class="section-kicker">连续观测 · {{ hours }} 小时</p>
        <h2 :id="`trend-${metric}`">{{ definition.label }}趋势</h2>
      </div>
      <div class="range-switch" aria-label="趋势时段">
        <button
          v-for="value in ([1, 6, 24] as const)"
          :key="value"
          type="button"
          :aria-pressed="hours === value"
          :class="{ active: hours === value }"
          @click="emit('hoursChange', value)"
        >
          {{ value }}h
        </button>
      </div>
    </div>

    <p v-if="error" class="inline-error">{{ error }}，保留上次成功数据</p>
    <p v-if="eventsError" class="inline-note">事件注释暂不可用：{{ eventsError }}</p>
    <div v-if="!hasLine" class="chart-empty">
      <Waves :size="31" :stroke-width="1.4" aria-hidden="true" />
      <strong>{{ extrema.validCount === 1 ? '有效采样不足两个点' : '暂无水质序列' }}</strong>
      <span>采集数据入库后将在此形成{{ definition.label }}趋势</span>
    </div>
    <div
      v-else
      ref="chartRoot"
      class="trend-chart"
      role="img"
      :aria-label="`${definition.label}${hours}小时趋势图`"
    />
  </section>
</template>

<style scoped>
.trend-panel { min-width: 0; min-height: 460px; }
.range-switch { display: inline-flex; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; }
.range-switch button { min-width: 42px; height: 32px; padding: 0 9px; border: 0; border-right: 1px solid var(--border); background: var(--surface); color: var(--text-muted); cursor: pointer; }
.range-switch button:last-child { border-right: 0; }
.range-switch button.active { background: var(--deep); color: #ffffff; }
.trend-chart, .chart-empty { height: 390px; }
.chart-empty { display: grid; place-content: center; justify-items: center; gap: 8px; color: var(--text-muted); text-align: center; }
.chart-empty strong { color: var(--text-secondary); font-size: 14px; }
.chart-empty span { font-size: 12px; }
.inline-error, .inline-note { margin: 0 0 8px; font-size: 11px; }
.inline-error { color: var(--danger); }
.inline-note { color: var(--warning-dark); }
@media (max-width: 767px) {
  .trend-panel { min-height: 400px; }
  .trend-chart, .chart-empty { height: 330px; }
}
</style>
