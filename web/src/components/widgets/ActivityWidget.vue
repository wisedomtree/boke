<script setup lang="ts">
// 侧栏组件：每月活跃度（第29轮 n3 从 WidgetBox 拆分，含日历热力图样式随迁）。
// 数据接口：按天聚合 blog store.recent 的发文量，仅展示选中月份。
import { computed, onMounted, ref } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import type { WidgetItem } from '@/stores/ui'

defineProps<{ wid: WidgetItem }>()
const blog = useBlogStore()
const ui = useUiStore()

onMounted(() => { blog.loadMeta() })

// 按天聚合发文量
const dayCount = computed(() => {
  const m: Record<string, number> = {}
  for (const r of blog.recent) {
    const t = new Date(r.updated_at)
    if (isNaN(t.getTime())) continue
    const k = `${t.getFullYear()}-${t.getMonth()}-${t.getDate()}`
    m[k] = (m[k] || 0) + 1
  }
  return m
})
// 每月活跃度：只显示选中月份的热力图，可上一月 / 下一月 / 回本月
const monthCursor = ref({ y: new Date().getFullYear(), m: new Date().getMonth() })
function shiftMonth(d: number) {
  const dt = new Date(monthCursor.value.y, monthCursor.value.m + d, 1)
  monthCursor.value = { y: dt.getFullYear(), m: dt.getMonth() }
}
const monthLabel = computed(() => `${monthCursor.value.y}年${monthCursor.value.m + 1}月`)
const isCurrentMonth = computed(() => {
  const n = new Date()
  return monthCursor.value.y === n.getFullYear() && monthCursor.value.m === n.getMonth()
})
const monthGrid = computed(() => {
  const { y, m } = monthCursor.value
  // 正常日历：周一为每周第一天（对齐 7 列 = 周一~周日），日期按周成行、严格递增
  const startPad = (new Date(y, m, 1).getDay() + 6) % 7   // 0=周一..6=周日，开头补空白格
  const days = new Date(y, m + 1, 0).getDate()     // 当月天数
  const now = new Date()
  const cells: { k: string; v: number; num: number; full: string; today: boolean; blank: boolean }[] = []
  for (let p = 0; p < startPad; p++) cells.push({ k: '', v: 0, num: 0, full: '', today: false, blank: true })
  for (let d = 1; d <= days; d++) {
    const dt = new Date(y, m, d)
    const k = `${dt.getFullYear()}-${dt.getMonth()}-${dt.getDate()}`
    cells.push({
      k: `${y}-${m}-${d}`,
      v: dayCount.value[k] || 0,
      num: d,
      full: `${y}年${m + 1}月${d}日`,
      today: dt.getFullYear() === now.getFullYear() && dt.getMonth() === now.getMonth() && dt.getDate() === now.getDate(),
      blank: false,
    })
  }
  while (cells.length % 7) cells.push({ k: '', v: 0, num: 0, full: '', today: false, blank: true })
  const weeks: { k: string; v: number; num: number; full: string; today: boolean; blank: boolean }[][] = []
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7))
  return weeks
})
const monthTotal = computed(() => {
  const { y, m } = monthCursor.value
  let t = 0
  for (const [k, v] of Object.entries(dayCount.value)) {
    const [yy, mm] = k.split('-').map(Number)
    if (yy === y && mm === m) t += v
  }
  return t
})
// 7 列 = 周一~周日（行内从左到右，日期按其所在星期排布）
const WEEK_LABEL = ['一', '二', '三', '四', '五', '六', '日']
const lvl = (v: number) => (v <= 0 ? 0 : v === 1 ? 1 : v === 2 ? 2 : 3)
</script>

<template>
  <div class="wt"><span class="ic"><Icon name="calendar" :size="12" /></span>每月活跃度<span class="hh-n">{{ monthTotal }}</span>
    <button class="wt-exp" type="button" title="放大" aria-label="放大活跃度面板"
      @click="ui.openWidgetPopup('activity')"><Icon name="expand" :size="11" /></button>
  </div>
  <div class="heat-head">
    <button class="hh-btn" @click="shiftMonth(-1)" title="上一月"><Icon name="arrow-back" :size="11" /></button>
    <span class="hh-label">{{ monthLabel }}</span>
    <button class="hh-btn" @click="shiftMonth(1)" title="下一月"><Icon name="arrow-r" :size="11" /></button>
    <button v-if="!isCurrentMonth" class="hh-today" title="回到本月"
      @click="monthCursor = { y: new Date().getFullYear(), m: new Date().getMonth() }">本月</button>
  </div>
  <div class="heat">
    <div class="heat-cal">
      <span v-for="(w, hi) in WEEK_LABEL" :key="'h' + hi" class="hwl">{{ w }}</span>
      <template v-for="(wk, wi) in monthGrid" :key="'w' + wi">
        <span v-for="(c, di) in wk" :key="wi + '-' + di" class="hcell"
          :class="[c.blank ? 'blank' : 'l' + lvl(c.v), { today: c.today }]"
          :title="c.blank ? '' : c.full + ' · ' + c.v + ' 篇'">
          <template v-if="!c.blank">{{ c.num }}</template>
        </span>
      </template>
    </div>
    <div class="heat-meta">
      <span class="hml">当月发文热度（自左向右、自上而下为 1 号到月末）</span>
      <span class="hm-legend">少<i class="hcell l0"></i><i class="hcell l1"></i><i class="hcell l2"></i><i class="hcell l3"></i>多</span>
    </div>
  </div>
</template>

<style scoped>
.heat{display:flex;flex-direction:column;gap:6px}
.heat-head{display:flex;align-items:center;gap:2px;margin-top:2px}
.hh-label{font-size:11px;font-weight:700;color:var(--ink-2);flex:1;white-space:nowrap}
.hh-btn{width:20px;height:20px;display:grid;place-items:center;border-radius:6px;color:var(--ink-3);background:transparent;cursor:pointer;transition:all var(--dur-fast)}
.hh-btn:hover{background:rgba(30,32,50,.08);color:var(--ink)}
.hh-today{font-size:9.5px;color:var(--brand);padding:2px 7px;border-radius:6px;background:rgba(94,92,230,.12);cursor:pointer;margin-left:2px}
/* 日历式热力图：7 列固定 + 星期表头行在上，各周行依次排下 */
.heat-cal{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;width:100%}
.hwl{height:16px;line-height:16px;font-size:9px;font-weight:700;color:var(--ink-3);text-align:center;white-space:nowrap}
.hcell{width:100%;aspect-ratio:1;min-height:20px;border-radius:6px;background:rgba(30,32,50,.06);display:grid;place-items:center;font-size:9px;font-weight:700;color:var(--ink-3);position:relative}
.hcell.blank{visibility:hidden}
.hcell.l1{background:rgba(94,92,230,.22);color:#43439a}
.hcell.l2{background:rgba(94,92,230,.5);color:#fff}
.hcell.l3{background:var(--brand);color:#fff}
.hcell.today{box-shadow:0 0 0 1.5px var(--brand);z-index:1}
.heat-meta{display:flex;align-items:center;gap:6px;font-size:9px;color:var(--ink-3);margin-top:2px}
.heat-meta .hm-legend{display:flex;align-items:center;gap:3px;margin-left:auto}
.hm-legend *{flex:none}
.hm-legend .hcell{width:12px;height:12px;min-height:12px;border-radius:3px;font-size:0}
.hh-n{font-size:10px;font-weight:600;color:var(--ink-3)}
</style>
