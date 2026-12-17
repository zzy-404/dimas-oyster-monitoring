<script setup lang="ts">
import { AlertCircle, CheckCircle2 } from "lucide-vue-next";

defineProps<{ tone: "success" | "error"; message: string }>();
</script>

<template>
  <aside class="app-toast" :class="`app-toast--${tone}`" role="status" aria-live="polite">
    <CheckCircle2 v-if="tone === 'success'" :size="19" aria-hidden="true" />
    <AlertCircle v-else :size="19" aria-hidden="true" />
    <span>{{ message }}</span>
  </aside>
</template>

<style scoped>
.app-toast { position: fixed; right: 22px; bottom: 22px; z-index: 70; width: min(360px, calc(100vw - 28px)); min-height: 48px; padding: 11px 14px; border: 1px solid var(--border-strong); border-left-width: 4px; border-radius: 5px; background: var(--surface); box-shadow: 0 12px 35px rgba(22, 38, 35, 0.17); display: flex; align-items: center; gap: 9px; color: var(--text-secondary); font-size: 13px; }
.app-toast--success { border-left-color: var(--success); }
.app-toast--success svg { color: var(--success); }
.app-toast--error { border-left-color: var(--danger); }
.app-toast--error svg { color: var(--danger); }
@media (max-width: 520px) { .app-toast { right: 14px; bottom: 14px; } }
</style>
