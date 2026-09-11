<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { evalApi, type Health, type Metrics, type RetrieverName } from '@/api/eval'
import Icon from '@/components/Ui/Icon'

const health = ref<Health | null>(null)
const metrics = ref<Metrics | null>(null)
const err = ref('')
const loading = ref(true)
const updatedAt = ref('')

const retrieverLabels: Record<string, string> = { bm25: 'BM25', vector: '向量', hybrid: '混合' }
const retrieverOrder: RetrieverName[] = ['bm25', 'vector', 'hybrid']
const metricKeys = ['hit@1', 'hit@3', 'hit@5', 'mrr', 'ndcg@1', 'ndcg@3', 'ndcg@5']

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
    const [h, m] = await Promise.all([evalApi.health(), evalApi.metrics()])
    health.value = h
    metrics.value = m
    updatedAt.value = new Date().toLocaleTimeString()
  } catch { err.value = '加载失败（后端离线或未授权？）' }
  finally { loading.value = false }
}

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
        <div class="spb-t">检索质量指标</div>
        <div v-if="!metrics?.evaluated" class="set-hint">未配置评估集或评估集为空：在「基础设施」设置 eval/set.json 后即可零成本跑 Hit@K/MRR/NDCG。</div>
        <template v-else>
          <div class="set-row"><span class="set-t">评估查询数</span><span class="set-v">{{ metrics.queries }}</span></div>
          <div class="mt-grid">
            <div v-for="name in retrieverOrder" :key="name" class="mt-col">
              <div class="mt-h">{{ retrieverLabels[name] }}</div>
              <div v-for="k in metricKeys" :key="k" class="mt-row">
                <span class="mt-t">{{ k }}</span>
                <span class="mt-v">{{ fmtScore(metrics.per_retriever[name]?.[k]) }}</span>
              </div>
            </div>
          </div>
          <div v-if="metrics.note" class="set-hint">{{ metrics.note }}</div>
        </template>
      </div>
    </template>
  </div>
</template>

<style scoped>
.dash-top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px}
.dash-time{font-size:12px;color:var(--ink-3)}
.dash-err{font-size:13px;color:#FF375F;background:rgba(255,55,95,.08);padding:10px 12px;border-radius:10px}
.dash-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px}
.dash-cell{background:var(--paper);border:1px solid var(--line);border-radius:11px;padding:9px 11px;display:flex;
  flex-direction:column;gap:3px}
.dc-label{font-size:11px;color:var(--ink-3)}
.dc-value{font-size:15px;font-weight:800;color:var(--ink);letter-spacing:-.2px}
.dc-value.good{color:var(--brand)}
.dc-value.bad{color:#FF375F}
.mt-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:6px}
.mt-col{background:var(--paper);border:1px solid var(--line);border-radius:11px;padding:10px 12px}
.mt-h{font-size:12.5px;font-weight:800;color:var(--brand);margin-bottom:8px}
.mt-row{display:flex;justify-content:space-between;padding:3px 0;border-top:1px solid var(--line)}
.mt-row:first-of-type{border-top:none}
.mt-t{font-size:11.5px;color:var(--ink-3);font-family:ui-monospace,monospace}
.mt-v{font-size:12.5px;font-weight:750;color:var(--ink)}
</style>