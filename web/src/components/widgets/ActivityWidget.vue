<script setup lang="ts">
// 侧栏组件：每月活跃度（第29轮 n3 拆分，第48轮重做，P2 详情态扩展）。
// 内联：单月日历热力图 + 当月发文/登录徽标（月度接口，作者专属；非作者静默回落本地发文）。
// 详情：近 12 个月逐日热力 + KPI（建站/活跃/连续/本年发文）+ 月度发文 + 最近活跃日。
// 口径（设计 §11.0）：活跃 = 当日有公开发文 或 本人登录；历史发文按最后修改日统计（近似），
// 「净增字数」依赖写作流水（P4），未接入前显示「—」，不拿存量字数冒充。
import { computed, onMounted, ref, watch } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { statsApi, type StatsActivity, type StatsActivityRange, type ActivityDay } from '@/api/stats'
import { useWidgetDetail } from '@/composables/useWidgetDetail'
import Icon from '@/components/Ui/Icon'
import type { WidgetItem } from '@/stores/ui'

const props = defineProps<{ wid: WidgetItem; mode?: 'inline' | 'detail' }>()
const blog = useBlogStore()
const ui = useUiStore()
const auth = useAuthStore()
const isDetail = computed(() => props.mode === 'detail')

// ---- 内联：月度游标 ----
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
const pad2 = (n: number) => String(n).padStart(2, '0')
const monthKey = computed(() => `${monthCursor.value.y}-${pad2(monthCursor.value.m + 1)}`)

const actCache = new Map<string, StatsActivity>()
const act = ref<StatsActivity | null>(null)
let requested = ''

async function loadActivity(): Promise<void> {
  if (isDetail.value) return   // 详情走 activeRange，避免月度接口白跑
  const key = monthKey.value
  const cached = actCache.get(key)
  if (cached) { act.value = cached; return }
  if (requested === key) return
  requested = key
  try {
    const r = await statsApi.activity(key)
    actCache.set(key, r)
    if (key === monthKey.value) act.value = r
  } catch {
    if (key === monthKey.value) act.value = null
  } finally {
    if (requested === key) requested = ''
  }
}
onMounted(() => { blog.loadMeta() })
watch(monthKey, () => {
  act.value = actCache.get(monthKey.value) ?? null
  void loadActivity()
}, { immediate: true })

const localPosts = computed(() => {
  const m: Record<string, number> = {}
  for (const r of blog.recent) {
    const t = new Date(r.updated_at)
    if (isNaN(t.getTime())) continue
    const k = `${t.getFullYear()}-${pad2(t.getMonth() + 1)}-${pad2(t.getDate())}`
    m[k] = (m[k] || 0) + 1
  }
  return m
})
const dayMap = computed(() => {
  const out: Record<string, { posts: number; logins: number }> = {}
  if (act.value && act.value.month === monthKey.value) {
    for (const d of act.value.items) out[d.date] = { posts: d.posts, logins: d.logins }
    return out
  }
  for (const [k, v] of Object.entries(localPosts.value)) {
    if (k.startsWith(monthKey.value)) out[k] = { posts: v, logins: 0 }
  }
  return out
})
const monthPosts = computed(() => accountSum('posts'))
const monthLogins = computed(() => accountSum('logins'))
function accountSum(k: 'posts' | 'logins'): number {
  if (act.value && act.value.month === monthKey.value) {
    return k === 'posts' ? act.value.total_posts : act.value.total_logins
  }
  let n = 0
  for (const v of Object.values(dayMap.value)) n += v[k]
  return n
}
const peak = computed(() => {
  let p = 0
  for (const v of Object.values(dayMap.value)) p = Math.max(p, v.posts + v.logins)
  return p
})
function lvl(v: number): 0 | 1 | 2 | 3 {
  if (v <= 0) return 0
  const r = v / Math.max(1, peak.value)
  return r < 0.34 ? 1 : r < 0.67 ? 2 : 3
}
interface Cell { k: string; v: number; num: number; today: boolean; blank: boolean }
const monthGrid = computed<Cell[][]>(() => {
  const { y, m } = monthCursor.value
  const startPad = (new Date(y, m, 1).getDay() + 6) % 7
  const days = new Date(y, m + 1, 0).getDate()
  const now = new Date()
  const cells: Cell[] = []
  for (let p = 0; p < startPad; p++) cells.push({ k: '', v: 0, num: 0, today: false, blank: true })
  for (let d = 1; d <= days; d++) {
    const k = `${y}-${pad2(m + 1)}-${pad2(d)}`
    const day = dayMap.value[k]
    cells.push({
      k, v: (day?.posts || 0) + (day?.logins || 0), num: d,
      today: y === now.getFullYear() && m === now.getMonth() && d === now.getDate(),
      blank: false,
    })
  }
  while (cells.length % 7) cells.push({ k: '', v: 0, num: 0, today: false, blank: true })
  const weeks: Cell[][] = []
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7))
  return weeks
})
const WEEK_LABEL = ['一', '二', '三', '四', '五', '六', '日']

// ---- 详情：近 12 个月 ----
interface ActivityDetail { range: StatsActivityRange; siteDays: number | null }
const { data: ad, loading, error, reload } = useWidgetDetail<ActivityDetail>(
  'activity:range',
  async (signal) => {
    const [r, p] = await Promise.allSettled([
      statsApi.activityRange(12, { signal }),
      statsApi.public({ signal }),
    ])
    if (r.status === 'rejected') throw r.reason   // 热力图是主体，失败即错误态
    return { range: r.value, siteDays: p.status === 'fulfilled' ? p.value.site_days : null }
  },
  { enabled: computed(() => isDetail.value && auth.isAuthor) },
)

const heatMode = ref<'all' | 'posts' | 'logins'>('all')
const heatVal = (d: ActivityDay): number =>
  heatMode.value === 'posts' ? d.posts : heatMode.value === 'logins' ? d.logins : d.posts + d.logins
const heatPeak = computed(() => Math.max(1, ...(ad.value?.range.items ?? []).map(heatVal)))
function heatLvl(v: number): 0 | 1 | 2 | 3 {
  if (v <= 0) return 0
  const r = v / heatPeak.value
  return r < 0.34 ? 1 : r < 0.67 ? 2 : 3
}

interface HCell { date: string; v: number; posts: number; logins: number; blank: boolean; today: boolean }
const now = new Date()
const todayIso = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`
// 周一为首列：用首日星期几补空白格，之后按列流（7 行）排布，等价于 GitHub 的周列
const heatOffset = computed(() => {
  const first = ad.value?.range.items[0]?.date
  if (!first) return 0
  return (new Date(first + 'T00:00:00').getDay() + 6) % 7
})
const heatCells = computed<HCell[]>(() => {
  const out: HCell[] = []
  for (let i = 0; i < heatOffset.value; i++) {
    out.push({ date: '', v: 0, posts: 0, logins: 0, blank: true, today: false })
  }
  for (const d of ad.value?.range.items ?? []) {
    out.push({
      date: d.date, v: heatVal(d), posts: d.posts, logins: d.logins,
      blank: false, today: d.date === todayIso,
    })
  }
  return out
})
const heatRange = computed(() => {
  const items = ad.value?.range.items ?? []
  if (!items.length) return ''
  return `${items[0].date.slice(2).replace(/-/g, '/')} → ${items[items.length - 1].date.slice(2).replace(/-/g, '/')}`
})
function cellTip(c: HCell): string {
  if (!c.date) return ''
  const [, m, d] = c.date.split('-')
  return `${Number(m)}月${Number(d)}日 · 发文 ${c.posts} · 登录 ${c.logins}`
}

const kpis = computed(() => {
  const r = ad.value?.range
  if (!r) return []
  return [
    { k: '建站天数', v: ad.value?.siteDays == null ? '—' : String(ad.value.siteDays), u: '天' },
    { k: '累计活跃', v: String(r.active_days), u: '天' },
    { k: '当前连续', v: String(r.current_streak), u: '天' },
    { k: '最长连续', v: String(r.longest_streak), u: '天' },
    { k: '本年发文', v: String(r.year_posts), u: '篇' },
    { k: '本年净增字数', v: '—', u: '', tip: '写作流水（P4）接入后显示；不用存量字数冒充净增' },
  ]
})

// 月度发文：把逐日数据按自然月聚合（区间从月初开始，月份完整）
const monthBars = computed(() => {
  const map = new Map<string, number>()
  for (const d of ad.value?.range.items ?? []) {
    const k = d.date.slice(0, 7)
    map.set(k, (map.get(k) || 0) + d.posts)
  }
  const arr = [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]))
  const max = Math.max(1, ...arr.map(([, n]) => n))
  return arr.map(([month, posts]) => ({
    month, label: month.slice(5), posts,
    h: posts ? Math.max(8, Math.round((posts / max) * 100)) : 0,
  }))
})
const monthAria = computed(() =>
  '近 12 个月发文：' + monthBars.value.map((m) => `${m.month} ${m.posts} 篇`).join('，'),
)

const recentActive = computed(() =>
  (ad.value?.range.items ?? []).filter((d) => d.posts || d.logins).slice(-5).reverse(),
)
function dayLabel(iso: string): string {
  const [, m, d] = iso.split('-')
  return `${Number(m)}月${Number(d)}日`
}
const hasActivity = computed(() => {
  const r = ad.value?.range
  return !!r && r.total_posts + r.total_logins > 0
})
</script>

<template>
  <!-- 内联态 -->
  <template v-if="!isDetail">
    <div class="wt"><span class="ic"><Icon name="calendar" :size="12" /></span>每月活跃度
      <span class="hh-n" title="当月公开发文数"><i class="hn-dot hn-post"></i>{{ monthPosts }}</span>
      <span class="hh-n" title="当月本人登录次数"><i class="hn-dot hn-login"></i>{{ monthLogins }}</span>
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
            :class="[c.blank ? 'blank' : 'l' + lvl(c.v), { today: c.today }]">
            <template v-if="!c.blank">{{ c.num }}</template>
          </span>
        </template>
      </div>
    </div>
  </template>

  <!-- 详情态 -->
  <div v-else class="ad">
    <header class="ad-head">
      <div class="ad-head-txt">
        <h2>每月活跃度</h2>
        <p>活跃 = 当日有公开发文或本人登录；历史发文按最后修改日统计（近似），不是击键量。</p>
      </div>
      <button v-if="auth.isAuthor" class="ad-btn" type="button" title="重新获取" @click="reload">
        <Icon name="repeat" :size="12" /><span>刷新</span>
      </button>
    </header>

    <!-- 活跃度只对作者开放：明确告知，而不是画一张全空的热力图 -->
    <div v-if="!auth.isAuthor" class="ad-state">
      <p>仅作者可见</p>
      <span>活跃度包含本人登录与发文记录，不对访客公开。侧栏的当月概览仍会展示公开发文数。</span>
    </div>

    <div v-else-if="error" class="ad-state">
      <p>活跃度加载失败</p>
      <span>{{ error }}</span>
      <button class="ad-btn" type="button" @click="reload">重试</button>
    </div>

    <div v-else-if="loading && !ad" class="ad-grid" aria-busy="true" aria-label="加载中">
      <div v-for="i in 6" :key="i" class="ad-skel ad-kpi" />
      <div class="ad-skel ad-mod" />
      <div class="ad-skel ad-mod" />
    </div>

    <div v-else-if="ad && !hasActivity" class="ad-state">
      <p>近 12 个月还没有活跃记录</p>
      <span>公开发文或登录后会在这里留下格子；历史登录受会话保留期限制。</span>
    </div>

    <div v-else-if="ad" class="ad-grid">
      <!-- 模块①：KPI -->
      <section class="ad-kpi" aria-label="活跃度关键指标">
        <div v-for="k in kpis" :key="k.k" class="ad-cell" :title="k.tip || ''">
          <b>{{ k.v }}</b>
          <span>{{ k.k }}<i v-if="k.u">{{ k.u }}</i></span>
        </div>
      </section>

      <!-- 模块②：12 个月热力图（按周列排布，可切统计口径） -->
      <section class="ad-mod ad-wide" aria-label="近 12 个月活跃热力图">
        <div class="ad-mod-h">
          <h3>近 12 个月</h3>
          <div class="ad-seg">
            <button type="button" :class="{ on: heatMode === 'all' }" @click="heatMode = 'all'">综合</button>
            <button type="button" :class="{ on: heatMode === 'posts' }" @click="heatMode = 'posts'">发文</button>
            <button type="button" :class="{ on: heatMode === 'logins' }" @click="heatMode = 'logins'">登录</button>
          </div>
        </div>
        <div class="ad-heatwrap">
          <div class="ad-heat" role="img"
            :aria-label="`近 12 个月活跃热力图，累计活跃 ${ad.range.active_days} 天`">
            <span v-for="(c, i) in heatCells" :key="c.date || 'b' + i" class="ad-hc"
              :class="c.blank ? 'blank' : 'l' + heatLvl(c.v)" :title="cellTip(c)" />
          </div>
        </div>
        <div class="ad-heatfoot">
          <span>{{ heatRange }}</span>
          <span class="ad-legend">少<i class="ad-hc l0" /><i class="ad-hc l1" /><i class="ad-hc l2" /><i class="ad-hc l3" />多</span>
        </div>
      </section>

      <!-- 模块③：月度发文（与热力图同源，不引入第二套口径） -->
      <section class="ad-mod ad-month" role="img" :aria-label="monthAria">
        <div class="ad-mod-h"><h3>月度发文</h3><span>篇</span></div>
        <div class="ad-bars">
          <div v-for="m in monthBars" :key="m.month" class="ad-col" :title="`${m.month} · ${m.posts} 篇`">
            <div class="ad-bwrap" :style="{ '--h': m.h + '%' }">
              <b v-if="m.posts" class="ad-bv">{{ m.posts }}</b>
              <i :class="{ zero: !m.posts }" />
            </div>
            <em>{{ m.label }}</em>
          </div>
        </div>
      </section>

      <!-- 模块④：最近活跃日 -->
      <section class="ad-mod ad-recent" aria-label="最近活跃日">
        <div class="ad-mod-h"><h3>最近活跃</h3><span>发文 / 登录</span></div>
        <ul class="ad-days">
          <li v-for="d in recentActive" :key="d.date">
            <span class="ad-day">{{ dayLabel(d.date) }}</span>
            <span class="ad-num">{{ d.posts }} 篇</span>
            <span class="ad-num">{{ d.logins }} 次</span>
          </li>
        </ul>
        <p v-if="!recentActive.length" class="ad-none">暂无活跃记录</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
/* ---------- 内联态 ---------- */
.heat{display:flex;flex-direction:column;gap:6px}
.heat-head{display:flex;align-items:center;gap:2px;margin-top:2px}
.hh-label{font-size:11px;font-weight:700;color:var(--ink-2);flex:1;white-space:nowrap}
.hh-btn{width:20px;height:20px;display:grid;place-items:center;border-radius:6px;color:var(--ink-3);background:transparent;cursor:pointer;transition:all var(--dur-fast)}
.hh-btn:hover{background:rgba(30,32,50,.08);color:var(--ink)}
.hh-today{font-size:9.5px;color:var(--brand);padding:2px 7px;border-radius:6px;background:color-mix(in srgb,var(--brand) 12%,transparent);cursor:pointer;margin-left:2px}
.heat-cal{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;width:100%}
.hwl{height:16px;line-height:16px;font-size:9px;font-weight:700;color:var(--ink-3);text-align:center;white-space:nowrap}
.hcell{width:100%;aspect-ratio:1;min-height:20px;border-radius:6px;background:rgba(30,32,50,.06);display:grid;place-items:center;font-size:9px;font-weight:700;color:var(--ink-3);position:relative;transition:transform var(--dur-fast) var(--ease-out)}
.hcell:not(.blank):hover{transform:scale(1.06);z-index:2}
.hcell.blank{visibility:hidden}
.hcell.l1{background:color-mix(in srgb,var(--brand) 22%,transparent);color:#43439a}
.hcell.l2{background:color-mix(in srgb,var(--brand) 50%,transparent);color:#fff}
.hcell.l3{background:var(--brand);color:#fff}
.hcell.today{box-shadow:0 0 0 1.5px var(--brand);z-index:1}
html[data-fx=low] .hcell{transition:none}
html[data-fx=low] .hcell:not(.blank):hover{transform:none}
.hh-n{display:inline-flex;align-items:center;gap:4px;font-size:10px;font-weight:600;color:var(--ink-3);
  font-family:var(--mono);line-height:14px;padding:0 4px}
.hn-dot{width:6px;height:6px;border-radius:50%;flex:none}
.hn-post{background:var(--brand)}
.hn-login{background:var(--brand-3,#2F5D50)}

/* ---------- 详情态 ---------- */
.ad{display:flex;flex-direction:column;gap:12px;height:100%;min-height:0}
.ad-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding-bottom:10px;border-bottom:1px solid var(--line)}
.ad-head h2{margin:0;font-size:16px;font-weight:800;color:var(--ink);letter-spacing:.2px}
.ad-head p{margin:4px 0 0;font-size:11px;color:var(--ink-3);line-height:1.5}
.ad-btn{display:inline-flex;align-items:center;gap:5px;padding:6px 10px;border:1px solid var(--line);border-radius:8px;
  background:transparent;color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;flex:none;
  transition:color var(--dur-fast),border-color var(--dur-fast)}
.ad-btn:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 40%,var(--line))}

.ad-grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:12px;align-content:start;flex:1;min-height:0;
  grid-template-rows:auto auto minmax(180px,1fr)}
.ad-month{grid-row:3;grid-column:span 6;display:flex;flex-direction:column;min-height:0}
.ad-recent{grid-row:3;grid-column:span 6}
.ad-month .ad-bars{flex:1;height:auto;min-height:150px}
@container (max-width:559px){
  .ad-grid{grid-template-rows:none;grid-auto-rows:auto;align-content:start}
  .ad-month,.ad-recent{grid-row:auto;grid-column:span 12}
  .ad-month .ad-bars{flex:none;height:160px}
}
.ad-kpi,.ad-mod{grid-column:span 12}
.ad-kpi{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
@container (min-width:560px){
  .ad-kpi{grid-template-columns:repeat(3,minmax(0,1fr))}
  .ad-mod{grid-column:span 6}
}
@container (min-width:820px){
  .ad-kpi{grid-template-columns:repeat(6,minmax(0,1fr))}
}
.ad-cell{display:flex;flex-direction:column;gap:3px;padding:10px 12px;border-radius:10px;
  background:color-mix(in srgb,var(--ink) 4%,transparent);border:1px solid color-mix(in srgb,var(--ink) 5%,transparent)}
.ad-cell b{font-size:24px;line-height:1.1;font-weight:800;color:var(--ink);font-variant-numeric:tabular-nums}
.ad-cell span{font-size:11px;color:var(--ink-3)}
.ad-cell i{font-style:normal;margin-left:3px;font-size:10px}

.ad-mod{padding:12px;border-radius:12px;border:1px solid var(--line);background:color-mix(in srgb,var(--ink) 2%,transparent);min-width:0}
/* 热力图需要整行宽度（覆盖 @container 里的 span 6） */
.ad-wide{grid-column:span 12}
.ad-mod-h{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-bottom:10px}
.ad-mod-h h3{margin:0;font-size:11px;font-weight:800;color:var(--ink-3);letter-spacing:.5px;text-transform:uppercase}
.ad-mod-h span{font-size:10px;color:var(--ink-3)}
.ad-seg{display:inline-flex;gap:2px;padding:2px;border-radius:7px;background:color-mix(in srgb,var(--ink) 6%,transparent)}
.ad-seg button{border:0;background:transparent;color:var(--ink-3);font-size:10px;font-weight:700;padding:3px 8px;border-radius:5px;cursor:pointer}
.ad-seg button.on{background:var(--surface-4);color:var(--brand);box-shadow:0 1px 3px rgba(20,20,40,.12)}

/* 热力图：7 行 × N 列（列=周），列流排布；格子最小 9px，窄容器横向滚动而不是挤成线 */
.ad-heatwrap{overflow-x:auto;padding-bottom:2px}
.ad-heat{display:grid;grid-auto-flow:column;grid-template-rows:repeat(7,1fr);
  grid-auto-columns:minmax(9px,1fr);gap:3px;min-width:100%}
.ad-hc{aspect-ratio:1;min-height:9px;border-radius:2.5px;background:color-mix(in srgb,var(--ink) 6%,transparent)}
.ad-hc.blank{visibility:hidden}
.ad-hc.l1{background:color-mix(in srgb,var(--brand) 22%,transparent)}
.ad-hc.l2{background:color-mix(in srgb,var(--brand) 50%,transparent)}
.ad-hc.l3{background:var(--brand)}
.ad-hc.l0{background:color-mix(in srgb,var(--ink) 6%,transparent)}
.ad-heatfoot{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:8px;font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.ad-legend{display:inline-flex;align-items:center;gap:3px}
.ad-legend .ad-hc{width:9px;height:9px;min-height:0;aspect-ratio:auto}

/* 月度发文柱 */
.ad-bars{display:grid;grid-template-columns:repeat(12,1fr);gap:4px;align-items:stretch;height:160px;padding-top:14px}
.ad-col{display:grid;grid-template-rows:minmax(0,1fr) 18px;align-items:end;height:100%;min-width:0}
.ad-bwrap{position:relative;display:flex;align-items:flex-end;justify-content:center;height:100%;min-height:0}
.ad-bwrap i{display:block;width:100%;max-width:22px;height:var(--h);border-radius:4px 4px 2px 2px;background:var(--brand);transition:height var(--dur-mid) var(--ease-out)}
.ad-bwrap i.zero{height:2px!important;background:color-mix(in srgb,var(--ink) 10%,transparent)}
.ad-bv{position:absolute;left:50%;transform:translateX(-50%);bottom:calc(var(--h) + 3px);
  font-size:10.5px;font-weight:700;color:var(--ink-2);font-variant-numeric:tabular-nums}
.ad-col em{font-style:normal;font-size:10px;line-height:18px;text-align:center;color:var(--ink-3);
  font-variant-numeric:tabular-nums;white-space:nowrap}

.ad-days{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.ad-days li{display:grid;grid-template-columns:1fr auto auto;align-items:center;gap:10px;font-size:11.5px;
  padding:5px 2px;border-bottom:1px dashed var(--line)}
.ad-days li:last-child{border-bottom:0}
.ad-day{color:var(--ink-2)}
.ad-num{color:var(--ink-3);font-variant-numeric:tabular-nums}
.ad-none{margin:0;font-size:11px;color:var(--ink-3)}

.ad-state{display:flex;flex-direction:column;align-items:flex-start;gap:6px;padding:18px;border:1px dashed var(--line);border-radius:12px}
.ad-state p{margin:0;font-size:13px;font-weight:700;color:var(--ink-2)}
.ad-state span{font-size:11px;color:var(--ink-3);line-height:1.6}
.ad-skel{border-radius:10px;background:color-mix(in srgb,var(--ink) 5%,transparent);animation:ad-pulse 1.2s ease-in-out infinite}
.ad-skel.ad-kpi{height:62px}
.ad-skel.ad-mod{grid-column:span 12;height:170px}
@container (min-width:560px){.ad-skel.ad-mod{grid-column:span 6}}
@keyframes ad-pulse{0%,100%{opacity:.55}50%{opacity:1}}
@media (prefers-reduced-motion:reduce){.ad-skel{animation:none}.ad-col i{transition:none}}
</style>
