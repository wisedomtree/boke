<script setup lang="ts">
// 侧栏组件：访问统计（设计 §6.5 / §11.4）。
// 数据来自 /api/stats/public（访客）与 /stats/overview|trend|top-posts|sources|devices（作者），
// 不含任何前端计时器或假数据；后端离线时显示「—」/错误态，不用 0 冒充「没有访问」。
// P2 详情态：同一组件两个渲染分支。作者看 KPI + 30 日趋势 + 来源/设备 + 热门文章；
// 访客只保留四个总量 KPI，并明确提示明细为作者专属（不静默降级成半张空图）。
import { computed, nextTick, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useBlogStore } from '@/stores/blog'
import {
  statsApi, type StatsOverview, type StatsPublic, type TrendPoint,
  type TopPost, type SourceRow, type DeviceRow,
} from '@/api/stats'
import { useWidgetDetail } from '@/composables/useWidgetDetail'
import Icon from '@/components/Ui/Icon'
import type { WidgetItem } from '@/stores/ui'

const props = defineProps<{ wid: WidgetItem; mode?: 'inline' | 'detail' }>()
const ui = useUiStore()
const auth = useAuthStore()
const blog = useBlogStore()

const isDetail = computed(() => props.mode === 'detail')

// ---------- 内联态：访客概览 + 作者迷你趋势 ----------
const pvToday = ref(0)
const uvToday = ref(0)
const pvTotal = ref(0)
const siteDays = ref<number | null>(null)
const trend = ref<TrendPoint[]>([])

const sparkLine = computed(() => {
  const pts = trend.value
  if (pts.length < 2) return ''
  const w = 100, h = 26, pad = 2
  const max = Math.max(1, ...pts.map((p) => p.pv))
  const step = (w - pad * 2) / (pts.length - 1)
  return pts.map((p, i) =>
    `${i ? 'L' : 'M'}${(pad + i * step).toFixed(1)},${(h - pad - (p.pv / max) * (h - pad * 2)).toFixed(1)}`
  ).join(' ')
})
const sparkArea = computed(() => sparkLine.value ? `${sparkLine.value} L98,26 L2,26 Z` : '')

onMounted(async () => {
  if (isDetail.value) return   // 详情态走 useWidgetDetail，避免重复请求
  try {
    const r = await statsApi.public()
    pvToday.value = r.pv_today
    uvToday.value = r.uv_today
    pvTotal.value = r.pv_total
    siteDays.value = r.site_days
  } catch { /* 后端离线：保持默认值，建站天数显示「—」 */ }
  if (auth.isAuthor) {
    try { trend.value = (await statsApi.trend(7)).items || [] } catch { /* 无权/离线：不画趋势 */ }
  }
})

// ---------- 详情态取数 ----------
interface VisitDetail {
  overview: StatsOverview
  trend: TrendPoint[]
  top: TopPost[]
  sources: SourceRow[]
  devices: DeviceRow[]
}

// 单模块失败不拖垮整页：overview 是骨架，必须成功；其余用空数组兜底并在模块内提示
const { data: vd, loading: aLoading, error: aError, reload: aReload } = useWidgetDetail<VisitDetail>(
  'visit:detail',
  async (signal) => {
    const [o, t, tp, s, d] = await Promise.allSettled([
      statsApi.overview({ signal }),
      statsApi.trend(30, { signal }),
      statsApi.topPosts(10, { signal }),
      statsApi.sources(10, { signal }),
      statsApi.devices({ signal }),
    ])
    if (o.status === 'rejected') throw o.reason
    const pick = <T,>(r: PromiseSettledResult<T>, fallback: T): T =>
      r.status === 'fulfilled' ? r.value : fallback
    return {
      overview: o.value,
      trend: pick(t, { days: 30, items: [] }).items,
      top: pick(tp, { items: [] }).items,
      sources: pick(s, { items: [] }).items,
      devices: pick(d, { items: [] }).items,
    }
  },
  { enabled: computed(() => isDetail.value && auth.isAuthor) },
)

const { data: vp, loading: pLoading, error: pError, reload: pReload } = useWidgetDetail<StatsPublic>(
  'visit:public',
  (signal) => statsApi.public({ signal }),
  { enabled: computed(() => isDetail.value && !auth.isAuthor) },
)

const loading = computed(() => (auth.isAuthor ? aLoading.value : pLoading.value))
const errorMsg = computed(() => (auth.isAuthor ? aError.value : pError.value))
const hasData = computed(() => (auth.isAuthor ? !!vd.value : !!vp.value))
function refresh(): void { auth.isAuthor ? aReload() : pReload() }

const overview = computed(() => vd.value?.overview ?? null)
const siteDaysDetail = computed(() => {
  if (auth.isAuthor) return overview.value?.site_days ?? null
  return vp.value?.site_days ?? null
})

const fmt = (n: number): string => n.toLocaleString('zh-CN')
const kpis = computed(() => {
  if (auth.isAuthor) {
    const o = overview.value
    if (!o) return []
    return [
      { k: '今日浏览', v: fmt(o.pv_today), u: '' },
      { k: '今日访客', v: fmt(o.uv_today), u: '' },
      { k: '近 7 日浏览', v: fmt(o.pv_7d), u: '' },
      { k: '近 30 日访客', v: fmt(o.uv_30d), u: '' },
      { k: '全站浏览', v: fmt(o.pv_total), u: '' },
      { k: '建站天数', v: String(o.site_days), u: '天' },
    ]
  }
  const p = vp.value
  if (!p) return []
  return [
    { k: '今日浏览', v: fmt(p.pv_today), u: '' },
    { k: '今日访客', v: fmt(p.uv_today), u: '' },
    { k: '全站浏览', v: fmt(p.pv_total), u: '' },
    { k: '建站天数', v: String(p.site_days), u: '天' },
  ]
})

// ---- 趋势图（自绘 SVG，无依赖）：PV 面积 + UV 折线，同一纵轴但数值量级不同，故用两条线各自如实映射 ----
const span = ref<7 | 30>(30)
const series = computed(() => (vd.value?.trend ?? []).slice(-span.value))
const chart = computed(() => {
  const pts = series.value
  if (pts.length < 2) return null
  const W = 600, H = 200, padX = 10, padY = 12
  const max = Math.max(1, ...pts.map((p) => Math.max(p.pv, p.uv)))
  const x = (i: number): number => padX + (i * (W - padX * 2)) / (pts.length - 1)
  const y = (v: number): number => H - padY - (v / max) * (H - padY * 2)
  const path = (get: (p: TrendPoint) => number): string =>
    pts.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(get(p)).toFixed(1)}`).join(' ')
  const line = path((p) => p.pv)
  return {
    pv: line,
    uv: path((p) => p.uv),
    area: `${line} L${x(pts.length - 1).toFixed(1)},${H - padY} L${padX},${H - padY} Z`,
    max,
    from: pts[0].date,
    to: pts[pts.length - 1].date,
    mid: pts[Math.floor((pts.length - 1) / 2)].date,
    totalPv: pts.reduce((n, p) => n + p.pv, 0),
  }
})
const chartAria = computed(() => {
  const c = chart.value
  return c ? `${c.from} 至 ${c.to}：PV 与 UV 趋势，区间浏览合计 ${c.totalPv}` : '暂无访问趋势'
})

const maxSrc = computed(() => Math.max(1, ...(vd.value?.sources ?? []).map((r) => r.views)))
const deviceLabel: Record<string, string> = { desktop: '桌面', mobile: '手机', tablet: '平板', bot: '爬虫', unknown: '其他' }
const deviceRows = computed(() => {
  const rows = vd.value?.devices ?? []
  const total = rows.reduce((n, r) => n + r.views, 0) || 1
  return rows.map((r) => ({
    k: deviceLabel[r.device] || r.device,
    views: r.views,
    pct: Math.round((r.views / total) * 100),
  }))
})

const uptimeText = computed(() => {
  const s = overview.value?.uptime_seconds
  if (s == null) return '—'
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60)
  if (d) return `${d} 天 ${h} 小时`
  if (h) return `${h} 小时 ${m} 分`
  return `${m} 分钟`
})

// 热门文章：先关弹窗再打开文章（WidgetStage 会因页面切换自动关闭，顺序颠倒会残留）
async function openPost(id: string): Promise<void> {
  if (!id) return
  ui.closeWidgetPopup()
  await nextTick()
  await blog.openPost(id)
}
</script>

<template>
  <!-- 内联态 -->
  <template v-if="!isDetail">
    <div class="wt"><span class="ic"><Icon name="chart" :size="12" /></span>访问统计
      <button class="wt-exp" type="button" title="放大" aria-label="放大访问统计面板"
        @click="ui.openWidgetPopup('visit')"><Icon name="expand" :size="11" /></button>
    </div>
    <div class="vis-grid">
      <div class="vis-cell"><b>{{ pvToday }}</b><span>今日浏览</span></div>
      <div class="vis-cell"><b>{{ uvToday }}</b><span>今日访客</span></div>
      <div class="vis-cell"><b>{{ pvTotal }}</b><span>全站浏览</span></div>
    </div>
    <div v-if="sparkLine" class="vis-spark">
      <div class="vis-rt">近 7 天浏览</div>
      <svg viewBox="0 0 100 26" preserveAspectRatio="none" aria-hidden="true">
        <path class="sp-area" :d="sparkArea" />
        <path class="sp-line" :d="sparkLine" />
      </svg>
    </div>
    <div class="vis-recent">
      <div class="vis-rt">建站</div>
      <div class="vis-row"><span class="dot"></span>
        <span v-if="siteDays !== null">已记录 <b class="mono">{{ siteDays }}</b> 天</span>
        <span v-else class="mono">—</span>
      </div>
    </div>
  </template>

  <!-- 详情态 -->
  <div v-else class="vd">
    <header class="vd-head">
      <div class="vd-head-txt">
        <h2>访问统计</h2>
        <p>浏览按页面访问计；访客按去重身份计（不含爬虫）。趋势与来源为作者专属。</p>
      </div>
      <button class="vd-btn" type="button" title="重新获取" @click="refresh">
        <Icon name="repeat" :size="12" /><span>刷新</span>
      </button>
    </header>

    <div v-if="errorMsg" class="vd-state">
      <p>访问数据加载失败</p>
      <span>{{ errorMsg }}</span>
      <button class="vd-btn" type="button" @click="refresh">重试</button>
    </div>

    <div v-else-if="loading && !hasData" class="vd-grid" aria-busy="true" aria-label="加载中">
      <div v-for="i in 6" :key="i" class="vd-skel vd-kpi" />
      <div class="vd-skel vd-mod" />
      <div class="vd-skel vd-mod" />
    </div>

    <div v-else-if="hasData" class="vd-grid" :class="{ author: auth.isAuthor }">
      <!-- 模块①：KPI（作者 6 格 / 访客 4 格） -->
      <section class="vd-kpi" aria-label="访问关键指标">
        <div v-for="k in kpis" :key="k.k" class="vd-cell">
          <b>{{ k.v }}</b>
          <span>{{ k.k }}<i v-if="k.u">{{ k.u }}</i></span>
        </div>
      </section>

      <!-- 访客：只到这里，明确说明明细归属，不画半张空图 -->
      <section v-if="!auth.isAuthor" class="vd-note">
        <p>访客仅显示总量</p>
        <span>趋势、来源、设备与热门文章只对作者开放。建站天数从最早一篇公开文章算起，不是本次运行时长。</span>
      </section>

      <!-- 作者：趋势 + 来源/设备 + 热门文章 -->
      <template v-else>
        <section class="vd-mod vd-trend" role="img" :aria-label="chartAria">
          <div class="vd-mod-h">
            <h3>访问趋势</h3>
            <div class="vd-seg">
              <button type="button" :class="{ on: span === 7 }" @click="span = 7">7 天</button>
              <button type="button" :class="{ on: span === 30 }" @click="span = 30">30 天</button>
            </div>
          </div>
          <div v-if="chart" class="vd-chart">
            <svg viewBox="0 0 600 200" preserveAspectRatio="none" aria-hidden="true">
              <path class="vd-area" :d="chart.area" />
              <path class="vd-pv" :d="chart.pv" />
              <path class="vd-uv" :d="chart.uv" />
            </svg>
            <div class="vd-xaxis">
              <span>{{ chart.from.slice(5) }}</span>
              <span>{{ chart.mid.slice(5) }}</span>
              <span>{{ chart.to.slice(5) }}</span>
            </div>
            <div class="vd-legend">
              <span><i class="lg-pv" />浏览 {{ fmt(chart.totalPv) }}（区间）</span>
              <span><i class="lg-uv" />访客（去重）</span>
              <span class="vd-range">峰值 {{ chart.max }}</span>
            </div>
          </div>
          <p v-else class="vd-none">所选区间还没有访问记录</p>
        </section>

        <section class="vd-mod vd-src" aria-label="来源与设备">
          <div class="vd-mod-h"><h3>来源 Top 10</h3><span>访问</span></div>
          <ul v-if="vd?.sources.length" class="vd-rows">
            <li v-for="r in vd.sources" :key="r.host">
              <span class="vd-name">{{ r.host || '直接访问' }}</span>
              <span class="vd-track"><i :style="{ width: Math.round((r.views / maxSrc) * 100) + '%' }" /></span>
              <span class="vd-val">{{ fmt(r.views) }}</span>
            </li>
          </ul>
          <p v-else class="vd-none">还没有来源数据（外链访问或站内直达）</p>
          <div class="vd-dev">
            <div class="vd-dev-h">设备分布</div>
            <span v-for="d in deviceRows" :key="d.k" class="vd-chip">{{ d.k }} {{ d.pct }}%</span>
          </div>
        </section>

        <section class="vd-mod vd-wide" aria-label="热门文章">
          <div class="vd-mod-h"><h3>热门文章</h3><span>浏览</span></div>
          <ol v-if="vd?.top.length" class="vd-top">
            <li v-for="(p, i) in vd.top" :key="p.post_id">
              <span class="vd-rank">{{ i + 1 }}</span>
              <button type="button" class="vd-link" :title="p.title" @click="openPost(p.post_id)">{{ p.title }}</button>
              <span class="vd-val">{{ fmt(p.views) }}</span>
            </li>
          </ol>
          <p v-else class="vd-none">还没有文章访问记录</p>
        </section>

        <p class="vd-foot">
          建站 {{ siteDaysDetail ?? '—' }} 天（按最早公开文章） · 服务已运行 {{ uptimeText }}（重启归零）
        </p>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* ---------- 内联态 ---------- */
.vis-grid{display:flex;gap:6px}
.vis-cell{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;padding:9px 2px;border-radius:10px;background:rgba(30,32,50,.04)}
.vis-cell b{font-size:14px;font-weight:800;color:var(--brand)}
.vis-cell span{font-size:9.5px;color:var(--ink-3)}
.vis-recent{margin-top:10px;border-top:1px dashed var(--line);padding-top:8px}
.vis-spark{margin-top:10px;border-top:1px dashed var(--line);padding-top:8px}
.vis-spark svg{display:block;width:100%;height:26px;overflow:visible}
.sp-line{fill:none;stroke:var(--brand);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.sp-area{fill:color-mix(in srgb,var(--brand) 13%,transparent);stroke:none}
.vis-rt{font-size:10px;font-weight:800;color:var(--ink-3);letter-spacing:.4px;margin-bottom:6px}
.vis-row{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--ink-2);padding:3px 2px}
.vis-row .dot{width:5px;height:5px;border-radius:50%;background:var(--mint);flex-shrink:0}
.vis-row .mono{font-family:var(--mono);font-variant-numeric:tabular-nums}

/* ---------- 详情态 ---------- */
.vd{display:flex;flex-direction:column;gap:12px;height:100%;min-height:0}
.vd-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding-bottom:10px;border-bottom:1px solid var(--line)}
.vd-head h2{margin:0;font-size:16px;font-weight:800;color:var(--ink);letter-spacing:.2px}
.vd-head p{margin:4px 0 0;font-size:11px;color:var(--ink-3);line-height:1.5}
.vd-btn{display:inline-flex;align-items:center;gap:5px;padding:6px 10px;border:1px solid var(--line);border-radius:8px;
  background:transparent;color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;flex:none;
  transition:color var(--dur-fast),border-color var(--dur-fast)}
.vd-btn:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 40%,var(--line))}

.vd-grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:12px;align-content:start;flex:1;min-height:0}
/* 作者视图：趋势/来源同一行吸收余高，热门文章与页脚固定在下方（§11.10） */
.vd-grid.author{align-content:stretch;grid-template-rows:auto minmax(220px,1fr) auto auto}
.vd-grid.author .vd-trend{grid-row:2;grid-column:span 6;display:flex;flex-direction:column;min-height:0}
.vd-grid.author .vd-src{grid-row:2;grid-column:span 6}
.vd-grid.author .vd-wide{grid-row:3}
.vd-grid.author .vd-foot{grid-row:4}
.vd-grid.author .vd-trend .vd-chart{display:flex;flex-direction:column;flex:1;min-height:0}
.vd-grid.author .vd-trend .vd-chart svg{flex:1;height:auto;min-height:160px}
.vd-kpi,.vd-mod,.vd-note,.vd-foot{grid-column:span 12}
.vd-kpi{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
@container (min-width:560px){
  .vd-kpi{grid-template-columns:repeat(3,minmax(0,1fr))}
  .vd-mod{grid-column:span 6}
}
@container (min-width:820px){
  .vd-kpi{grid-template-columns:repeat(6,minmax(0,1fr))}
}
/* 窄容器：作者视图恢复单列，避免显式行与 span 12 冲突 */
@container (max-width:559px){
  .vd-grid.author{grid-template-rows:none;grid-auto-rows:auto;align-content:start}
  .vd-grid.author .vd-trend,.vd-grid.author .vd-src,
  .vd-grid.author .vd-wide,.vd-grid.author .vd-foot{grid-row:auto;grid-column:span 12}
}
.vd-cell{display:flex;flex-direction:column;gap:3px;padding:10px 12px;border-radius:10px;
  background:color-mix(in srgb,var(--ink) 4%,transparent);border:1px solid color-mix(in srgb,var(--ink) 5%,transparent)}
.vd-cell b{font-size:24px;line-height:1.1;font-weight:800;color:var(--ink);font-variant-numeric:tabular-nums}
.vd-cell span{font-size:11px;color:var(--ink-3)}
.vd-cell i{font-style:normal;margin-left:3px;font-size:10px}

.vd-mod{padding:12px;border-radius:12px;border:1px solid var(--line);background:color-mix(in srgb,var(--ink) 2%,transparent);min-width:0}
/* 热门文章整行（覆盖 @container 里的 span 6） */
.vd-wide{grid-column:span 12}
.vd-mod-h{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-bottom:10px}
.vd-mod-h h3{margin:0;font-size:11px;font-weight:800;color:var(--ink-3);letter-spacing:.5px;text-transform:uppercase}
.vd-mod-h span{font-size:10px;color:var(--ink-3)}

/* 趋势图：viewBox 600×200 横向拉伸；线宽用 non-scaling-stroke 防变形 */
.vd-chart svg{display:block;width:100%;height:200px;overflow:visible}
.vd-xaxis{display:flex;justify-content:space-between;margin-top:2px;font-size:10px;color:var(--ink-3);
  font-variant-numeric:tabular-nums}
.vd-pv{fill:none;stroke:var(--brand);stroke-width:1.8;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.vd-uv{fill:none;stroke:var(--brand-3,#2BD1B8);stroke-width:1.4;stroke-dasharray:4 3;vector-effect:non-scaling-stroke;stroke-linejoin:round}
.vd-area{fill:color-mix(in srgb,var(--brand) 12%,transparent);stroke:none}
.vd-legend{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:6px;font-size:10px;color:var(--ink-3)}
.vd-legend i{display:inline-block;width:10px;height:2px;border-radius:2px;margin-right:4px;vertical-align:middle}
.lg-pv{background:var(--brand)}
.lg-uv{background:var(--brand-3,#2BD1B8)}
.vd-range{margin-left:auto;font-variant-numeric:tabular-nums}
.vd-seg{display:inline-flex;gap:2px;padding:2px;border-radius:7px;background:color-mix(in srgb,var(--ink) 6%,transparent)}
.vd-seg button{border:0;background:transparent;color:var(--ink-3);font-size:10px;font-weight:700;padding:3px 8px;border-radius:5px;cursor:pointer}
.vd-seg button.on{background:var(--surface-4);color:var(--brand);box-shadow:0 1px 3px rgba(20,20,40,.12)}

.vd-rows{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
.vd-rows li{display:grid;grid-template-columns:minmax(60px,96px) 1fr auto;align-items:center;gap:8px;font-size:11.5px}
.vd-name{color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vd-track{height:7px;border-radius:4px;background:color-mix(in srgb,var(--ink) 7%,transparent);overflow:hidden}
.vd-track i{display:block;height:100%;border-radius:4px;background:color-mix(in srgb,var(--brand) 78%,transparent)}
.vd-val{color:var(--ink-3);font-variant-numeric:tabular-nums;white-space:nowrap}
.vd-dev{margin-top:10px;padding-top:8px;border-top:1px dashed var(--line);display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.vd-dev-h{font-size:10px;font-weight:800;color:var(--ink-3);letter-spacing:.4px;margin-right:2px}
.vd-chip{font-size:10px;color:var(--ink-2);padding:2px 7px;border-radius:6px;background:color-mix(in srgb,var(--ink) 5%,transparent)}

.vd-top{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:2px}
.vd-top li{display:grid;grid-template-columns:20px 1fr auto;align-items:center;gap:8px;padding:4px 0;font-size:11.5px}
.vd-rank{font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums;text-align:center}
.vd-link{border:0;background:transparent;padding:0;text-align:left;color:var(--ink-2);font-size:11.5px;cursor:pointer;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vd-link:hover{color:var(--brand);text-decoration:underline;text-underline-offset:2px}
.vd-none{margin:0;font-size:11px;color:var(--ink-3)}
.vd-note{padding:14px 16px;border:1px dashed var(--line);border-radius:12px}
.vd-note p{margin:0 0 4px;font-size:12px;font-weight:700;color:var(--ink-2)}
.vd-note span{font-size:11px;color:var(--ink-3);line-height:1.6}
.vd-foot{grid-column:span 12;margin:0;padding-top:2px;font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums}

.vd-state{display:flex;flex-direction:column;align-items:flex-start;gap:6px;padding:18px;border:1px dashed var(--line);border-radius:12px}
.vd-state p{margin:0;font-size:13px;font-weight:700;color:var(--ink-2)}
.vd-state span{font-size:11px;color:var(--ink-3)}
.vd-skel{border-radius:10px;background:color-mix(in srgb,var(--ink) 5%,transparent);animation:vd-pulse 1.2s ease-in-out infinite}
.vd-skel.vd-kpi{height:62px}
.vd-skel.vd-mod{grid-column:span 12;height:170px}
@container (min-width:560px){.vd-skel.vd-mod{grid-column:span 6}}
@keyframes vd-pulse{0%,100%{opacity:.55}50%{opacity:1}}
@media (prefers-reduced-motion:reduce){.vd-skel{animation:none}}
</style>
