<script setup lang="ts">
import { ScatterChart } from "echarts/charts";
import { GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
import type { EChartsType } from "echarts/core";
import { Activity } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import {
  orderedDeviationRows,
  symmetricRobustZExtent,
} from "../charts/heartChart";
import { formatMetric } from "../format";
import type { HeartProfilesResponse } from "../types";

echarts.use([ScatterChart, GridComponent, MarkLineComponent, TooltipComponent, CanvasRenderer]);

const props = defineProps<{
  profiles: HeartProfilesResponse | null;
  selectedOysterId: string;
}>();
const emit = defineEmits<{ select: [oysterId: string] }>();

const chartRoot = ref<HTMLDivElement | null>(null);
let chart: EChartsType | null = null;
let observer: ResizeObserver | null = null;

const rows = computed(() => orderedDeviationRows(
  props.profiles?.individuals ?? [],
  props.profiles?.baseline_ready === true,
));
const comparableRows = computed(() => rows.value.filter((row) => row.comparable));
const extent = computed(() => symmetricRobustZExtent(rows.value.map((row) => row.robustZ)));
const hasComparable = computed(() => comparableRows.value.length > 0);

function option(): EChartsOption {
  const values = comparableRows.value.map((row) => {
    const robustZ = row.robustZ ?? 0;
    return {
      name: row.oysterId,
      value: [robustZ, row.oysterId],
      symbolSize: row.oysterId === props.selectedOysterId ? 14 : 10,
      itemStyle: {
        color: row.profile?.abnormal
          ? row.profile.direction === "depressed" ? "#3E7FC0" : "#DF5F52"
          : "#158C78",
        borderColor: row.oysterId === props.selectedOysterId ? "#16322B" : "#FBFDFC",
        borderWidth: row.oysterId === props.selectedOysterId ? 3 : 1.5,
      },
      label: {
        show: true,
        position: robustZ >= 0 ? "right" as const : "left" as const,
        color: "#5F706B",
        fontSize: 10,
        formatter: row.profile?.deviation_pct === null
          ? "—"
          : `${row.profile?.deviation_pct && row.profile.deviation_pct > 0 ? "+" : ""}${formatMetric(row.profile?.deviation_pct ?? null, 1)}%`,
      },
    };
  });
  return {
    animationDuration: 220,
    grid: { left: 48, right: 68, top: 16, bottom: 42 },
    tooltip: {
      trigger: "item",
      confine: true,
      backgroundColor: "#FBFDFC",
      borderColor: "#C4CECB",
      formatter: (params: unknown) => {
        const item = params as { name?: string };
        const profile = props.profiles?.individuals.find((value) => value.oyster_id === item.name);
        if (!profile) return "无可用数据";
        return [
          `<strong>${profile.oyster_id}</strong>`,
          `十分钟均值：${formatMetric(profile.bpm_mean, 1)} BPM`,
          `个体基线：${formatMetric(profile.baseline_bpm, 1)} BPM`,
          `稳健偏离：${formatMetric(profile.robust_z, 2)}`,
          `相对变化：${formatMetric(profile.deviation_pct, 1)}%`,
          `信号质量：${profile.signal_quality === null ? "—" : `${Math.round(profile.signal_quality * 100)}%`}`,
          `缺失率：${Math.round(profile.missing_rate * 100)}%`,
        ].join("<br>");
      },
    },
    xAxis: {
      type: "value",
      min: extent.value[0],
      max: extent.value[1],
      name: "相对个体基线的稳健偏离",
      nameLocation: "middle",
      nameGap: 28,
      nameTextStyle: { color: "#74827E", fontSize: 10 },
      axisLine: { lineStyle: { color: "#C4CECB" } },
      axisTick: { show: false },
      axisLabel: { color: "#74827E", fontSize: 10 },
      splitLine: { lineStyle: { color: "#D8E1DE", type: "dashed" } },
    },
    yAxis: {
      type: "category",
      data: rows.value.map((row) => row.oysterId),
      inverse: true,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: (value?: string | number) => String(value) === props.selectedOysterId ? "#16322B" : "#5F706B",
        fontWeight: 500,
        fontFamily: "Cascadia Mono, Consolas, monospace",
      },
    },
    series: [{
      type: "scatter",
      data: values,
      markLine: {
        silent: true,
        symbol: ["none", "none"],
        lineStyle: { color: "#16322B", width: 1.2 },
        label: { show: true, formatter: "个体基线", color: "#5F706B", fontSize: 9 },
        data: [{ xAxis: 0 }],
      },
    }],
  };
}

async function renderChart(): Promise<void> {
  await nextTick();
  if (!chartRoot.value || !hasComparable.value) {
    observer?.disconnect();
    chart?.dispose();
    chart = null;
    return;
  }
  chart = chart ?? echarts.init(chartRoot.value, undefined, { renderer: "canvas" });
  chart.setOption(option(), true);
  chart.off("click");
  chart.on("click", (params) => {
    if (typeof params.name === "string" && /^O0[1-8]$/.test(params.name)) {
      emit("select", params.name);
    }
  });
  chart.resize();
  if ("ResizeObserver" in window && !observer) {
    observer = new ResizeObserver(() => chart?.resize());
    observer.observe(chartRoot.value);
  }
}

watch(
  [() => props.profiles, () => props.selectedOysterId],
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
  <section class="deviation-panel" aria-labelledby="deviation-title">
    <div class="heart-panel-heading">
      <div>
        <p class="section-kicker">当前十分钟窗口</p>
        <h3 id="deviation-title">个体相对基线偏离</h3>
      </div>
      <span>零点表示各自长期基线</span>
    </div>

    <div v-if="!profiles?.baseline_ready" class="heart-chart-empty" data-testid="heart-deviation-empty">
      <Activity :size="28" :stroke-width="1.4" aria-hidden="true" />
      <strong>个体基线建立中</strong>
      <span>基线就绪前不生成相对偏离结论</span>
    </div>
    <div v-else-if="!hasComparable" class="heart-chart-empty" data-testid="heart-deviation-empty">
      <Activity :size="28" :stroke-width="1.4" aria-hidden="true" />
      <strong>当前窗口无可比较个体</strong>
      <span>请检查心率缺失率与信号质量</span>
    </div>
    <template v-else>
      <div ref="chartRoot" class="deviation-chart" role="img" aria-label="八只牡蛎当前窗口相对个体基线偏离图" />
      <div class="deviation-readout" aria-label="个体偏离数值表">
        <button
          v-for="row in rows"
          :key="row.oysterId"
          type="button"
          :class="{ selected: row.oysterId === selectedOysterId }"
          :aria-pressed="row.oysterId === selectedOysterId"
          @click="emit('select', row.oysterId)"
        >
          <strong>{{ row.oysterId }}</strong>
          <span v-if="row.comparable">z {{ formatMetric(row.robustZ, 2) }}</span>
          <span v-else>不可比较</span>
          <small>{{ row.profile?.quality_flag ?? 'missing' }}</small>
        </button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.deviation-panel { min-width: 0; border-bottom: 1px solid var(--border); padding-bottom: 20px; }
.heart-panel-heading { min-height: 48px; display: flex; justify-content: space-between; align-items: flex-end; gap: 14px; }
.heart-panel-heading h3 { margin: 0; font-family: var(--font-display); font-size: 17px; }
.heart-panel-heading > span { color: var(--text-muted); font-size: 10px; }
.deviation-chart { height: 330px; }
.heart-chart-empty { height: 330px; display: grid; place-content: center; justify-items: center; gap: 7px; color: var(--text-muted); text-align: center; }
.heart-chart-empty strong { color: var(--text-secondary); font-size: 14px; }
.heart-chart-empty span { font-size: 11px; }
.deviation-readout { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); border: 1px solid var(--border); }
.deviation-readout button { min-width: 0; min-height: 54px; padding: 7px 5px; border: 0; border-right: 1px solid var(--border); background: var(--surface); color: var(--text-muted); display: grid; gap: 2px; text-align: left; cursor: pointer; }
.deviation-readout button:last-child { border-right: 0; }
.deviation-readout button.selected { background: var(--surface-muted); color: var(--text); }
.deviation-readout strong { color: var(--text); font-family: var(--font-data); font-size: 10px; }
.deviation-readout span, .deviation-readout small { overflow: hidden; text-overflow: ellipsis; font-size: 9px; }
@media (max-width: 767px) {
  .deviation-chart { height: 360px; }
  .deviation-readout { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .deviation-readout button:nth-child(4) { border-right: 0; }
  .deviation-readout button:nth-child(-n + 4) { border-bottom: 1px solid var(--border); }
}
</style>
