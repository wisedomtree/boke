<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { evalApi, type Health, type Metrics, type Quality, type EvalSetInfo, type RetrieverName } from '@/api/eval'
import Icon from '@/components/Ui/Icon'

const health = ref<Health | null>(null)
const metrics = ref<Metrics | null>(null)
const quality = ref<Quality | null>(null)
const evalSet = ref<EvalSetInfo | null>(null)
const err = ref('')
const loading = ref(true)
const running = ref(false)
const bootArmed = ref(false)
const bootMsg = ref('')
const updatedAt = ref('')

const retrieverLabels: Record<string, string> = {
  bm25: 'BM25', vector: '向量', hybrid: '混合', production: '生产链路',
}
const retrieverOrder: RetrieverName[] = ['bm25', 'vector', 'hybrid', 'production']
// P0 主轴：Recall@10（找全）与 nDCG@10（排对）；MRR 看首个相关命中
const metricKeys = ['recall@10', 'ndcg@10', 'mrr', 'hit@5']
const layerLabels: Record<string, string> = {
  concept: '概念', identifier: '标识符', multihop: '多跳', personal: '个人', temporal: '时效',
}

const fmtClipped = (v: number | null | undefined) => (v === undefined || v === null || Number.isNaN(v) ? '—' : `${v}`)
const fmtCoverage = (v: number | null | undefined) => {
  if (v === undefined || v === null || Number.isNaN(v)) return '—'
  if (v === 0) return '0%'
  return `${(v * 100).toFixed(0)}%`
}
const fmtScore = (v: number | undefined) => (v === undefined || Number.isNaN(v) ? '—' : v === 0 ? '0.00' : v.toFixed(2))

const lastUpdated = computed(() => health.value?.index?.updated_at || updatedAt.value)

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [h, m, q, s] = await Promise.all([
      evalApi.health(), evalApi.run({ ks: [1, 3, 5, 10] }), evalApi.quality(), evalApi.evalSet(),
    ])
    health.value = h
    metrics.value = m
    quality.value = q
    evalSet.value = s
    updatedAt.value = new Date().toLocaleTimeString()
  } catch { err.value = '加载失败（后端离线或未授权？）' }
  finally { loading.value = false }
}

// 只重跑检索评估，不拉健康度/质量（评估集改完后快速验证）
async function rerun() {
  running.value = true
  try {
    metrics.value = await evalApi.run({ ks: [1, 3, 5, 10] })
    updatedAt.value = new Date().toLocaleTimeString()
  } catch { err.value = '评估运行失败' }
  finally { running.value = false }
}

// 两段式按钮：避免误触把人工标注的评估集覆盖；目标 120 条缺口由后端如实返回
async function bootstrapSet() {
  if (!bootArmed.value) {
    bootArmed.value = true
    bootMsg.value = '再次点击确认：将基于当前语料生成候选评估集（不覆盖已有文件）'
    return
  }
  bootArmed.value = false
  bootMsg.value = ''
  try {
    const r = await evalApi.bootstrap({ target: 120, force: false })
    bootMsg.value = r.written
      ? `已生成 ${r.queries} 条候选（目标 ${r.target}，缺口 ${r.gap_to_target}）`
      : (r.reason || '未生成')
    evalSet.value = await evalApi.evalSet()
    await rerun()
  } catch { bootMsg.value = '生成失败（后端离线或未授权）' }
}

// 分层召回：同一层内各检索器的 recall@10 对比（个人层看生产链路，LLMwiki 看混合）
function layerRows(): { layer: string; label: string; count: number; prod?: number; hybrid?: number }[] {
  const m = metrics.value
  if (!m?.per_layer) return []
  return Object.entries(m.per_layer)
    .filter(([, cols]) => cols && Object.keys(cols).length)
    .map(([layer, cols]) => ({
      layer,
      label: layerLabels[layer] || layer,
      count: m.layers?.[layer] || 0,
      prod: cols.production?.['recall@10'],
      hybrid: cols.hybrid?.['recall@10'],
    }))
}

const fmtMs = (v: number | undefined) => (v === undefined || Number.isNaN(v) ? '—' : `${v.toFixed(1)}ms`)

onMounted(load)

function stats(): { label: string; value: string; good?: boolean }[] {
  const h = health.value
  if (!h) return []
  const liveOk = h.index?.live_status === 'idle' || h.index?.live_status === 'ready'
  const fail = h.rebuild?.failed_logs || 0
  const g = h.git || {}
  return [
    { label: '索引代', value: fmtClipped(h.index?.version) },
    { label: '索引状态', value: h.index?.status || '—' },
    { label: '作用域', value: h.index?.scope || '—' },
    { label: '实时重建', value: h.index?.live_status || '—', good: liveOk },
    { label: '向量后端', value: h.vectors?.backend || '—' },
    { label: '向量总数', value: fmtClipped(h.vectors?.total) },
    { label: '编译块', value: fmtClipped(h.vectors?.compiled) },
    { label: '直切块', value: fmtClipped(h.vectors?.raw_cut) },
    { label: '清单条目', value: fmtClipped(h.facts?.manifest) },
    { label: '原始文件', value: fmtClipped(h.facts?.raw_files) },
    { label: 'Wiki 词条', value: fmtClipped(h.facts?.wiki_entries) },
    { label: '编译覆盖', value: fmtCoverage(h.facts?.coverage) },
    { label: 'FTS 原文', value: fmtClipped(h.fts?.wiki_raw) },
    { label: '图谱节点', value: fmtClipped(h.graph?.nodes) },
    { label: '图谱边', value: fmtClipped(h.graph?.edges) },
    { label: '重建失败', value: fmtClipped(fail), good: fail === 0 },
    { label: 'Git', value: g.enabled ? (g.dirty ? '未提交' : '干净') : '关闭' },
  ]
}

// ---- 六维质量（P4 §7）：D1 覆盖 / D2 新鲜 / D3 连通 / D4 精度 / D5 域内聚 / D6 域分离 ----
// 统一「主值 + 副注」；value===null 表示数据不足（区别于真实 0），显示「—」不误导。
const pctOrDash = (v: number | null | undefined) =>
  v === undefined || v === null || Number.isNaN(v) ? '—' : `${(v * 100).toFixed(0)}%`
const numOrDash = (v: number | null | undefined, digits = 2) =>
  v === undefined || v === null || Number.isNaN(v) ? '—' : v.toFixed(digits)

function qualityCards(): { key: string; label: string; value: string; sub: string }[] {
  const q = quality.value
  if (!q) return []
  const d4 = q.D4_retrieval
  const d4v = d4.evaluated ? d4.per_retriever.hybrid?.['hit@5'] : undefined
  return [
    { key: 'D1', label: 'D1 覆盖度', value: pctOrDash(q.D1_coverage.value),
      sub: `${q.D1_coverage.wiki_entries}/${q.D1_coverage.raw_files} 词条/原文` },
    { key: 'D2', label: 'D2 新鲜度', value: pctOrDash(q.D2_freshness.value),
      sub: `陈旧 ${q.D2_freshness.stale}/${q.D2_freshness.total}` },
    { key: 'D3', label: 'D3 连通度', value: numOrDash(q.D3_connectivity.avg_degree),
      sub: `孤岛率 ${pctOrDash(q.D3_connectivity.island_rate)}` },
    { key: 'D4', label: 'D4 检索精度', value: d4.evaluated ? numOrDash(d4v) : '未评估',
      sub: d4.evaluated ? `混合 Hit@5 · ${d4.queries} 查询` : '未配置评估集' },
    { key: 'D5', label: 'D5 域内聚', value: numOrDash(q.D5_cohesion.mean),
      sub: `${q.D5_cohesion.domains.length} 域 · 阈值 ${q.D5_cohesion.threshold}` },
    { key: 'D6', label: 'D6 域分离', value: numOrDash(q.D6_separation.mean),
      sub: `${q.D6_separation.domains.length} 域 · 阈值 ${q.D6_separation.threshold}` },
  ]
}

// 诊断建议（软约束）只做提示标记，采纳与否由用户拍板（第四道闸门）
const diagLabel: Record<string, string> = { split: '可考虑拆分', merge: '可考虑合并', error: '计算异常' }
</script>

<template>
  <div class="dash">
    <div class="sp-title">健康度看板</div>
    <div class="sp-desc">知识库索引/向量/事实源/图谱与检索质量快照，随每次重建实时聚合（只读）。</div>

    <div class="dash-top">
      <span v-if="lastUpdated" class="dash-time" :class="{ ok: !err }">最近更新 {{ lastUpdated }}</span>
      <button class="btn btn-ghost" :disabled="loading" @click="load">
        <Icon name="redo" :size="14" />{{ loading ? '加载中…' : '刷新' }}
      </button>
    </div>

    <div v-if="err" class="dash-err">{{ err }}</div>

    <div v-else-if="!health" class="set-hint">加载中…</div>
    <template v-else>
      <div class="sp-block">
        <div class="spb-t">健康度快照</div>
        <div class="dash-grid">
          <div v-for="s in stats()" :key="s.label" class="dash-cell">
            <span class="dc-label">{{ s.label }}</span>
            <span class="dc-value" :class="{ good: s.good === true, bad: s.good === false }">{{ s.value }}</span>
          </div>
        </div>
        <div class="set-hint">评估集路径：{{ health.eval_set_path || '（未设置）' }}</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">检索质量指标（P0 评估基线）</div>
        <div class="eval-ops">
          <button class="btn btn-ghost" :disabled="running" @click="rerun">
            <Icon name="redo" :size="13" />{{ running ? '运行中…' : '重跑评估' }}
          </button>
          <button class="btn btn-ghost" :class="{ armed: bootArmed }" @click="bootstrapSet">
            <Icon name="plus" :size="13" />{{ bootArmed ? '确认生成' : '生成候选评估集' }}
          </button>
          <span v-if="evalSet" class="eval-meta">
            评估集 {{ evalSet.configured ? `${evalSet.queries} 条` : '未配置' }}
            · 目标 {{ evalSet.target ?? 120 }} 条
            <template v-if="evalSet.gap_to_target"> · 缺口 {{ evalSet.gap_to_target }}</template>
          </span>
        </div>
        <div v-if="bootMsg" class="set-hint">{{ bootMsg }}</div>

        <div v-if="!metrics?.evaluated" class="set-hint">
          未配置评估集或评估集为空：可先点「生成候选评估集」，再在「基础设施」的 eval/set.json 中人工校准。
        </div>
        <template v-else>
          <div class="set-row"><span class="set-t">评估查询数</span><span class="set-v">{{ metrics.queries }}</span></div>
          <div class="mt-grid">
            <div v-for="name in retrieverOrder" :key="name" class="mt-col">
              <div class="mt-h">{{ retrieverLabels[name] }}</div>
              <div v-for="k in metricKeys" :key="k" class="mt-row">
                <span class="mt-t">{{ k }}</span>
                <span class="mt-v">{{ fmtScore(metrics.per_retriever[name]?.[k]) }}</span>
              </div>
              <div class="mt-lat">
                P50 {{ fmtMs(metrics.latency_ms?.[name]?.p50) }} · P95 {{ fmtMs(metrics.latency_ms?.[name]?.p95) }}
              </div>
            </div>
          </div>

          <div v-if="layerRows().length" class="mt-grid layer-grid">
            <div class="mt-col">
              <div class="mt-h">分层 Recall@10</div>
              <div class="ly-row ly-head">
                <span class="ly-t">层</span><span class="ly-n">题数</span>
                <span class="ly-v">生产</span><span class="ly-v">混合</span>
              </div>
              <div v-for="r in layerRows()" :key="r.layer" class="ly-row">
                <span class="ly-t">{{ r.label }}</span><span class="ly-n">{{ r.count }}</span>
                <span class="ly-v">{{ fmtScore(r.prod) }}</span><span class="ly-v">{{ fmtScore(r.hybrid) }}</span>
              </div>
            </div>
            <div class="mt-col">
              <div class="mt-h">分层题量</div>
              <div v-for="r in layerRows()" :key="r.layer + '-c'" class="mt-row">
                <span class="mt-t">{{ r.label }}</span>
                <span class="mt-v">{{ r.count }}</span>
              </div>
            </div>
          </div>
          <div v-if="metrics.note" class="set-hint">{{ metrics.note }}</div>
          <div class="set-hint">
            生产链路覆盖个人层（FTS）+ LLMwiki（向量/BM25/图谱）；BM25/向量/混合只覆盖 LLMwiki，
            个人层得分为 0 属预期。评估集为自动候选时，需人工补充 must_have_points 与相关标注。
          </div>
        </template>
      </div>

      <div v-if="quality" class="sp-block">
        <div class="spb-t">六维质量</div>
        <div class="dash-grid">
          <div v-for="c in qualityCards()" :key="c.key" class="dash-cell">
            <span class="dc-label">{{ c.label }}</span>
            <span class="dc-value">{{ c.value }}</span>
            <span class="dc-sub">{{ c.sub }}</span>
          </div>
        </div>

        <div v-if="quality.D5_cohesion.domains.length || quality.D6_separation.domains.length" class="q-grid">
          <div class="q-col">
            <div class="mt-h">D5 域内聚（低者更宜拆分）</div>
            <div v-for="d in quality.D5_cohesion.domains" :key="d.domain_id" class="mt-row">
              <span class="mt-t">{{ d.name || d.domain_id }}</span>
              <span class="mt-v">{{ numOrDash(d.cohesion) }}<i class="q-n"> · {{ d.members }} 条</i></span>
            </div>
            <div v-if="!quality.D5_cohesion.domains.length" class="set-hint">暂无足够活跃域参与计算。</div>
          </div>
          <div class="q-col">
            <div class="mt-h">D6 域分离（低者更宜合并）</div>
            <div v-for="d in quality.D6_separation.domains" :key="d.domain_id" class="mt-row">
              <span class="mt-t">{{ d.name || d.domain_id }}</span>
              <span class="mt-v">{{ numOrDash(d.separation) }}</span>
            </div>
            <div v-if="!quality.D6_separation.domains.length" class="set-hint">暂无足够活跃域参与计算。</div>
          </div>
        </div>

        <div v-if="quality.diagnostics.length" class="q-diag">
          <div v-for="(d, i) in quality.diagnostics" :key="i" class="q-diag-row" :class="d.level">
            <span class="q-tag" :class="d.kind">{{ diagLabel[d.kind] || d.kind }}</span>
            <span class="q-msg">{{ d.message }}</span>
          </div>
        </div>
        <div v-else class="set-hint">六维指标均在阈值内，无需人工介入的域调整建议。</div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.dash-top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px}
.dash-time{font-size:12px;color:var(--ink-3)}
.dash-err{font-size:13px;color:#FF375F;background:rgba(255,55,95,.08);padding:10px 12px;border-radius:10px}
.dash-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px}
.dash-cell{background:var(--surface-3);border:1px solid var(--line);border-radius:11px;padding:9px 11px;display:flex;
  flex-direction:column;gap:3px}
.dc-label{font-size:11px;color:var(--ink-3)}
.dc-value{font-size:15px;font-weight:800;color:var(--ink);letter-spacing:-.2px}
.dc-value.good{color:var(--brand)}
.dc-value.bad{color:#FF375F}
.mt-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:10px}
.mt-col{background:var(--surface-3);border:1px solid var(--line);border-radius:11px;padding:10px 12px}
.mt-h{font-size:12.5px;font-weight:800;color:var(--brand);margin-bottom:8px}
.mt-row{display:flex;justify-content:space-between;padding:3px 0;border-top:1px solid var(--line)}
.mt-row:first-of-type{border-top:none}
.mt-t{font-size:11.5px;color:var(--ink-3);font-family:ui-monospace,monospace}
.mt-v{font-size:12.5px;font-weight:750;color:var(--ink)}
.mt-lat{margin-top:7px;padding-top:7px;border-top:1px dashed var(--line);font-size:10.5px;color:var(--ink-3)}
.layer-grid{grid-template-columns:1.35fr 1fr}
.ly-row{display:grid;grid-template-columns:1.2fr .55fr .55fr .55fr;gap:4px;padding:3px 0;
  border-top:1px solid var(--line);font-size:11.5px;color:var(--ink-2)}
.ly-head{font-size:10.5px;color:var(--ink-3);border-top:none;font-family:ui-monospace,monospace}
.ly-t{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ly-n,.ly-v{text-align:right;font-variant-numeric:tabular-nums}
.eval-ops{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.eval-ops .armed{color:#FF9F0A;border-color:rgba(255,159,10,.45)}
.eval-meta{font-size:11.5px;color:var(--ink-3)}
.dc-sub{font-size:10.5px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.q-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}
.q-col{background:var(--surface-3);border:1px solid var(--line);border-radius:11px;padding:10px 12px}
.q-n{font-style:normal;font-weight:500;color:var(--ink-3)}
.q-diag{margin-top:10px;display:flex;flex-direction:column;gap:6px}
.q-diag-row{display:flex;align-items:center;gap:9px;font-size:12px;color:var(--ink-2);
  background:var(--surface-3);border:1px solid var(--line);border-radius:10px;padding:8px 11px}
.q-diag-row.warn{border-color:rgba(255,159,10,.4)}
.q-tag{flex-shrink:0;font-size:10.5px;font-weight:750;padding:2px 8px;border-radius:7px;
  color:var(--brand);background:color-mix(in srgb,var(--brand) 12%,transparent)}
.q-tag.merge{color:#FF9F0A;background:rgba(255,159,10,.14)}
.q-tag.error{color:#FF375F;background:rgba(255,55,95,.12)}
.q-msg{min-width:0;line-height:1.5}
</style>