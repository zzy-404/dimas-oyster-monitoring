<script setup lang="ts">
import { CalendarPlus, X } from "lucide-vue-next";
import { reactive, watch } from "vue";

import type { EventInput } from "../types";

const props = defineProps<{ open: boolean; busy: boolean }>();
const emit = defineEmits<{ close: []; submit: [input: EventInput] }>();

const form = reactive({
  event_type: "feeding",
  phase: "during",
  visible_to_agents: true,
  event_start: "",
  event_end: "",
  note: "",
});

function localDateTime(date = new Date()): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function reset(): void {
  form.event_type = "feeding";
  form.phase = "during";
  form.visible_to_agents = true;
  form.event_start = localDateTime();
  form.event_end = "";
  form.note = "";
}

function submit(): void {
  emit("submit", {
    event_type: form.event_type,
    phase: form.phase,
    visible_to_agents: form.visible_to_agents,
    event_start: new Date(form.event_start).toISOString(),
    event_end: form.event_end ? new Date(form.event_end).toISOString() : null,
    note: form.note.trim(),
  });
}

watch(() => props.open, (open) => { if (open) reset(); });
</script>

<template>
  <div v-if="open" class="dialog-backdrop" @click.self="emit('close')">
    <section class="event-dialog" role="dialog" aria-modal="true" aria-labelledby="event-dialog-title">
      <header>
        <div>
          <p class="section-kicker">实验记录</p>
          <h2 id="event-dialog-title">登记养殖事件</h2>
        </div>
        <button class="icon-button" type="button" title="关闭" aria-label="关闭事件窗口" :disabled="busy" @click="emit('close')">
          <X :size="18" aria-hidden="true" />
        </button>
      </header>

      <form @submit.prevent="submit">
        <label>
          <span>事件类型</span>
          <select v-model="form.event_type" required>
            <option value="feeding">投喂</option>
            <option value="partial_water_change">部分换水</option>
            <option value="freshwater_addition">淡水加入</option>
            <option value="aerator_state_change">增氧机状态变化</option>
            <option value="chiller_state_change">冷水机状态变化</option>
            <option value="filter_maintenance">过滤器维护</option>
            <option value="sensor_maintenance">传感器维护</option>
            <option value="oyster_handling">牡蛎操作</option>
            <option value="other">其他</option>
          </select>
        </label>

        <label>
          <span>事件阶段</span>
          <select v-model="form.phase" required>
            <option value="pre">事件前</option>
            <option value="during">进行中</option>
            <option value="recovery">恢复期</option>
          </select>
        </label>

        <label>
          <span>开始时间</span>
          <input v-model="form.event_start" type="datetime-local" required />
        </label>

        <label>
          <span>结束时间</span>
          <input v-model="form.event_end" type="datetime-local" />
        </label>

        <label class="full-width">
          <span>记录说明</span>
          <textarea v-model="form.note" rows="4" maxlength="1000" placeholder="例如：常规投喂，增氧机暂停 15 分钟" />
        </label>

        <label class="visibility-toggle full-width">
          <input v-model="form.visible_to_agents" type="checkbox" />
          <span>作为可见事件提供给分析工作流</span>
        </label>

        <footer class="full-width">
          <button class="secondary-button" type="button" :disabled="busy" @click="emit('close')">取消</button>
          <button class="command-button" type="submit" :disabled="busy">
            <CalendarPlus :size="17" aria-hidden="true" />{{ busy ? "登记中" : "登记事件" }}
          </button>
        </footer>
      </form>
    </section>
  </div>
</template>

<style scoped>
.dialog-backdrop { position: fixed; inset: 0; z-index: 50; padding: 20px; background: rgba(16, 29, 26, 0.46); display: grid; place-items: center; }
.event-dialog { width: min(620px, 100%); max-height: calc(100vh - 40px); overflow: auto; border: 1px solid var(--border-strong); border-radius: 6px; background: var(--surface); box-shadow: 0 22px 70px rgba(15, 30, 27, 0.22); }
.event-dialog header { padding: 18px 20px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }
.event-dialog h2 { margin: 3px 0 0; font-size: 19px; }
.event-dialog form { padding: 20px; display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.event-dialog label { display: grid; gap: 7px; color: var(--text-secondary); font-size: 12px; font-weight: 650; }
.event-dialog select, .event-dialog input, .event-dialog textarea { width: 100%; border: 1px solid var(--border-strong); border-radius: 4px; background: var(--surface); color: var(--text); font: inherit; font-weight: 400; }
.event-dialog select, .event-dialog input { min-height: 42px; padding: 0 10px; }
.event-dialog textarea { padding: 10px; resize: vertical; }
.full-width { grid-column: 1 / -1; }
.visibility-toggle { grid-template-columns: 18px 1fr !important; align-items: center; }
.visibility-toggle input { width: 17px; min-height: 17px; accent-color: var(--analysis); }
.event-dialog footer { display: flex; justify-content: flex-end; gap: 9px; padding-top: 4px; }
@media (max-width: 600px) {
  .dialog-backdrop { padding: 10px; align-items: end; }
  .event-dialog { max-height: calc(100vh - 20px); }
  .event-dialog form { grid-template-columns: 1fr; padding: 16px; }
  .full-width { grid-column: 1; }
}
</style>
