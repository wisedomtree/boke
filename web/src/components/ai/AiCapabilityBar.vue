<script setup lang="ts">
// 能力开关条：查库 / 联网 / 工具 / 工作流。默认值由后端 capabilities 下发。
import type { Capabilities } from './useAiChat'

defineProps<{ caps: Capabilities; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'toggle', key: keyof Capabilities): void }>()

const ITEMS: { key: keyof Capabilities; label: string; hint: string; locked?: boolean }[] = [
  { key: 'library', label: '查库', hint: '检索个人层与 LLMwiki' },
  { key: 'web', label: '联网', hint: '联网抓取尚未接入，默认关闭', locked: true },
  { key: 'tools', label: '工具', hint: '允许 Agent 调用只读工具' },
  { key: 'workflow', label: '工作流', hint: '多步工作流尚未接入，默认关闭', locked: true },
]
</script>

<template>
  <div class="capbar">
    <button
      v-for="it in ITEMS"
      :key="it.key"
      class="cap"
      :class="{ on: caps[it.key], locked: it.locked }"
      :title="it.hint"
      :disabled="disabled"
      @click="emit('toggle', it.key)"
    >
      <span class="cap-dot" />{{ it.label }}
    </button>
  </div>
</template>

<style scoped>
.capbar{display:flex;align-items:center;gap:4px;min-width:0;overflow:hidden}
.cap{display:inline-flex;align-items:center;gap:4px;padding:3px 8px;border-radius:99px;border:1px solid var(--line);
  background:transparent;color:var(--ink-3);font-size:10.5px;font-weight:600;cursor:pointer;transition:all var(--dur-fast);white-space:nowrap}
.cap:hover{border-color:color-mix(in srgb,var(--brand) 45%,var(--line));color:var(--brand)}
.cap-dot{width:5px;height:5px;border-radius:50%;background:currentColor;opacity:.5}
.cap.on{color:#179a3b;border-color:rgba(48,209,88,.35);background:rgba(48,209,88,.09)}
.cap.on .cap-dot{opacity:1;background:#30D158}
.cap.locked{opacity:.55}
.cap:disabled{opacity:.4;cursor:default}
</style>
