<script setup lang="ts">
import { BarChart, LineChart } from "echarts/charts";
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
import { Activity } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import { filterEventsInRange } from "../charts/waterChart";
import { formatMetric, formatShortTime } from "../format";
import type {
  ExperimentEvent,
  HeartIndividualProfile,
  SeriesResponse,
} from "../types";

echarts.use([
  BarChart,
  LineChart,
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  CanvasRenderer,
]);

const props = defineProps<{
  series: SeriesResponse | null;
  profile: HeartIndividualProfile | null;
  oysterId: string;
  baselineReady: boolean;
  events: ExperimentEvent[];
  hours: 1 | 6 | 24;
  error: string;
  eventsError: string;
}>();

const chartRoot = ref<HTMLDivElement | null>(null);
let chart: EChartsType | null = null;
let observer: ResizeObserver | null = null;

const points = computed(() => (props.series?.heart_rate ?? [])
  .filter((point) => point.oyster_id === props.oysterId));
const validBpm = computed(() => points.value.filter((point) => point.bpm !== null));
const hasTrend = computed(() => validBpm.value.length >= 2);
const baselineVisible = computed(() => props.baselineReady
  && props.profile?.baseline_bpm !== null
  && props.profile?.baseline_bpm !== undefined
  && props.profile?.baseline_mad !== null
  && props.profile?.baseline_mad !== undefined);

function eventLabel(event: ExperimentEvent): string {
  const names: Record<string, string> = {
    feeding: "喂食",
    partial_water_change: "温和换水",
    freshwater_addition: "淡水加入",
    aerator_state_change: "增氧变化",
    chiller_state_change: "冷水机变化",
    filter_maintenance: "过滤维护",
    sensor_maintenance: "传感器维护",
    oyster_handling: "牡蛎操作",
    other: "其他事件",
  };
  return names[event.event_type] ?? event.event_type;
}

function option(): EChartsOption {
  const visibleEvents = props.series
    ? filterEventsInRange(props.events, props.series.start, props.series.end)
    : [];
  const markLines: Array<{ name: string; xAxis?: string; yAxis?: number }> = visibleEvents
    .map((event) => ({ name: eventLabel(event), xAxis: event.event_start }));
  const markAreas: Array<[
    { name: string; yAxis: number },
    { yAxis: number },
  ]> = [];
  const profile = props.profile;
  if (baselineVisible.value && profile?.baseline_bpm != null && profile.baseline_mad != null) {
    markLines.push({ name: "个体基线", yAxis: profile.baseline_bpm });
    markAreas.push([
      { name: "基线波动带", yAxis: profile.baseline_bpm - profile.baseline_mad },
      { yAxis: profile.baseline_bpm + profile.baseline_mad },
    ]);
  }
  const bpmValues = validBpm.value.map((point) => point.bpm as number);
  const minimum = Math.min(...bpmValues);
  const maximum = Math.max(...bpmValues);
  const minPoint = validBpm.value.find((point) => point.bpm === minimum);
  const maxPoint = validBpm.value.find((point) => point.bpm === maximum);
  const latestPoint = validBpm.value.at(-1);
  const markPoints: Array<{
    name: string;
    coord: [string, number];
    value: string;
    symbol: string;
    symbolSize?: number;
  }> = [];
  if (minPoint?.bpm !== null && minPoint?.bpm !== undefined) {
    markPoints.push({ name: "最低", coord: [minPoint.observed_at, minPoint.bpm], value: formatMetric(minPoint.bpm, 0), symbol: "emptyCircle" });
  }
  if (maxPoint?.bpm !== null && maxPoint?.bpm !== undefined && maxPoint !== minPoint) {
    markPoints.push({ name: "最高", coord: [maxPoint.observed_at, maxPoint.bpm], value: formatMetric(maxPoint.bpm, 0), symbol: "emptyCircle" });
  }
  if (latestPoint?.bpm !== null && latestPoint?.bpm !== undefined) {
    markPoints.push({ name: "最新", coord: [latestPoint.observed_at, latestPoint.bpm], value: "最新", symbol: "circle", symbolSize: 9 });
  }
  return {
    animationDuration: 220,
    tooltip: {
      trigger: "axis",
      confine: true,
      backgroundColor: "#FBFDFC",
      borderColor: "#C4CECB",
    },
    grid: [
      { left: 58, right: 24, top: 38, height: "55%" },
      { left: 58, right: 24, bottom: 40, height: "18%" },
    ],
    xAxis: [0, 1].map((gridIndex) => ({
      type: "time" as const,
      gridIndex,
      min: props.series?.start,
      max: props.series?.end,
      axisLine: { lineStyle: { color: "#C4CECB" } },
      axisTick: { show: false },
      axisLabel: {
        show: gridIndex === 1,
        color: "#74827E",
        fontSize: 10,
        hideOverlap: true,
        formatter: (value: number) => formatShortTime(new Date(value).toISOString()),
      },
      splitLine: { show: false },
    })),
    yAxis: [
      {
        type: "value",
        gridIndex: 0,
        name: "BPM",
        scale: true,
        axisLabel: { color: "#74827E", fontSize: 10 },
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: "#D8E1DE", type: "dashed" } },
      },
      {
        type: "value",
        gridIndex: 1,
        name: "质量 %",
        min: 0,
        max: 100,
        axisLabel: { color: "#74827E", fontSize: 9 },
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: `${props.oysterId} 心率`,
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: points.value.map((point) => [point.observed_at, point.bpm]),
        connectNulls: false,
        smooth: false,
        showSymbol: points.value.length <= 40,
        symbolSize: 5,
        lineStyle: { color: "#158C78", width: 2.2 },
        itemStyle: { color: "#158C78" },
        markPoint: { data: markPoints, symbolSize: 8, label: { color: "#5F706B", fontSize: 9 } },
        markLine: {
          silent: true,
          symbol: ["none", "none"],
          lineStyle: { color: "#74827E", type: "dashed", width: 1 },
          label: { color: "#5F706B", fontSize: 9, formatter: (item) => String(item.name ?? "") },
          data: markLines,
        },
        markArea: {
          silent: true,
          itemStyle: { color: "rgba(21, 140, 120, 0.10)" },
          label: { color: "#5F706B", fontSize: 9 },
          data: markAreas,
        },
      },
      {
        name: "信号质量",
        type: "bar",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: points.value.map((point) => [
          point.observed_at,
          point.signal_quality === null ? null : Math.round(point.signal_quality * 100),
        ]),
        barMaxWidth: 9,
        itemStyle: { color: "#3E7FC0" },
      },
    ],
  };
}

async function renderChart(): Promise<void> {
  await nextTick();
  if (!chartRoot.value || !hasTrend.value) {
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
  [() => props.series, () => props.profile, () => props.oysterId, () => props.events],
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
  <section class="heart-detail" aria-labelledby="heart-detail-title">
    <div class="heart-panel-heading">
      <div>
        <p class="section-kicker">所选个体 · {{ hours }} 小时</p>
        <h3 id="heart-detail-title">{{ oysterId }} · 心率、基线与信号质量</h3>
      </div>
      <span>{{ baselineVisible ? '显示描述性基线带' : '基线未就绪' }}</span>
    </div>
    <p v-if="error" class="inline-error">{{ error }}，保留上次成功数据</p>
    <p v-if="eventsError" class="inline-note">事件注释暂不可用：{{ eventsError }}</p>
    <div v-if="!hasTrend" class="heart-detail-empty">
      <Activity :size="29" :stroke-width="1.4" aria-hidden="true" />
      <strong>所选个体暂无连续心率序列</strong>
      <span>至少需要两个有效采样点才绘制趋势</span>
    </div>
    <div v-else ref="chartRoot" class="heart-detail-chart" role="img" :aria-label="`${oysterId}心率与信号质量趋势图`" />
  </section>
</template>

<style scoped>
.heart-detail { min-width: 0; padding-top: 20px; }
.heart-panel-heading { min-height: 48px; display: flex; justify-content: space-between; align-items: flex-end; gap: 14px; }
.heart-panel-heading h3 { margin: 0; font-family: var(--font-display); font-size: 17px; }
.heart-panel-heading > span { color: var(--text-muted); font-size: 10px; }
.heart-detail-chart, .heart-detail-empty { height: 430px; }
.heart-detail-empty { display: grid; place-content: center; justify-items: center; gap: 7px; color: var(--text-muted); text-align: center; }
.heart-detail-empty strong { color: var(--text-secondary); font-size: 14px; }
.heart-detail-empty span, .inline-error, .inline-note { font-size: 11px; }
.inline-error { color: var(--danger); }
.inline-note { color: var(--warning-dark); }
@media (max-width: 767px) {
  .heart-detail-chart, .heart-detail-empty { height: 390px; }
}
</style>
