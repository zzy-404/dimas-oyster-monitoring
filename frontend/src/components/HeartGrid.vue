<script setup lang="ts">
import { Activity, ChevronRight } from "lucide-vue-next";

import { formatMetric, formatShanghaiTime } from "../format";
import type { HeartChannel, HeartRateView } from "../types";

defineProps<{ heart: HeartRateView }>();
const emit = defineEmits<{ select: [oysterId: string] }>();

function channelState(status: HeartChannel["status"]): string {
  if (status === "valid") return "有效";
  if (status === "low_quality") return "低质量";
  return "未接入";
}

function selectChannel(channel: HeartChannel): void {
  if (channel.status === "valid") emit("select", channel.oyster_id);
}
</script>

<template>
  <section class="heart-section" aria-labelledby="heart-title">
    <div class="section-heading">
      <div>
        <p class="section-kicker">个体生理</p>
        <h2 id="heart-title">八只牡蛎 · 当前心率</h2>
      </div>
      <span class="section-time">{{ formatShanghaiTime(heart.observed_at) }}</span>
    </div>

    <div class="heart-grid">
      <button
        v-for="channel in heart.channels"
        :key="channel.oyster_id"
        class="heart-channel"
        :class="`heart-channel--${channel.status}`"
        data-testid="heart-channel"
        type="button"
        :aria-label="channel.status === 'valid' ? `查看${channel.oyster_id}心率档案` : `${channel.oyster_id}${channelState(channel.status)}`"
        :aria-disabled="channel.status !== 'valid'"
        @click="selectChannel(channel)"
      >
        <span class="heart-channel__head">
          <strong>{{ channel.oyster_id }}</strong>
          <Activity :size="16" :stroke-width="1.8" aria-hidden="true" />
        </span>
        <span class="heart-channel__value">
          <strong>{{ formatMetric(channel.bpm, 0) }}</strong>
          <small v-if="channel.bpm !== null">BPM</small>
        </span>
        <span class="heart-channel__foot">
          <span>{{ channelState(channel.status) }}</span>
          <span>质量 {{ channel.signal_quality === null ? "—" : `${Math.round(channel.signal_quality * 100)}%` }}</span>
        </span>
        <span class="quality-track" aria-hidden="true">
          <i :style="{ width: channel.signal_quality === null ? '0%' : `${channel.signal_quality * 100}%` }" />
        </span>
        <ChevronRight v-if="channel.status === 'valid'" class="heart-channel__arrow" :size="15" aria-hidden="true" />
      </button>
    </div>
  </section>
</template>

<style scoped>
.heart-section { min-width: 0; }
.heart-grid { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); border: 1px solid var(--border-strong); }
.heart-channel {
  min-width: 0; min-height: 124px; padding: 12px; border: 0; border-right: 1px solid var(--border);
  background: var(--surface); color: var(--text); display: grid; grid-template-rows: auto 1fr auto 3px;
  gap: 7px; text-align: left; position: relative;
}
.heart-channel:last-child { border-right: 0; }
.heart-channel[aria-disabled="false"] { cursor: pointer; }
.heart-channel[aria-disabled="false"]:hover { background: var(--surface-muted); }
.heart-channel--missing { background: var(--surface-muted); color: var(--text-muted); cursor: default; }
.heart-channel--low_quality { color: var(--warning-dark); }
.heart-channel__head, .heart-channel__foot { display: flex; justify-content: space-between; align-items: center; gap: 5px; }
.heart-channel__head { font-family: var(--font-data); }
.heart-channel__head strong { font-size: 12px; }
.heart-channel__value { display: flex; align-items: baseline; gap: 4px; }
.heart-channel__value > strong { font-family: var(--font-display); font-size: 29px; font-weight: 600; }
.heart-channel__value small, .heart-channel__foot { font-size: 9px; }
.quality-track { height: 3px; background: var(--border); overflow: hidden; }
.quality-track i { display: block; height: 100%; background: var(--do); }
.heart-channel__arrow { position: absolute; right: 8px; top: 9px; color: var(--text-muted); }
@media (max-width: 1179px) {
  .heart-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .heart-channel:nth-child(4) { border-right: 0; }
  .heart-channel:nth-child(-n + 4) { border-bottom: 1px solid var(--border); }
}
@media (max-width: 767px) {
  .heart-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .heart-channel { min-height: 110px; }
  .heart-channel:nth-child(2n) { border-right: 0; }
  .heart-channel:nth-child(-n + 6) { border-bottom: 1px solid var(--border); }
}
</style>
