<script setup lang="ts">
// 访问看板（设计 §6）：作者专属的访问数据总览。
// 数据全部来自 /stats/* 聚合接口；图表用自绘 SVG（不引第三方图表库，保持零新增依赖）。
// 隐私口径见后端 stats_service：仅 ip_hash 与粗粒度设备，此处只呈现聚合结果。
import { computed, onMounted, ref } from 'vue'
import { statsApi, type DeviceRow, type SourceRow, type StatsOverview, type TopPost, type TrendPoint } from '@/api/stats'
import { ApiError } from '@/api/client'
import Icon from '@/components/Ui/Icon'

const loading = ref(true)
const err = ref('')
const days = ref(30)

const ov = ref<StatsOverview | null>(null)
const trend = ref<TrendPoint[]>([])
const topPosts = ref<TopPost[]>([])
const sources = ref<SourceRow[]>([])
const devices = ref<DeviceRow[]>([])

const RANGES = [7, 30, 90]

function msgOf(e: unknown) {
  return e instanceof ApiError ? e.message : '网络异常，请稍后再试'
}
const fmtNum = (v: number | undefined) => (v ?? 0).toLocaleString('en-US')
// 日期 "YYYY-MM-DD" → "MM-DD"
function md(s: string) {
  return s.length >= 10 ? s.slice(5) : s
}
const deviceLabel: Record<string, string> = {
  desktop: '桌面端', mobile: '手机', tablet: '平板', bot: '爬虫', unknown: '未知',
}

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [o, t, tp, sc, dv] = await Promise.all([
      statsApi.overview(),
      statsApi.trend(days.value),
      statsApi.topPosts(8),
      statsApi.sources(8),
      statsApi.devices(),
    ])
    ov.value = o
    trend.value = t.items
    topPosts.value = tp.items
    sources.value = sc.items
    devices.value = dv.items
  } catch (e) {
    err.value = msgOf(e)
  } finally {
    loading.value = false
  }
}
async function setRange(d: number) {
  if (days.value === d) return
  days.value = d
  try { trend.value = (await statsApi.trend(d)).items } catch { /* 保留旧曲线 */ }
}

onMounted(load)

// ---- 概览卡 ----
const cards = computed(() => {
  const o = ov.value
  if (!o) return []
  return [
    { t: '今日浏览', v: fmtNum(o.pv_today), s: `访客 ${fmtNum(o.uv_today)}` },
    { t: '近 7 日浏览', v: fmtNum(o.pv_7d), s: `访客 ${fmtNum(o.uv_7d)}` },
    { t: '近 30 日浏览', v: fmtNum(o.pv_30d), s: `访客 ${fmtNum(o.uv_30d)}` },
    { t: '累计浏览', v: fmtNum(o.pv_total), s: '去爬虫口径' },
    { t: '点赞总数', v: fmtNum(o.likes), s: '含访客' },
    { t: '已发布评论', v: fmtNum(o.comments), s: o.pending_comments ? `${o.pending_comments} 条待审` : '无待审', hot: o.pending_comments > 0 },
  ]
})

// ---- 趋势图几何（自绘 SVG）----
const W = 720
const H = 260
const PAD = { l: 40, r: 16, t: 18, b: 28 }
const plotW = W - PAD.l - PAD.r
const plotH = H - PAD.t - PAD.b

// 取「好看」的纵轴上限：向上取整到 1/2/5×10^n
function niceCeil(n: number): number {
  if (n <= 5) return 5
  const mag = 10 ** Math.floor(Math.log10(n))
  const norm = n / mag
  const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10
  return step * mag
}
const maxV = computed(() => niceCeil(Math.max(1, ...trend.value.map((p) => Math.max(p.pv, p.uv)))))
const x = (i: number) => {
  const n = trend.value.length
  return PAD.l + (n <= 1 ? plotW / 2 : (i / (n - 1)) * plotW)
}
const y = (v: number) => PAD.t + plotH - (v / maxV.value) * plotH
const pvLine = computed(() => trend.value.map((p, i) => `${x(i).toFixed(1)},${y(p.pv).toFixed(1)}`).join(' '))
const uvLine = computed(() => trend.value.map((p, i) => `${x(i).toFixed(1)},${y(p.uv).toFixed(1)}`).join(' '))
const pvArea = computed(() => {
  const n = trend.value.length
  if (!n) return ''
  const base = PAD.t + plotH
  return `M ${x(0).toFixed(1)},${base} ` + trend.value.map((p, i) => `L ${x(i).toFixed(1)},${y(p.pv).toFixed(1)}`).join(' ') + ` L ${x(n - 1).toFixed(1)},${base} Z`
})
// 纵轴刻度（5 档）
const gridRows = computed(() =>
  Array.from({ length: 5 }, (_, k) => {
    const v = (maxV.value * k) / 4
    return { y: y(v), label: String(Math.round(v)) }
  }))
// 横轴标签：均匀取样，保证末点一定标注
const xLabels = computed(() => {
  const n = trend.value.length
  if (!n) return []
  const step = Math.max(1, Math.ceil(n / 6))
  const out: { x: number; t: string }[] = []
  for (let i = 0; i < n; i += step) out.push({ x: x(i), t: md(trend.value[i].date) })
  const last = n - 1
  if (out[out.length - 1]?.x !== x(last)) out.push({ x: x(last), t: md(trend.value[last].date) })
  return out
})
const hasTrend = computed(() => trend.value.some((p) => p.pv > 0 || p.uv > 0))

// ---- 设备分布 ----
const deviceTotal = computed(() => devices.value.reduce((s, d) => s + d.views, 0))
const deviceRows = computed(() =>
  devices.value.map((d) => ({
    label: deviceLabel[d.device] || d.device,
    views: d.views,
    pct: deviceTotal.value ? Math.round((d.views / deviceTotal.value) * 100) : 0,
  })))

// ---- 列表条（热门文章 / 来源）----
const postMax = computed(() => Math.max(1, ...topPosts.value.map((p) => p.views)))
const sourceMax = computed(() => Math.max(1, ...sources.value.map((s) => s.views)))
</script>

<template>
  <div class="dash">
    <div class="sp-title">访问看板</div>
    <div class="sp-desc">全站访问趋势、来源与热门内容。埋点匿名聚合，仅存 ip 哈希与粗粒度设备，不含原始 IP 与完整 UA。</div>

    <div class="dash-top">
      <button class="btn btn-ghost" :disabled="loading" @click="load">
        <Icon name="redo" :size="14" />{{ loading ? '加载中…' : '刷新' }}
      </button>
    </div>

    <div v-if="err" class="dash-err">{{ err }}</div>

    <div v-else-if="loading && !ov" class="set-hint">加载中…</div>

    <template v-else-if="ov">
      <div v-if="!ov.analytics_enabled" class="dash-note">
        <Icon name="eye" :size="14" />访问统计当前为关闭状态，以下数据为历史累计。可在「基础设施」中开启。
      </div>

      <!-- 概览 -->
      <div class="dash-grid">
        <div v-for="c in cards" :key="c.t" class="dash-cell">
          <span class="dc-label">{{ c.t }}</span>
          <span class="dc-value" :class="{ hot: c.hot }">{{ c.v }}</span>
          <span class="dc-sub">{{ c.s }}</span>
        </div>
      </div>

      <!-- 趋势 -->
      <div class="sp-block wide">
        <div class="db-head">
          <div class="spb-t">访问趋势</div>
          <div class="db-seg">
            <button v-for="d in RANGES" :key="d" class="db-seg-btn" :class="{ on: days === d }" @click="setRange(d)">{{ d }} 天</button>
          </div>
        </div>
        <div class="db-legend">
          <span class="lg"><i class="dot pv"></i>浏览 PV</span>
          <span class="lg"><i class="dot uv"></i>访客 UV</span>
        </div>
        <div v-if="!hasTrend" class="set-hint">该区间暂无访问数据。</div>
        <svg v-else class="db-chart" :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="访问趋势折线图">
          <defs>
            <linearGradient id="pvFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="var(--brand)" stop-opacity="0.22" />
              <stop offset="100%" stop-color="var(--brand)" stop-opacity="0" />
            </linearGradient>
          </defs>
          <!-- 网格与纵轴刻度 -->
          <g>
            <line v-for="g in gridRows" :key="g.label + g.y" :x1="PAD.l" :x2="W - PAD.r" :y1="g.y" :y2="g.y" class="grid" />
            <text v-for="g in gridRows" :key="'t' + g.y" :x="PAD.l - 8" :y="g.y + 3.5" class="axis-y">{{ g.label }}</text>
          </g>
          <!-- PV 面积 + 折线 -->
          <path :d="pvArea" fill="url(#pvFill)" />
          <polyline :points="pvLine" class="ln pv" />
          <polyline :points="uvLine" class="ln uv" />
          <!-- 横轴标签 -->
          <text v-for="l in xLabels" :key="l.t + l.x" :x="l.x" :y="H - 8" class="axis-x">{{ l.t }}</text>
        </svg>
      </div>

      <!-- 热门文章 + 来源 -->
      <div class="db-cols">
        <div class="sp-block wide">
          <div class="spb-t">热门文章</div>
          <div v-if="!topPosts.length" class="set-hint">暂无数据。</div>
          <ul v-else class="db-list">
            <li v-for="p in topPosts" :key="p.post_id" class="db-li">
              <span class="db-li-t" :title="p.title">{{ p.title }}</span>
              <span class="db-bar"><i :style="{ width: (p.views / postMax) * 100 + '%' }"></i></span>
              <span class="db-li-v">{{ fmtNum(p.views) }}</span>
            </li>
          </ul>
        </div>

        <div class="sp-block wide">
          <div class="spb-t">流量来源</div>
          <div v-if="!sources.length" class="set-hint">暂无外部来源（多为直接访问）。</div>
          <ul v-else class="db-list">
            <li v-for="s in sources" :key="s.host" class="db-li">
              <span class="db-li-t" :title="s.host">{{ s.host }}</span>
              <span class="db-bar alt"><i :style="{ width: (s.views / sourceMax) * 100 + '%' }"></i></span>
              <span class="db-li-v">{{ fmtNum(s.views) }}</span>
            </li>
          </ul>
        </div>
      </div>

      <!-- 设备分布 -->
      <div class="sp-block wide">
        <div class="spb-t">设备分布</div>
        <div v-if="!deviceRows.length" class="set-hint">暂无数据。</div>
        <div v-else class="db-devices">
          <div v-for="d in deviceRows" :key="d.label" class="db-dev">
            <span class="db-dev-l">{{ d.label }}</span>
            <span class="db-bar alt"><i :style="{ width: d.pct + '%' }"></i></span>
            <span class="db-dev-v">{{ fmtNum(d.views) }} · {{ d.pct }}%</span>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.dash-top{display:flex;justify-content:flex-end;margin-bottom:14px}
.dash-err{font-size:13px;color:#FF375F;background:rgba(255,55,95,.08);padding:10px 12px;border-radius:10px}
.dash-note{display:flex;align-items:center;gap:7px;font-size:12.5px;color:var(--ink-2);background:rgba(255,159,10,.1);
  border:1px solid rgba(255,159,10,.28);padding:9px 12px;border-radius:10px;margin-bottom:16px}

/* 概览卡 */
.dash-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(132px,1fr));gap:10px;margin-bottom:24px}
.dash-cell{background:var(--surface-3);border:1px solid var(--line);border-radius:12px;padding:11px 13px;display:flex;flex-direction:column;gap:3px}
.dc-label{font-size:11px;color:var(--ink-3)}
.dc-value{font-size:20px;font-weight:800;color:var(--ink);letter-spacing:-.4px;font-variant-numeric:tabular-nums}
.dc-value.hot{color:#e33555}
.dc-sub{font-size:11px;color:var(--ink-3)}

/* 看板区块放开 sp-block 的 560px 上限 */
.dash :deep(.sp-block.wide){max-width:none}

.db-head{display:flex;align-items:center;justify-content:space-between;gap:10px}
.db-seg{display:inline-flex;padding:3px;border-radius:10px;background:rgba(30,32,50,.06);border:1px solid rgba(30,32,50,.06)}
.db-seg-btn{padding:5px 11px;border-radius:8px;border:1px solid transparent;background:transparent;font-size:11.5px;font-weight:700;
  color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.db-seg-btn:hover{color:var(--ink)}
.db-seg-btn.on{background:var(--surface-3);color:var(--brand);border-color:color-mix(in srgb,var(--brand) 16%,transparent);box-shadow:0 2px 8px -3px rgba(31,35,60,.25)}
.db-legend{display:flex;gap:16px;margin:2px 0 4px}
.lg{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;color:var(--ink-3)}
.dot{width:9px;height:9px;border-radius:3px}
.dot.pv{background:var(--brand)}
.dot.uv{background:var(--mint)}

/* 保留 viewBox 等比缩放：宽度撑满、高度按比例（避免 none 拉伸导致轴文字变形） */
.db-chart{width:100%;height:auto;display:block}
.grid{stroke:var(--line);stroke-width:1;stroke-dasharray:3 5}
.axis-y{fill:var(--ink-3);font-size:11px;text-anchor:end;font-variant-numeric:tabular-nums}
.axis-x{fill:var(--ink-3);font-size:11px;text-anchor:middle;font-variant-numeric:tabular-nums}
.ln{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.ln.pv{stroke:var(--brand)}
.ln.uv{stroke:var(--mint)}

/* 列表条 */
.db-cols{display:grid;grid-template-columns:1fr 1fr;gap:24px}
@media (max-width:760px){.db-cols{grid-template-columns:1fr}}
.db-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.db-li{display:flex;align-items:center;gap:10px}
.db-li-t{flex:0 0 34%;min-width:0;font-size:12px;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.db-bar{flex:1;height:7px;border-radius:99px;background:rgba(30,32,50,.07);overflow:hidden}
.db-bar>i{display:block;height:100%;border-radius:99px;background:var(--brand);transition:width var(--dur-mid) var(--ease-out)}
.db-bar.alt>i{background:var(--mint)}
.db-li-v{flex:0 0 auto;font-size:11.5px;font-weight:700;color:var(--ink-2);font-variant-numeric:tabular-nums;min-width:36px;text-align:right}

.db-devices{display:flex;flex-direction:column;gap:9px}
.db-dev{display:flex;align-items:center;gap:10px}
.db-dev-l{flex:0 0 64px;font-size:12px;color:var(--ink-2)}
.db-dev-v{flex:0 0 auto;font-size:11.5px;color:var(--ink-3);font-variant-numeric:tabular-nums;min-width:92px;text-align:right}
</style>