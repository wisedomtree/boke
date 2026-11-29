<script setup lang="ts">
// 服务选择器（共享）：Boke Agent / Harness / DeepSeek 官网。只负责展示与选中，不处理路由。
import { ref } from 'vue'
import Icon from '@/components/Ui/Icon'
import { AI_SERVICES, type AiServiceId } from './useAiChat'

defineProps<{ modelValue: AiServiceId; compact?: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', id: AiServiceId): void }>()

const open = ref(false)
function pick(id: AiServiceId) {
  open.value = false
  emit('update:modelValue', id)
}
</script>

<template>
  <div class="svc">
    <button class="svc-btn" @click="open = !open">
      <span class="svc-name">{{ AI_SERVICES.find((s) => s.id === modelValue)?.name || modelValue }}</span>
      <Icon name="expand" :size="11" />
    </button>
    <div v-if="open" class="svc-pop" @mouseleave="open = false">
      <button v-for="s in AI_SERVICES" :key="s.id" class="svc-item"
        :class="{ active: s.id === modelValue, off: !s.online }" @click="pick(s.id)">
        <span class="svc-dot" />
        <span class="svc-txt">
          <b>{{ s.name }}</b>
          <small>{{ s.desc }}</small>
        </span>
        <Icon v-if="s.id === modelValue" name="check" :size="12" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.svc{position:relative}
.svc-btn{display:inline-flex;align-items:center;gap:6px;padding:5px 9px;border-radius:8px;border:1px solid var(--line);
  background:transparent;color:var(--ink-2);font-size:11.5px;font-weight:600;cursor:pointer}
.svc-btn:hover{color:var(--brand);border-color:var(--brand)}
.svc-pop{position:absolute;top:32px;left:0;z-index:50;min-width:240px;padding:5px;border-radius:12px;
  background:color-mix(in srgb,var(--paper) calc(var(--l4-a,1) * 100%),transparent);border:1px solid var(--line);
  box-shadow:0 18px 40px -14px rgba(20,22,40,.35);display:flex;flex-direction:column;gap:2px}
.svc-item{display:flex;align-items:flex-start;gap:8px;padding:7px 9px;border-radius:8px;text-align:left;cursor:pointer;color:var(--ink)}
.svc-item:hover{background:color-mix(in srgb,var(--brand) 8%,transparent)}
.svc-item.active{background:color-mix(in srgb,var(--brand) 10%,transparent)}
.svc-item.off{opacity:.62}
.svc-dot{width:6px;height:6px;border-radius:50%;background:var(--mint);margin-top:6px;flex-shrink:0}
.svc-item.off .svc-dot{background:#F59E0B}
.svc-txt{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.svc-txt b{font-size:11.5px}
.svc-txt small{font-size:10px;color:var(--ink-3);line-height:1.5}
</style>
