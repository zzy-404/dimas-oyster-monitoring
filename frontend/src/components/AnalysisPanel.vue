<script setup lang="ts">
import { ArrowRight, Bot, Clock3 } from "lucide-vue-next";

import { formatLatency, formatShanghaiTime, statusLabel } from "../format";
import type { AnalysisRun, DashboardMode } from "../types";

defineProps<{ analysis: AnalysisRun | null; mode: DashboardMode }>();
</script>

<template>
  <section class="analysis-panel" aria-labelledby="analysis-title">
    <div class="section-heading compact">
      <div>
        <p class="section-kicker">{{ statusLabel(mode) }}</p>
        <h2 id="analysis-title">智能体分析</h2>
      </div>
      <Bot :size="21" :stroke-width="1.7" aria-hidden="true" />
    </div>

    <div v-if="analysis?.result" class="analysis-content">
      <div class="analysis-status-row">
        <span class="status-chip" :data-status="analysis.result.status">
          {{ statusLabel(analysis.result.status) }}
        </span>
        <span>{{ analysis.result.risk_type }}</span>
      </div>
      <code class="analysis-route">{{ analysis.result.analysis_route }}</code>
      <p class="analysis-summary">{{ analysis.result.summary }}</p>
      <div class="analysis-action">
        <ArrowRight :size="16" aria-hidden="true" />
        <span>{{ analysis.result.action }}</span>
      </div>
      <ul v-if="analysis.result.evidence.length" class="evidence-list">
        <li v-for="item in analysis.result.evidence.slice(0, 4)" :key="`${item.source}-${item.variable}-${item.observation}`">
          <span>{{ item.variable }}</span>
          <p>{{ item.observation }}</p>
        </li>
      </ul>
      <div class="analysis-meta">
        <span>模型调用 {{ analysis.result.processing.llm_call_count }}</span>
        <span><Clock3 :size="14" aria-hidden="true" /> {{ formatLatency(analysis.latency_ms) }}</span>
        <time>{{ formatShanghaiTime(analysis.finished_at) }}</time>
      </div>
    </div>

    <div v-else class="panel-empty">
      <Bot :size="30" :stroke-width="1.4" aria-hidden="true" />
      <strong>暂无分析结果</strong>
      <span>{{ mode === 'live' ? '等待实时窗口满足条件' : '选择回放案例后运行' }}</span>
    </div>
  </section>
</template>

<style scoped>
.analysis-panel { min-height: 430px; border-left: 1px solid var(--border); padding-left: 20px; display: flex; flex-direction: column; }
.analysis-content { display: flex; flex-direction: column; gap: 13px; min-height: 0; }
.analysis-status-row { display: flex; align-items: center; gap: 9px; color: var(--text-muted); font-size: 12px; }
.status-chip { display: inline-flex; align-items: center; min-height: 25px; padding: 0 9px; border-radius: 4px; background: var(--surface-muted); color: var(--text); font-weight: 700; }
.status-chip[data-status="warning"], .status-chip[data-status="sensor_check"] { background: var(--danger-soft); color: var(--danger); }
.status-chip[data-status="watch"], .status-chip[data-status="uncertain"] { background: var(--warning-soft); color: var(--warning-dark); }
.status-chip[data-status="normal"] { background: var(--success-soft); color: var(--success); }
.analysis-route { color: var(--analysis); font-size: 11px; overflow-wrap: anywhere; }
.analysis-summary { margin: 0; font-size: 15px; font-weight: 650; line-height: 1.65; }
.analysis-action { display: flex; align-items: flex-start; gap: 8px; padding: 10px 0; border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); color: var(--text-secondary); font-size: 13px; line-height: 1.55; }
.analysis-action svg { flex: 0 0 auto; margin-top: 2px; color: var(--analysis); }
.evidence-list { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; overflow: auto; }
.evidence-list li { border-left: 2px solid var(--analysis-soft); padding-left: 9px; }
.evidence-list span { font-family: var(--font-data); font-size: 10px; color: var(--analysis); }
.evidence-list p { margin: 2px 0 0; color: var(--text-secondary); font-size: 12px; line-height: 1.45; }
.analysis-meta { margin-top: auto; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px; color: var(--text-muted); font-family: var(--font-data); font-size: 10px; }
.analysis-meta span { display: flex; align-items: center; gap: 5px; }
.panel-empty { flex: 1; min-height: 300px; display: grid; place-content: center; justify-items: center; gap: 8px; color: var(--text-muted); text-align: center; }
.panel-empty strong { color: var(--text-secondary); font-size: 14px; }
.panel-empty span { font-size: 12px; }
@media (max-width: 980px) {
  .analysis-panel { border-left: 0; border-top: 1px solid var(--border); padding: 20px 0 0; min-height: 360px; }
}
</style>
