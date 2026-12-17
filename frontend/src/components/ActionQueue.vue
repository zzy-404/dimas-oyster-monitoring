<script setup lang="ts">
import { BellRing, Check, ClipboardCheck, X } from "lucide-vue-next";
import { computed, ref } from "vue";

import { formatShanghaiTime } from "../format";
import type { AlertItem, ReviewTaskItem } from "../types";

const props = defineProps<{
  alerts: AlertItem[];
  tasks: ReviewTaskItem[];
  busy: boolean;
}>();

const emit = defineEmits<{
  acknowledge: [alertId: string];
  resolve: [taskId: string, decision: "approved" | "rejected"];
}>();

const activeTab = ref<"alerts" | "reviews">("alerts");
const currentCount = computed(() => activeTab.value === "alerts" ? props.alerts.length : props.tasks.length);

function taskTypeLabel(value: ReviewTaskItem["task_type"]): string {
  return value === "memory_candidate" ? "候选病例" : "人工复核";
}
</script>

<template>
  <section class="action-queue" aria-labelledby="queue-title">
    <div class="section-heading compact">
      <div>
        <p class="section-kicker">处置闭环</p>
        <h2 id="queue-title">待办队列</h2>
      </div>
      <span class="queue-total">{{ alerts.length + tasks.length }}</span>
    </div>

    <div class="queue-tabs" role="tablist" aria-label="待办类型">
      <button type="button" role="tab" :aria-selected="activeTab === 'alerts'" :class="{ active: activeTab === 'alerts' }" @click="activeTab = 'alerts'">
        <BellRing :size="16" aria-hidden="true" />预警 <span>{{ alerts.length }}</span>
      </button>
      <button type="button" role="tab" :aria-selected="activeTab === 'reviews'" :class="{ active: activeTab === 'reviews' }" @click="activeTab = 'reviews'">
        <ClipboardCheck :size="16" aria-hidden="true" />复核 <span>{{ tasks.length }}</span>
      </button>
    </div>

    <div v-if="currentCount === 0" class="queue-empty">
      <Check :size="28" :stroke-width="1.5" aria-hidden="true" />
      <strong>当前无待处理事项</strong>
      <span>{{ activeTab === 'alerts' ? '没有未确认预警' : '没有待人工复核项目' }}</span>
    </div>

    <div v-else class="queue-list">
      <article v-for="alert in activeTab === 'alerts' ? alerts : []" :key="alert.alert_id" class="queue-item queue-item--alert">
        <div class="queue-item__meta">
          <span>{{ alert.risk_type }}</span>
          <time>{{ formatShanghaiTime(alert.created_at) }}</time>
        </div>
        <h3>{{ alert.title }}</h3>
        <p>{{ alert.summary }}</p>
        <button class="queue-command" type="button" :disabled="busy" @click="emit('acknowledge', alert.alert_id)">
          <Check :size="15" aria-hidden="true" />确认预警
        </button>
      </article>

      <article v-for="task in activeTab === 'reviews' ? tasks : []" :key="task.task_id" class="queue-item">
        <div class="queue-item__meta">
          <span>{{ taskTypeLabel(task.task_type) }}</span>
          <time>{{ formatShanghaiTime(task.created_at) }}</time>
        </div>
        <h3>{{ task.title }}</h3>
        <p>{{ task.reason }}</p>
        <div class="queue-actions">
          <button class="queue-command" type="button" :disabled="busy" @click="emit('resolve', task.task_id, 'approved')">
            <Check :size="15" aria-hidden="true" />批准
          </button>
          <button class="queue-command queue-command--reject" type="button" :disabled="busy" @click="emit('resolve', task.task_id, 'rejected')">
            <X :size="15" aria-hidden="true" />拒绝
          </button>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.action-queue { min-width: 0; }
.queue-total { min-width: 29px; height: 29px; display: grid; place-items: center; border: 1px solid var(--border); border-radius: 50%; color: var(--text-secondary); font-family: var(--font-data); font-size: 12px; }
.queue-tabs { display: grid; grid-template-columns: 1fr 1fr; border-bottom: 1px solid var(--border); }
.queue-tabs button { min-height: 42px; border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--text-muted); display: flex; align-items: center; justify-content: center; gap: 7px; cursor: pointer; }
.queue-tabs button.active { border-bottom-color: var(--analysis); color: var(--analysis); font-weight: 700; }
.queue-tabs span { min-width: 20px; padding: 2px 5px; border-radius: 10px; background: var(--surface-muted); font-family: var(--font-data); font-size: 10px; }
.queue-list { max-height: 338px; overflow: auto; }
.queue-item { padding: 14px 2px; border-bottom: 1px solid var(--border); }
.queue-item:last-child { border-bottom: 0; }
.queue-item__meta { display: flex; justify-content: space-between; gap: 10px; color: var(--analysis); font-family: var(--font-data); font-size: 10px; }
.queue-item__meta time { color: var(--text-muted); }
.queue-item h3 { margin: 7px 0 4px; font-size: 13px; }
.queue-item p { margin: 0 0 10px; color: var(--text-secondary); font-size: 12px; line-height: 1.5; }
.queue-item--alert .queue-item__meta span { color: var(--danger); }
.queue-actions { display: flex; gap: 8px; }
.queue-command { min-height: 34px; padding: 0 10px; border: 1px solid var(--analysis); border-radius: 4px; background: var(--surface); color: var(--analysis); display: inline-flex; align-items: center; justify-content: center; gap: 5px; font-weight: 650; cursor: pointer; }
.queue-command--reject { border-color: var(--border-strong); color: var(--text-muted); }
.queue-command:disabled { opacity: 0.5; cursor: wait; }
.queue-empty { min-height: 245px; display: grid; place-content: center; justify-items: center; gap: 7px; color: var(--text-muted); text-align: center; }
.queue-empty strong { color: var(--text-secondary); font-size: 13px; }
.queue-empty span { font-size: 11px; }
</style>
