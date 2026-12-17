<script setup lang="ts">
import { Database, Radio, ShieldAlert } from "lucide-vue-next";
import { computed } from "vue";

import { formatMetric, formatShanghaiTime } from "../format";
import type {
  DashboardMode,
  ExperimentEvent,
  HeartIndividualProfile,
  HeartProfilesResponse,
  HeartRateView,
  SeriesResponse,
} from "../types";
import HeartDetail from "./HeartDetail.vue";
import HeartDeviationPlot from "./HeartDeviationPlot.vue";
import HeartGrid from "./HeartGrid.vue";

const props = defineProps<{
  mode: DashboardMode;
  heart: HeartRateView;
  series: SeriesResponse | null;
  profiles: HeartProfilesResponse | null;
  events: ExperimentEvent[];
  selectedOysterId: string;
  hours: 1 | 6 | 24;
  seriesError: string;
  profilesError: string;
  eventsError: string;
}>();

const emit = defineEmits<{
  select: [oysterId: string];
  hoursChange: [value: 1 | 6 | 24];
  switchLive: [];
}>();

const selectedProfile = computed<HeartIndividualProfile | null>(() =>
  props.profiles?.individuals.find((item) => item.oyster_id === props.selectedOysterId) ?? null,
);
const recentEvents = computed(() => [...props.events]
  .sort((left, right) => right.event_start.localeCompare(left.event_start))
  .slice(0, 3));

function directionLabel(value: string | undefined): string {
  const labels: Record<string, string> = {
    elevated: "整体向上偏离",
    depressed: "整体向下偏离",
    mixed: "个体方向混合",
    stable: "整体保持稳定",
    unknown: "当前不可判定",
  };
  return labels[value ?? "unknown"] ?? "当前不可判定";
}

function qualityLabel(value: HeartIndividualProfile["quality_flag"] | undefined): string {
  const labels = { good: "良好", usable: "可用", poor: "较差", missing: "缺失" };
  return value ? labels[value] : "缺失";
}

function eventLabel(value: string): string {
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
  return labels[value] ?? value;
}
</script>

<template>
  <section v-if="mode === 'replay'" class="heart-demo-notice">
    <ShieldAlert :size="36" :stroke-width="1.4" aria-hidden="true" />
    <h2>心率档案回放 · 软件演示数据</h2>
    <p>当前八路心率、个体基线和曲线为合成数据，仅用于展示页面功能；真实监测切换后不保留。</p>
    <button class="command-button" type="button" @click="emit('switchLive')">切换到真实监测</button>
  </section>

  <div class="heart-archive">
    <header class="heart-archive-heading">
      <div>
        <p class="section-kicker">个体生理档案</p>
        <h2>当前窗口偏离与单只详情</h2>
      </div>
      <div class="heart-range-switch" aria-label="心率趋势时段">
        <button
          v-for="value in ([1, 6, 24] as const)"
          :key="value"
          type="button"
          :aria-pressed="hours === value"
          :class="{ active: hours === value }"
          @click="emit('hoursChange', value)"
        >{{ value }}h</button>
      </div>
    </header>

    <p v-if="heart.status === 'not_connected'" class="heart-source-note">
      <Radio :size="15" aria-hidden="true" />心率通道尚未接入
    </p>
    <p v-if="profilesError" class="service-notice">心率档案暂不可用：{{ profilesError }}</p>

    <HeartGrid :heart="heart" @select="emit('select', $event)" />

    <div class="heart-archive-layout">
      <div class="heart-archive-main">
        <HeartDeviationPlot
          :profiles="profiles"
          :selected-oyster-id="selectedOysterId"
          @select="emit('select', $event)"
        />
        <HeartDetail
          :series="series"
          :profile="selectedProfile"
          :oyster-id="selectedOysterId"
          :baseline-ready="profiles?.baseline_ready === true"
          :events="events"
          :hours="hours"
          :error="seriesError"
          :events-error="eventsError"
        />
      </div>

      <aside class="heart-profile-side">
        <section class="group-summary" aria-labelledby="group-summary-title">
          <div class="side-heading">
            <Database :size="17" aria-hidden="true" />
            <h3 id="group-summary-title">当前窗口摘要</h3>
          </div>
          <dl>
            <div><dt>有效个体</dt><dd>{{ profiles?.valid_oyster_count ?? 0 }}/{{ profiles?.expected_oyster_count ?? 8 }}</dd></div>
            <div><dt>异常个体</dt><dd>{{ profiles?.abnormal_oyster_count ?? 0 }}</dd></div>
            <div><dt>异常比例</dt><dd>{{ profiles ? `${Math.round(profiles.abnormal_ratio * 100)}%` : '—' }}</dd></div>
            <div><dt>中位稳健偏离</dt><dd>{{ formatMetric(profiles?.median_robust_z ?? null, 2) }}</dd></div>
          </dl>
          <p>{{ directionLabel(profiles?.group_direction) }}</p>
        </section>

        <section class="individual-summary" aria-labelledby="individual-summary-title">
          <div class="individual-summary__head">
            <div>
              <p class="section-kicker">所选个体</p>
              <h3 id="individual-summary-title">{{ selectedOysterId }}</h3>
            </div>
            <span :data-quality="selectedProfile?.quality_flag ?? 'missing'">{{ qualityLabel(selectedProfile?.quality_flag) }}</span>
          </div>
          <div class="primary-reading">
            <strong>{{ formatMetric(selectedProfile?.bpm_mean ?? null, 1) }}</strong>
            <span v-if="selectedProfile?.bpm_mean !== null && selectedProfile?.bpm_mean !== undefined">BPM</span>
          </div>
          <small>当前十分钟均值</small>
          <dl>
            <div><dt>个体基线</dt><dd>{{ formatMetric(selectedProfile?.baseline_bpm ?? null, 1) }} BPM</dd></div>
            <div><dt>稳健偏离</dt><dd>{{ formatMetric(selectedProfile?.robust_z ?? null, 2) }}</dd></div>
            <div><dt>相对变化</dt><dd>{{ formatMetric(selectedProfile?.deviation_pct ?? null, 1) }}%</dd></div>
            <div><dt>信号质量</dt><dd>{{ selectedProfile?.signal_quality === null || selectedProfile?.signal_quality === undefined ? '—' : `${Math.round(selectedProfile.signal_quality * 100)}%` }}</dd></div>
            <div><dt>十分钟缺失率</dt><dd>{{ selectedProfile ? `${Math.round(selectedProfile.missing_rate * 100)}%` : '—' }}</dd></div>
          </dl>
          <p v-if="!profiles?.baseline_ready" class="baseline-pending">个体基线建立中</p>
        </section>

        <section class="event-context" aria-labelledby="event-context-title">
          <h3 id="event-context-title">事件上下文</h3>
          <p v-if="!recentEvents.length">当前范围内无已登记事件</p>
          <article v-for="event in recentEvents" :key="event.event_id">
            <time>{{ formatShanghaiTime(event.event_start) }}</time>
            <strong>{{ eventLabel(event.event_type) }}</strong>
            <p>{{ event.note || '未填写说明' }}</p>
          </article>
          <small>事件只作时间对齐，不自动解释为因果。</small>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.heart-demo-notice { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 12px; padding: 14px 16px; border: 1px solid var(--border-strong); background: var(--surface-muted); color: var(--warning-dark); }
.heart-demo-notice h2 { margin: 0; color: var(--text); font-family: var(--font-display); font-size: 16px; }
.heart-demo-notice p { grid-column: 2; margin: 2px 0 0; color: var(--text-muted); font-size: 11px; line-height: 1.5; }
.heart-demo-notice .command-button { grid-column: 3; grid-row: 1 / span 2; white-space: nowrap; }
.heart-archive { min-width: 0; }
.heart-archive-heading { min-height: 78px; display: flex; justify-content: space-between; align-items: center; gap: 18px; border-bottom: 1px solid var(--border); }
.heart-archive-heading h2 { margin: 0; font-family: var(--font-display); font-size: 23px; }
.heart-range-switch { display: flex; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; }
.heart-range-switch button { min-width: 44px; height: 34px; border: 0; border-right: 1px solid var(--border); background: var(--surface); color: var(--text-muted); cursor: pointer; }
.heart-range-switch button:last-child { border-right: 0; }
.heart-range-switch button.active { background: var(--text); color: var(--surface); }
.heart-source-note { display: flex; align-items: center; gap: 6px; margin: 12px 0; color: var(--warning-dark); font-size: 11px; }
.heart-archive > :deep(.heart-section) { padding: 18px 0 22px; border-bottom: 1px solid var(--border); }
.heart-archive-layout { display: grid; grid-template-columns: minmax(0, 1fr) 280px; gap: 22px; padding-top: 20px; }
.heart-archive-main { min-width: 0; }
.heart-profile-side { min-width: 0; border-left: 1px solid var(--border); padding-left: 20px; display: grid; align-content: start; gap: 20px; }
.group-summary, .individual-summary, .event-context { border-bottom: 1px solid var(--border); padding-bottom: 18px; }
.side-heading { display: flex; align-items: center; gap: 7px; }
.side-heading h3, .event-context h3 { margin: 0; font-family: var(--font-display); font-size: 15px; }
dl { margin: 12px 0 0; display: grid; gap: 8px; }
dl div { display: flex; justify-content: space-between; gap: 10px; }
dt { color: var(--text-muted); font-size: 10px; }
dd { margin: 0; color: var(--text); font-family: var(--font-data); font-size: 11px; }
.group-summary > p { margin: 12px 0 0; color: var(--text-secondary); font-size: 12px; font-weight: 650; }
.individual-summary__head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.individual-summary__head h3 { margin: 0; font-family: var(--font-data); font-size: 16px; }
.individual-summary__head > span { padding: 3px 6px; border: 1px solid var(--border); color: var(--text-muted); font-size: 9px; }
.individual-summary__head > span[data-quality="good"], .individual-summary__head > span[data-quality="usable"] { color: var(--success); border-color: var(--success); }
.primary-reading { margin-top: 12px; display: flex; align-items: baseline; gap: 5px; }
.primary-reading strong { font-family: var(--font-display); font-size: 38px; font-weight: 600; }
.primary-reading span, .individual-summary > small { color: var(--text-muted); font-family: var(--font-data); font-size: 9px; }
.baseline-pending { margin: 13px 0 0; padding: 8px; background: var(--surface-muted); color: var(--text-muted); font-size: 10px; }
.event-context > p, .event-context article p { color: var(--text-muted); font-size: 10px; }
.event-context article { padding: 10px 0; border-bottom: 1px solid var(--border); display: grid; gap: 3px; }
.event-context time, .event-context small { color: var(--text-muted); font-family: var(--font-data); font-size: 9px; }
.event-context article strong { font-size: 11px; }
@media (max-width: 1179px) {
  .heart-archive-layout { grid-template-columns: 1fr; }
  .heart-profile-side { border-left: 0; border-top: 1px solid var(--border); padding: 20px 0 0; grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 767px) {
  .heart-demo-notice { grid-template-columns: auto 1fr; }
  .heart-demo-notice p { grid-column: 2; }
  .heart-demo-notice .command-button { grid-column: 2; grid-row: auto; justify-self: start; }
  .heart-archive-heading { align-items: flex-start; flex-direction: column; padding: 16px 0; }
  .heart-profile-side { grid-template-columns: 1fr; }
}
</style>
