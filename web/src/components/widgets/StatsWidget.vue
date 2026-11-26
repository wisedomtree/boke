<script setup lang="ts">
// 侧栏组件：文章统计（第29轮 n3 从 WidgetBox 拆分）。
// 数据来自 /api/blog/stats：文章数、总字数、分类数全部为后端真实口径
// （markdown_util.word_count），前端不做任何估算与兜底——拿不到数据就显示「—」。
// P1 详情态试点（设计 §11.2.2 / §11.4）：同一组件两个渲染分支，
// 内联 = 三格摘要；详情 = KPI 六格 + 月度发文 + 分类分布（≤4 模块、2 图表，不放双轴）。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import { blogApi } from '@/api/blog'
import type { BlogStats } from '@/api/types'
import { fxLevel } from '@/composables/fx/quality'
import { useWidgetDetail } from '@/composables/useWidgetDetail'
import Icon from '@/components/Ui/Icon'
import type { WidgetItem } from '@/stores/ui'

const props = defineProps<{ wid: WidgetItem; mode?: 'inline' | 'detail' }>()
const blog = useBlogStore()
const ui = useUiStore()

const isDetail = computed(() => props.mode === 'detail')
const stats = ref<BlogStats | null>(null)

// 详情数据：去重 + 60s 缓存 + 关闭即取消；内联实例 enabled=false，不会多发请求
const {
  data: detailStats, loading: dLoading, error: dError, forbidden, reload: dReload,
} = useWidgetDetail<BlogStats>('blog:stats', (signal) => blogApi.stats({ signal }), { enabled: isDetail })

onMounted(async () => {
  // 详情态由 useWidgetDetail 统一取数；侧栏摘要只在这里取一次
  if (isDetail.value) return
  blog.loadMeta()
  try { stats.value = await blogApi.stats() } catch { stats.value = null }
})

// 一次性计数动画（§7.2）：数字出现/变化时从当前值缓动到目标值，不循环、结束后即撤 rAF。
// low 档直接落终值，避免低端机为纯装饰动画花帧。
function countUp(src: () => number) {
  const shown = ref(src())
  let raf = 0
  function run() {
    cancelAnimationFrame(raf)
    const to = src()
    if (fxLevel.value === 'low' || to === shown.value) { shown.value = to; return }
    const from = shown.value
    const t0 = performance.now()
    const step = (t: number) => {
      const p = Math.min(1, (t - t0) / 620)
      shown.value = Math.round(from + (to - from) * (1 - Math.pow(1 - p, 3)))
      if (p < 1) raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
  }
  watch(src, run)
  onMounted(run)
  onBeforeUnmount(() => cancelAnimationFrame(raf))
  return shown
}

const nPosts = countUp(() => stats.value?.total_posts ?? 0)
const nWords = countUp(() => stats.value?.total_words ?? 0)
const nCats = countUp(() => stats.value?.categories.length ?? 0)

// 万字以内直出，超过用「万」压缩，避免三栏里放不下又不失真
function fmtWords(n: number): string {
  return n >= 10000 ? `${(n / 10000).toFixed(1)}万` : String(n)
}
const wordText = computed(() => (stats.value ? fmtWords(nWords.value) : '—'))

// ---- 详情态派生（只展示后端给的真实字段，缺数据就空态，不补零） ----
function fmtDate(s: string): string {
  if (!s) return '—'
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s.slice(0, 10)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

const kpis = computed(() => {
  const s = detailStats.value
  if (!s) return []
  return [
    { k: '公开文章', v: String(s.total_posts), u: '篇' },
    { k: '累计字数', v: fmtWords(s.total_words), u: '字' },
    { k: '平均字数', v: fmtWords(s.avg_words), u: '字/篇' },
    { k: '分类', v: String(s.categories.length), u: '个' },
    { k: '标签', v: String(s.tags.length), u: '个' },
    { k: '最近更新', v: fmtDate(s.last_updated_at), u: '' },
  ]
})

// 月度发文：只画真实计数；0 篇的月份保留空槽，不伪造高度
const monthBars = computed(() => {
  const rows = detailStats.value?.monthly ?? []
  const max = Math.max(1, ...rows.map((r) => r.posts))
  return rows.map((r) => ({
    month: r.month,
    label: r.month.slice(5),
    posts: r.posts,
    words: r.words,
    h: r.posts ? Math.max(8, Math.round((r.posts / max) * 100)) : 0,
  }))
})
const monthAria = computed(() =>
  '近 12 个月发文：' + monthBars.value.map((m) => `${m.month} ${m.posts} 篇`).join('，'),
)

// 分类分布：Top 6，条宽按篇数占比（相对第一名），同时给出全站占比
const catBars = computed(() => {
  const s = detailStats.value
  if (!s) return []
  const rows = s.categories.slice(0, 6)
  const max = Math.max(1, ...rows.map((r) => r.posts))
  const total = s.total_posts || 1
  return rows.map((r) => ({
    k: r.k || '未分类',
    posts: r.posts,
    words: r.words,
    pct: Math.round((r.posts / total) * 100),
    w: Math.round((r.posts / max) * 100),
  }))
})

// 标签 Top 12：补全 §11.4 的第 4 个模块；以列表承载，不新增图表（守 2 图上限）
const tagRows = computed(() => (detailStats.value?.tags ?? []).slice(0, 12))
</script>

<template>
  <!-- 内联态：侧栏摘要（WidgetBox 不传 mode，默认走这里） -->
  <template v-if="!isDetail">
    <div class="wt"><span class="ic"><Icon name="chart" :size="12" /></span>文章统计
      <button class="wt-exp" type="button" title="放大" aria-label="放大文章统计面板"
        @click="ui.openWidgetPopup('stats')"><Icon name="expand" :size="11" /></button>
    </div>
    <div class="ws-grid">
      <div class="ws-cell"><b>{{ stats ? nPosts : '—' }}</b><span>文章</span></div>
      <div class="ws-cell"><b>{{ wordText }}</b><span>字数</span></div>
      <div class="ws-cell"><b>{{ stats ? nCats : '—' }}</b><span>分类</span></div>
    </div>
  </template>

  <!-- 详情态：放大 = 另一层信息（KPI + 两张独立小图） -->
  <div v-else class="st-detail">
    <header class="st-head">
      <div class="st-head-txt">
        <h2>文章统计</h2>
        <p>公开文章的真实口径：字数由后端统一统计，不含未发布、收集箱与词条。</p>
      </div>
      <button class="st-btn" type="button" title="重新获取" @click="dReload">
        <Icon name="repeat" :size="12" /><span>刷新</span>
      </button>
    </header>

    <!-- 无权限与错误必须是两种态：访客看到的「没数据」不等于「没权限」 -->
    <div v-if="forbidden" class="st-state">
      <p>仅作者可见</p>
      <span>该统计依赖作者身份，登录作者账号后重试。</span>
    </div>
    <div v-else-if="dError" class="st-state">
      <p>统计加载失败</p>
      <span>{{ dError }}</span>
      <button class="st-btn" type="button" @click="dReload">重试</button>
    </div>

    <div v-else-if="dLoading && !detailStats" class="st-grid" aria-busy="true" aria-label="加载中">
      <div v-for="i in 6" :key="i" class="st-skel st-kpi" />
      <div class="st-skel st-mod" />
      <div class="st-skel st-mod" />
    </div>

    <div v-else-if="detailStats && detailStats.total_posts === 0" class="st-state">
      <p>还没有公开文章</p>
      <span>发布第一篇后，这里会出现分类与月度分布。</span>
    </div>

    <div v-else-if="detailStats" class="st-grid">
      <!-- 模块①：KPI 六格（数字全部来自 /blog/stats） -->
      <section class="st-kpi" aria-label="关键指标">
        <div v-for="k in kpis" :key="k.k" class="st-cell">
          <b>{{ k.v }}</b>
          <span>{{ k.k }}<i v-if="k.u">{{ k.u }}</i></span>
        </div>
      </section>

      <!-- 模块②：近 12 月发文（单轴柱图；柱顶标真实篇数，不与字数混画） -->
      <section class="st-mod st-chart" role="img" :aria-label="monthAria">
        <div class="st-mod-h"><h3>近 12 月发文</h3><span>篇</span></div>
        <div class="st-plot">
          <div class="st-base" aria-hidden="true"><i /><i /><i /></div>
          <div class="st-bars">
            <div v-for="m in monthBars" :key="m.month" class="st-col"
              :title="`${m.month} · ${m.posts} 篇 · ${fmtWords(m.words)} 字`">
              <div class="st-bwrap" :style="{ '--h': m.h + '%' }">
                <b v-if="m.posts" class="st-bv">{{ m.posts }}</b>
                <i :class="{ zero: !m.posts }" />
              </div>
              <em>{{ m.label }}月</em>
            </div>
          </div>
        </div>
      </section>

      <!-- 模块③：分类分布（横向条形 + 数值，颜色不是唯一编码） -->
      <section class="st-mod st-cat" aria-label="分类分布">
        <div class="st-mod-h"><h3>分类分布</h3><span>Top 6 · 篇 / 字</span></div>
        <ul v-if="catBars.length" class="st-rows">
          <li v-for="c in catBars" :key="c.k">
            <span class="st-name">{{ c.k }}</span>
            <span class="st-track"><i :style="{ width: c.w + '%' }" /></span>
            <span class="st-val">{{ c.posts }} · {{ fmtWords(c.words) }}</span>
            <span class="st-pct">{{ c.pct }}%</span>
          </li>
        </ul>
        <p v-else class="st-none">还没有分类数据</p>
      </section>

      <!-- 模块④：标签 Top 12（列表形态，避免堆叠第三张图） -->
      <section class="st-mod st-tag" aria-label="标签 Top 12">
        <div class="st-mod-h"><h3>标签 Top 12</h3><span>篇 / 字</span></div>
        <ul v-if="tagRows.length" class="st-tags">
          <li v-for="t in tagRows" :key="t.k">
            <span class="st-tag">#{{ t.k }}</span>
            <b>{{ t.posts }}</b>
            <em>{{ fmtWords(t.words) }}</em>
          </li>
        </ul>
        <p v-else class="st-none">还没有标签数据</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
/* ---------- 内联态 ---------- */
.ws-grid{display:flex;gap:8px}
.ws-cell{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;padding:10px 4px;border-radius:10px;background:rgba(30,32,50,.04)}
.ws-cell b{font-size:17px;font-weight:800;color:var(--ink)}
.ws-cell span{font-size:10.5px;color:var(--ink-3)}

/* ---------- 详情态（13px 基准；密度靠层级不靠字号） ---------- */
.st-detail{display:flex;flex-direction:column;gap:12px;height:100%;min-height:0}
.st-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;
  padding-bottom:10px;border-bottom:1px solid var(--line)}
.st-head h2{margin:0;font-size:16px;font-weight:800;color:var(--ink);letter-spacing:.2px}
.st-head p{margin:4px 0 0;font-size:11px;color:var(--ink-3);line-height:1.5}
.st-btn{display:inline-flex;align-items:center;gap:5px;padding:6px 10px;border:1px solid var(--line);
  border-radius:8px;background:transparent;color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;
  transition:color var(--dur-fast),border-color var(--dur-fast)}
.st-btn:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 40%,var(--line))}

/* 12 列栅格（dashboard）：KPI 固定、图表吸收剩余高度、底部两类并排（§11.10） */
.st-grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:12px;flex:1;min-height:0;
  align-content:stretch;grid-template-rows:auto minmax(220px,1fr) auto}
.st-kpi{grid-column:span 12;grid-row:1;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
@container (min-width:560px){
  .st-kpi{grid-template-columns:repeat(3,minmax(0,1fr))}
}
@container (min-width:820px){
  .st-kpi{grid-template-columns:repeat(6,minmax(0,1fr))}
}
.st-cell{display:flex;flex-direction:column;gap:3px;padding:10px 12px;border-radius:10px;
  background:color-mix(in srgb,var(--ink) 4%,transparent);border:1px solid color-mix(in srgb,var(--ink) 5%,transparent)}
.st-cell b{font-size:24px;line-height:1.1;font-weight:800;color:var(--ink);font-variant-numeric:tabular-nums}
.st-cell span{font-size:11px;color:var(--ink-3)}
.st-cell i{font-style:normal;margin-left:3px;font-size:10px}

.st-mod{padding:12px;border-radius:12px;border:1px solid var(--line);
  background:color-mix(in srgb,var(--ink) 2%,transparent);min-width:0}
.st-chart{grid-column:span 12;grid-row:2;display:flex;flex-direction:column;min-height:220px}
.st-cat{grid-column:span 6;grid-row:3}
.st-tag{grid-column:span 6;grid-row:3}
/* 窄容器：模块单列，图表给固定高度，整页交给 .wstage-body 滚动 */
@container (max-width:559px){
  .st-grid{grid-template-rows:none;grid-auto-rows:auto;flex:none}
  .st-chart{min-height:240px}
  .st-cat,.st-tag{grid-column:span 12;grid-row:auto}
}
.st-tags{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 16px}
.st-tags li{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:8px;font-size:11.5px}
.st-tag{color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.st-tags b{font-weight:700;color:var(--ink-3);font-variant-numeric:tabular-nums}
.st-tags em{font-style:normal;color:var(--ink-3);font-variant-numeric:tabular-nums;min-width:38px;text-align:right}
@container (min-width:1100px){.st-tags{grid-template-columns:repeat(3,minmax(0,1fr))}}
.st-mod-h{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-bottom:10px}
.st-mod-h h3{margin:0;font-size:11px;font-weight:800;color:var(--ink-3);letter-spacing:.5px;text-transform:uppercase}
.st-mod-h span{font-size:10px;color:var(--ink-3)}

/* 月度柱：柱高由真实篇数归一化；柱顶标数值，0 篇只留基线槽 */
.st-plot{position:relative;flex:1;min-height:150px;padding-top:16px}
.st-base{position:absolute;left:0;right:0;top:16px;bottom:18px;pointer-events:none}
.st-base i{position:absolute;left:0;right:0;height:1px;background:color-mix(in srgb,var(--ink) 8%,transparent)}
.st-base i:nth-child(1){top:0}
.st-base i:nth-child(2){top:50%}
.st-base i:nth-child(3){bottom:0}
.st-bars{position:relative;z-index:1;display:grid;grid-template-columns:repeat(12,1fr);gap:4px;
  height:100%;align-items:stretch}
.st-col{display:grid;grid-template-rows:minmax(0,1fr) 18px;align-items:end;height:100%;min-width:0}
.st-bwrap{position:relative;display:flex;align-items:flex-end;justify-content:center;height:100%;min-height:0}
.st-bwrap i{display:block;width:100%;max-width:26px;height:var(--h);border-radius:4px 4px 2px 2px;
  background:var(--brand);transition:height var(--dur-mid) var(--ease-out)}
.st-bwrap i.zero{height:2px!important;background:color-mix(in srgb,var(--ink) 10%,transparent)}
.st-bv{position:absolute;left:50%;transform:translateX(-50%);bottom:calc(var(--h) + 3px);
  font-size:10.5px;font-weight:700;color:var(--ink-2);font-variant-numeric:tabular-nums}
.st-col em{font-style:normal;font-size:10.5px;line-height:18px;text-align:center;color:var(--ink-3);
  font-variant-numeric:tabular-nums;white-space:nowrap}

/* 分类条形：文字 + 数字 + 百分比，颜色只做强调 */
.st-rows{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.st-rows li{display:grid;grid-template-columns:minmax(52px,88px) 1fr auto 34px;align-items:center;gap:8px;font-size:11.5px}
.st-name{color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.st-track{height:7px;border-radius:4px;background:color-mix(in srgb,var(--ink) 7%,transparent);overflow:hidden}
.st-track i{display:block;height:100%;border-radius:4px;background:color-mix(in srgb,var(--brand) 78%,transparent)}
.st-val{color:var(--ink-3);font-variant-numeric:tabular-nums;white-space:nowrap}
.st-pct{color:var(--ink-3);text-align:right;font-variant-numeric:tabular-nums}
.st-none{margin:0;font-size:11px;color:var(--ink-3)}

/* 状态：加载骨架 / 空 / 错误 / 无权限，模块级可见但不遮掩其他内容 */
.st-state{display:flex;flex-direction:column;align-items:flex-start;gap:6px;padding:18px;
  border:1px dashed var(--line);border-radius:12px}
.st-state p{margin:0;font-size:13px;font-weight:700;color:var(--ink-2)}
.st-state span{font-size:11px;color:var(--ink-3)}
.st-skel{border-radius:10px;background:color-mix(in srgb,var(--ink) 5%,transparent);animation:st-pulse 1.2s ease-in-out infinite}
.st-skel.st-kpi{height:62px}
.st-skel.st-mod{grid-column:span 12;height:150px}
@container (min-width:560px){.st-skel.st-mod{grid-column:span 6}}
@keyframes st-pulse{0%,100%{opacity:.55}50%{opacity:1}}
@media (prefers-reduced-motion:reduce){
  .st-skel{animation:none}
  .st-col i{transition:none}
}
</style>
