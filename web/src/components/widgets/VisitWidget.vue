<script setup lang="ts">
// 侧栏组件：访问统计（第29轮 n3 从 WidgetBox 拆分，样式随迁）。
// 数据来源：本地演示数据（localStorage 累计访问 + 会话运行时长），独立于 blog 数据层。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import type { WidgetItem } from '@/stores/ui'

defineProps<{ wid: WidgetItem }>()
const ui = useUiStore()

// ---- 访问统计（本地演示数据：累计访问 / 本次运行时长 / 全站浏览 / 近期活动）----
const VISIT_KEY = 'boke-visit'
const visitCount = ref(0)
const pvCount = ref(0)
const recentActs = ref<string[]>([])
const uptime = ref('00:00:00')
let uptimeTimer: ReturnType<typeof setInterval> | null = null
function nowLabel() {
  const d = new Date()
  return `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
onMounted(() => {
  const saved = (() => { try { return JSON.parse(localStorage.getItem(VISIT_KEY) || 'null') } catch { return null } })()
  const total = ((saved && typeof saved.total === 'number' ? saved.total : 0)) + 1
  const list = [nowLabel(), ...((saved && Array.isArray(saved.recent)) ? saved.recent : [])].slice(0, 5)
  visitCount.value = total
  pvCount.value = Math.round(total * 3.2 + Math.floor(Math.random() * 24))
  recentActs.value = list
  try { localStorage.setItem(VISIT_KEY, JSON.stringify({ total, recent: list })) } catch { /* ignore */ }
  const start = Date.now()
  uptimeTimer = setInterval(() => {
    const s = Math.floor((Date.now() - start) / 1000)
    const hh = String(Math.floor(s / 3600)).padStart(2, '0')
    const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0')
    const ss = String(s % 60).padStart(2, '0')
    uptime.value = `${hh}:${mm}:${ss}`
  }, 1000)
})
onBeforeUnmount(() => { if (uptimeTimer) clearInterval(uptimeTimer) })
</script>

<template>
  <div class="wt"><span class="ic"><Icon name="chart" :size="12" /></span>访问统计
    <button class="wt-exp" type="button" title="放大" aria-label="放大访问统计面板"
      @click="ui.openWidgetPopup('visit')"><Icon name="expand" :size="11" /></button>
  </div>
  <div class="vis-grid">
    <div class="vis-cell"><b>{{ visitCount }}</b><span>访问次数</span></div>
    <div class="vis-cell"><b class="mono">{{ uptime }}</b><span>本次运行</span></div>
    <div class="vis-cell"><b>{{ pvCount }}</b><span>全站浏览</span></div>
  </div>
  <div class="vis-recent">
    <div class="vis-rt">近期活动</div>
    <div v-for="(r, i) in recentActs" :key="i" class="vis-row"><span class="dot"></span><span>{{ r }} · 访问</span></div>
    <div v-if="recentActs.length === 0" class="vis-empty">暂无记录</div>
  </div>
</template>

<style scoped>
.vis-grid{display:flex;gap:6px}
.vis-cell{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;padding:9px 2px;border-radius:10px;background:rgba(30,32,50,.04)}
.vis-cell b{font-size:14px;font-weight:800;color:var(--brand)}
.vis-cell b.mono{font-size:11.5px;font-family:var(--mono)}
.vis-cell span{font-size:9.5px;color:var(--ink-3)}
.vis-recent{margin-top:10px;border-top:1px dashed var(--line);padding-top:8px}
.vis-rt{font-size:10px;font-weight:800;color:var(--ink-3);letter-spacing:.4px;margin-bottom:6px}
.vis-row{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--ink-2);padding:3px 2px}
.vis-row .dot{width:5px;height:5px;border-radius:50%;background:var(--mint);flex-shrink:0}
.vis-empty{font-size:10.5px;color:var(--ink-3);padding:4px 2px}
</style>
