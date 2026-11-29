<script setup lang="ts">
import { ref, watch } from 'vue'

interface TocItem { level: number; text: string; anchor: string }
const props = defineProps<{ toc: TocItem[] }>()

const active = ref('')
function go(item: TocItem) {
  active.value = item.anchor
  const el = document.getElementById(item.anchor)
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
watch(() => props.toc, (t) => {
  if (t.length && !active.value) active.value = t[0].anchor
})
</script>

<template>
  <div class="toc-panel">
    <div class="tt">目录</div>
    <div v-if="toc.length === 0" class="set-hint" style="padding:4px 2px">本篇暂无标题</div>
    <div v-for="t in toc" :key="t.anchor + t.text" class="toc-item"
      :class="{ active: active === t.anchor, lv2: t.level >= 3 }"
      @click="go(t)">{{ t.text }}</div>
  </div>
</template>

<style scoped>
.toc-panel{padding:14px}
.tt{font-size:10px;font-weight:800;color:var(--ink-3);text-transform:uppercase;letter-spacing:.5px;margin-bottom:10px}
.toc-item{display:flex;align-items:center;gap:8px;padding:6px 10px;border-radius:8px;font-size:12.5px;color:var(--ink-2);cursor:pointer;border-left:2px solid transparent;transition:all var(--dur-fast);line-height:1.5}
.toc-item:hover{color:var(--ink);background:rgba(30,32,50,.03)}
.toc-item.active{color:var(--brand);border-left-color:var(--brand);background:color-mix(in srgb,var(--brand) 8%,transparent);font-weight:600}
.toc-item.lv2{padding-left:22px;font-size:12px}
</style>
