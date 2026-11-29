<script setup lang="ts">
// 设置中心 G5/G6：检索与生成 —— 切分策略框架 + 向量化自检 + 向量库统计
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { settingsApi, type ChunkerStrategy, type RetrieveSettings } from '@/api/settings'
import { http } from '@/api/client'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'

// 滑杆填充比例：让自定义轨道按当前值着色（按 min~max 区间线性计算）
function rangeStyle(v: number, max = 100, min = 0) {
  const p = ((v - min) / (max - min)) * 100
  return { '--p': Math.max(0, Math.min(100, p)).toFixed(1) + '%' } as Record<string, string>
}

const ui = useUiStore()
const strategies = ref<ChunkerStrategy[]>([])
const current = ref('markdown_structural')
const retrieve = ref<RetrieveSettings | null>(null)
const busy = ref(false)
const saved = ref(false)

// 动态参数表单（当前策略 + 全局 size/overlap 合并）
const extraParams = ref<Record<string, number>>({})
const size = ref(600)
const overlap = ref(80)
// 当前策略的策略专属参数值
const strategyExtra = ref<Record<string, number>>({})

async function load() {
  try {
    const s = await settingsApi.getStrategies()
    strategies.value = s.strategies
    current.value = s.current
    const r = await settingsApi.getRetrieve()
    retrieve.value = r
    size.value = r.chunk_size
    overlap.value = r.chunk_overlap
    strategyExtra.value = { ...(r.chunker_params || {}) }
  } catch { ui.toast('读取切分策略失败（后端离线？）') }
}

const selStrategy = computed(() => strategies.value.find((s) => s.id === current.value))
function paramSpec(s: ChunkerStrategy) {
  return (s?.params || []).filter((p) => p.name === 'size' || p.name === 'overlap')
}
function extraSpec(s: ChunkerStrategy) {
  return (s?.params || []).filter((p) => p.name !== 'size' && p.name !== 'overlap')
}

function pickStrategy(id: string) {
  current.value = id
  saved.value = false
  const s = strategies.value.find((x) => x.id === id)
  for (const sp of s?.params || []) {
    if (sp.name === 'size') size.value = sp.default
    else if (sp.name === 'overlap') overlap.value = sp.default
    else strategyExtra.value[sp.name] = sp.default
  }
}

// T28⑦：保存提示定时器跟踪句柄（卸载时清除，防泄漏与无效写 ref）
let savedTimer: number | undefined
async function save() {
  if (busy.value) return
  busy.value = true
  try {
    await settingsApi.putRetrieve({
      retrieval_mode: retrieve.value?.retrieval_mode || 'balanced',
      top_k: retrieve.value?.top_k || 5,
      min_score: retrieve.value?.min_score || 0,
      rrf_k: retrieve.value?.rrf_k || 60,
      query_rewrite: retrieve.value?.query_rewrite || false,
      chunker_strategy: current.value,
      chunker_params: { ...strategyExtra.value },
      chunk_size: size.value,
      chunk_overlap: overlap.value,
      embedding_model: retrieve.value?.embedding_model || 'text-embedding-v1',
      embed_batch_size: retrieve.value?.embed_batch_size || 64,
    })
    saved.value = true
    if (savedTimer) clearTimeout(savedTimer)
    savedTimer = window.setTimeout(() => (saved.value = false), 1600)
  } catch { ui.toast('切分参数保存失败') }
  finally { busy.value = false }
}
onBeforeUnmount(() => { if (savedTimer) clearTimeout(savedTimer) })

// ---- 向量化自检 ----
const embedText = ref('向量化自检：Boke 全链路可用性验证。')
const embedResult = ref<{ mode: string; model: string; dim: number; latency_ms: number } | null>(null)
const embedBusy = ref(false)
async function runEmbedTest() {
  if (!embedText.value.trim() || embedBusy.value) return
  embedBusy.value = true
  try {
    const r = await settingsApi.embedTest(embedText.value.trim().slice(0, 2000))
    embedResult.value = { mode: r.mode, model: r.model, dim: r.dim, latency_ms: r.latency_ms }
  } catch { ui.toast('向量化自检失败') }
  finally { embedBusy.value = false }
}

// ---- 向量库统计（复用健康接口）----
interface VecStat { backend: string; total: number; compiled: number; raw_cut: number; personal: number; version: number; status: string; facts: number; fts: number }
const vec = ref<VecStat | null>(null)
async function refreshVec() {
  try {
    const h = await http.get<any>('/health')
    const v = h?.vectors || {}
    vec.value = {
      backend: h?.index?.backend || 'bruteforce',
      total: v.total || 0, compiled: v.compiled || 0, raw_cut: v.raw_cut || 0, personal: v.personal || 0,
      version: h?.index?.version || 0, status: h?.index?.status || 'idle',
      facts: h?.facts || 0, fts: (v.compiled || 0) + (v.raw_cut || 0),
    }
  } catch { vec.value = null }
}
function maxSlice(): number {
  return Math.max(vec.value?.compiled || 0, vec.value?.raw_cut || 0, vec.value?.personal || 0, 1)
}
onMounted(() => { load(); refreshVec() })
</script>

<template>
  <div class="rl">
    <!-- 切分策略框架 -->
    <div class="sp-block">
      <div class="spb-t">切分策略（{{ current }}）</div>
      <div class="strat-grid">
        <button v-for="s in strategies" :key="s.id" class="strat-card"
          :class="{ active: current === s.id }" @click="pickStrategy(s.id)">
          <b>{{ s.name }}</b>
          <i>{{ s.desc }}</i>
          <small>{{ s.scene }}</small>
        </button>
      </div>

      <template v-if="selStrategy">
        <div class="strat-params">
          <div class="prow"><span>{{ paramSpec(selStrategy)?.[0]?.label || '块大小' }}</span>
            <input class="set-range" type="range" :min="paramSpec(selStrategy)?.[0]?.min ?? 100"
              :max="paramSpec(selStrategy)?.[0]?.max ?? 2000" :step="paramSpec(selStrategy)?.[0]?.step ?? 50"
              v-model.number="size" :style="rangeStyle(size, paramSpec(selStrategy)?.[0]?.max ?? 2000, paramSpec(selStrategy)?.[0]?.min ?? 100)" />
            <b>{{ size }} 字符</b></div>
          <div class="prow"><span>{{ paramSpec(selStrategy)?.[1]?.label || '重叠' }}</span>
            <input class="set-range" type="range" :min="extraSpec(selStrategy)?.length ? 0 : 0"
              :max="paramSpec(selStrategy)?.[1]?.max ?? 400" :step="paramSpec(selStrategy)?.[1]?.step ?? 20"
              v-model.number="overlap" :style="rangeStyle(overlap, paramSpec(selStrategy)?.[1]?.max ?? 400, 0)" />
            <b>{{ overlap }} 字符</b></div>
          <div v-for="sp in extraSpec(selStrategy)" :key="sp.name" class="prow">
            <span>{{ sp.label }}</span>
            <input class="set-range" type="range" :min="sp.min" :max="sp.max" :step="sp.step"
              v-model.number="strategyExtra[sp.name]" :style="rangeStyle(strategyExtra[sp.name], sp.max, sp.min)" />
            <b>{{ strategyExtra[sp.name] }}</b>
          </div>
        </div>
        <div class="set-row strat-save">
          <span class="set-hint">{{ selStrategy.params[0]?.hint || '' }}</span>
          <button class="btn btn-primary btn-sm" :disabled="busy" @click="save">
            <Icon name="check" :size="13" />{{ saved ? '已保存' : '保存切分设置' }}</button>
        </div>
      </template>
    </div>

    <!-- 向量化自检 -->
    <div class="sp-block">
      <div class="spb-t">向量化自检</div>
      <label class="fld"><span>自检文本</span>
        <input v-model="embedText" maxlength="2000" placeholder="输入一段文本验证向量化链路" /></label>
      <button class="btn btn-ghost" :disabled="embedBusy || !embedText.trim()" @click="runEmbedTest">
        <Icon name="check" :size="13" />{{ embedBusy ? '向量化中…' : '测试向量化' }}</button>
      <div v-if="embedResult" class="embed-test">
        <span class="capsule" :class="embedResult.mode">{{ embedResult.mode === 'remote' ? '远程 embedding' : '确定性哈希·离线' }}</span>
        <span>模型 {{ embedResult.model }} · 维度 {{ embedResult.dim }} · {{ embedResult.latency_ms }}ms</span>
      </div>
    </div>

    <!-- 向量库统计 -->
    <div class="sp-block">
      <div class="spb-t">
        <span>向量库统计</span>
        <button class="icon-btn ghost" title="刷新" @click="refreshVec"><Icon name="chart" :size="13" /></button>
      </div>
      <template v-if="vec">
        <div class="vec-stats">
          <span class="capsule">{{ vec.backend }}</span>
          <span class="capsule" :class="vec.status === 'done' ? 'ok' : vec.status === 'building' ? 'warn' : 'err'">{{ vec.status }}</span>
          <span>索引代 v{{ vec.version }}</span>
        </div>
        <div class="vec-bars">
          <div class="vb-row"><span>compiled</span>
            <div class="vb-track"><i class="vb-compiled" :style="{ width: (vec.compiled / maxSlice() * 100) + '%' }"></i></div>
            <b>{{ vec.compiled }}</b></div>
          <div class="vb-row"><span>raw 直切</span>
            <div class="vb-track"><i class="vb-raw" :style="{ width: (vec.raw_cut / maxSlice() * 100) + '%' }"></i></div>
            <b>{{ vec.raw_cut }}</b></div>
          <div class="vb-row"><span>personal</span>
            <div class="vb-track"><i class="vb-personal" :style="{ width: (vec.personal / maxSlice() * 100) + '%' }"></i></div>
            <b>{{ vec.personal }}</b></div>
        </div>
        <div class="set-hint">总计 {{ vec.total }} 条向量；事实源覆盖 {{ vec.facts }} 篇。sqlite_vec 后端（M4）默认未启用，仍为 bruteforce 精确检索。</div>
      </template>
      <div v-else class="set-hint">向量库统计暂不可用（后端离线）。</div>
    </div>
  </div>
</template>

<style scoped>
.strat-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:2px 0 10px}
.strat-card{display:flex;flex-direction:column;gap:5px;padding:10px 12px;border:1px solid var(--line);border-radius:11px;background:var(--surface-3);text-align:left;cursor:pointer;transition:all var(--dur-fast)}
.strat-card b{font-size:12.5px;color:var(--ink)}
.strat-card i{font-style:normal;font-size:10px;color:var(--ink-3);line-height:1.5}
.strat-card small{font-size:9.5px;color:var(--brand);opacity:.8}
.strat-card:hover{border-color:color-mix(in srgb,var(--brand) 40%,transparent)}
.strat-card.active{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent);background:color-mix(in srgb,var(--brand) 4%,transparent)}
.strat-params{display:flex;flex-direction:column;gap:9px}
.prow{display:flex;align-items:center;gap:8px}
.prow span{font-size:11px;color:var(--ink-2);width:88px;flex-shrink:0}
.prow .set-range{flex:1}
.prow b{font-size:12px;color:var(--ink);min-width:56px;text-align:right}
.strat-save{justify-content:space-between;align-items:center}
.embed-test{display:flex;align-items:center;gap:8px;margin-top:8px;font-size:11px;color:var(--ink-2);flex-wrap:wrap}
.capsule{display:inline-flex;align-items:center;padding:3px 9px;border-radius:99px;font-size:10px;font-weight:700;background:rgba(30,32,50,.07);color:var(--ink-2)}
.capsule.remote{background:color-mix(in srgb,var(--brand) 12%,transparent);color:var(--brand)}
.capsule.hash{background:rgba(255,159,10,.14);color:#B2500A}
.capsule.warn{background:rgba(255,159,10,.14);color:#B2500A}
.capsule.err{background:rgba(255,55,95,.12);color:#D70040}
.vec-stats{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:11px;color:var(--ink-3);margin-bottom:10px}
.vec-bars{display:flex;flex-direction:column;gap:7px}
.vb-row{display:flex;align-items:center;gap:8px;font-size:11px;color:var(--ink-2)}
.vb-row span{width:64px;flex-shrink:0}
.vb-row b{min-width:34px;text-align:right;color:var(--ink)}
.vb-track{flex:1;height:8px;border-radius:99px;background:rgba(30,32,50,.08);overflow:hidden}
.vb-track i{display:block;height:100%;border-radius:99px}
.vb-compiled{background:var(--brand)}
.vb-raw{background:var(--brand-2)}
.vb-personal{background:var(--brand-3)}
.btn-sm{padding:6px 12px;font-size:11.5px;border-radius:8px}
</style>
