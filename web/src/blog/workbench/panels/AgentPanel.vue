<script setup lang="ts">
// Agent 观测面板（第96轮）：把后端运行数据变成可看的现状——状态、技能/工具、
// 运行记录、活动日志与人工反馈。只读为主，唯一写操作是「有用/无用」反馈。
// 数据来源 /api/agent/{overview,runs,runs/:id,activity}；AGENT 面板隐藏时暂停轮询。
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { agentApi, type AgentActivityItem, type AgentArchitecture, type AgentOverview, type AgentRunDetail, type AgentRunRow } from '../../../api/agent'
import { useWorkspacePanel } from '../usePanelContext'

const panel = useWorkspacePanel()
const tab = ref<'overview' | 'arch' | 'runs' | 'logs'>('overview')
const loading = ref(false)
const error = ref('')
const notice = ref('')

const ov = ref<AgentOverview | null>(null)
const arch = ref<AgentArchitecture | null>(null)
const runs = ref<AgentRunRow[]>([])
const runTotal = ref(0)
const runStatus = ref('')
const detail = ref<AgentRunDetail | null>(null)
const detailLoading = ref(false)
const logs = ref<AgentActivityItem[]>([])
const logTotal = ref(0)
const logKind = ref('')
const note = ref('')
const fbBusy = ref(false)

let timer: number | undefined

const mode = computed(() => ov.value?.capabilities?.mode === 'real' ? '真实模型' : '离线 demo')
const degradedPct = computed(() =>
  ov.value ? Math.round((ov.value.stats.degraded_rate || 0) * 100) : 0)
const topMax = computed(() =>
  Math.max(1, ...(ov.value?.top_tools || []).map((t) => t.count)))

async function loadOverview() {
  loading.value = true
  error.value = ''
  try { ov.value = await agentApi.overview(7) } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally { loading.value = false }
}

async function loadRuns() {
  loading.value = true
  error.value = ''
  detail.value = null
  try {
    const r = await agentApi.runs({ limit: 30, status: runStatus.value, days: 30 })
    runs.value = r.items
    runTotal.value = r.total
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally { loading.value = false }
}

async function loadLogs() {
  loading.value = true
  error.value = ''
  try {
    const r = await agentApi.activity({ kind: logKind.value, days: 7, limit: 60 })
    logs.value = r.items
    logTotal.value = r.total
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally { loading.value = false }
}

async function loadArch(force = false) {
  // 架构页同时复用概览里的逐层数据（技能矩阵 / 记忆 / 索引 / 存储），缺哪份补哪份
  if (!force && arch.value && ov.value) return
  loading.value = true
  error.value = ''
  try {
    if (force || !ov.value) ov.value = await agentApi.overview(7)
    if (force || !arch.value) arch.value = await agentApi.architecture()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally { loading.value = false }
}

async function load(force = false) {
  if (tab.value === 'overview') await loadOverview()
  else if (tab.value === 'arch') await loadArch(force)
  else if (tab.value === 'runs') await loadRuns()
  else await loadLogs()
}

async function switchTab(t: 'overview' | 'arch' | 'runs' | 'logs') {
  if (tab.value === t) return
  tab.value = t
  await load()
}

async function openRun(id: string) {
  detailLoading.value = true
  error.value = ''
  note.value = ''
  try { detail.value = await agentApi.run(id) } catch (e) {
    error.value = e instanceof Error ? e.message : '读取运行详情失败'
  } finally { detailLoading.value = false }
}

async function sendFeedback(useful: boolean) {
  const id = detail.value?.run.id
  if (!id || fbBusy.value) return
  fbBusy.value = true
  try {
    await agentApi.feedback(id, useful, note.value)
    notice.value = useful ? '已标记为有用' : '已标记为无用'
    setTimeout(() => { notice.value = '' }, 1800)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '提交反馈失败'
  } finally { fbBusy.value = false }
}

function fmtMs(ms?: number | null) {
  if (ms === null || ms === undefined) return '—'
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`
}

// token_usage 的键随链路而异：demo 用 prompt/completion，真实链路可能用 in/out
function tokens(row: AgentRunRow) {
  const u = (row.token_usage || {}) as Record<string, number>
  const tin = u.prompt_tokens ?? u.in ?? u.input ?? 0
  const tout = u.completion_tokens ?? u.out ?? u.output ?? 0
  return { tin, tout, total: u.total_tokens ?? tin + tout }
}

const ST_LABEL: Record<string, string> = { done: '已落地', partial: '部分', planned: '规划' }
function stLabel(s: string) { return ST_LABEL[s] || s }

const scaleChips = computed(() => {
  const c = arch.value?.counts
  if (!c) return []
  return [
    { k: '会话', v: c.agent_sessions ?? 0 },
    { k: '消息', v: c.agent_messages ?? 0 },
    { k: '运行', v: c.agent_runs ?? 0 },
    { k: '记忆', v: c.memory_item ?? 0 },
    { k: '切块', v: c.chunks ?? 0 },
    { k: '文档', v: c.documents ?? 0 },
  ]
})

const trendMax = computed(() =>
  Math.max(1, ...(ov.value?.trend || []).map((d) => d.runs)))
function dayLabel(day: string) { return day.slice(5) }
function fmtBytes(n: number) {
  if (!n) return '0 B'
  if (n > 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`
  if (n > 1024) return `${(n / 1024).toFixed(0)} KB`
  return `${n} B`
}
function stepIcon(kind: string) {
  return kind === 'model' ? '◈' : kind === 'confirm' ? '⏸' : '▸'
}

onMounted(load)
onMounted(() => {
  // 可见时 30s 刷新当前页；隐藏（窄屏/焦点模式）自动暂停，避免后台耗电与无效请求
  timer = window.setInterval(() => { if (panel.visible && !detail.value) void load() }, 30000)
})
onUnmounted(() => { if (timer) window.clearInterval(timer) })
</script>

<template>
  <div class="ap">
    <div class="ap-head">
      <span class="ap-title">Agent 观测</span>
      <span class="ap-pill" :class="{ on: ov?.capabilities?.mode === 'real' }">{{ mode }}</span>
      <button class="ap-refresh" type="button" :disabled="loading" title="刷新" @click="load(true)">↻</button>
    </div>

    <div class="ap-tabs" role="tablist">
      <button :class="{ on: tab === 'overview' }" @click="switchTab('overview')">概览</button>
      <button :class="{ on: tab === 'arch' }" @click="switchTab('arch')">架构</button>
      <button :class="{ on: tab === 'runs' }" @click="switchTab('runs')">运行</button>
      <button :class="{ on: tab === 'logs' }" @click="switchTab('logs')">日志</button>
    </div>

    <p v-if="error" class="ap-msg err">{{ error }}</p>
    <p v-else-if="notice" class="ap-msg ok">{{ notice }}</p>

    <!-- 概览 -->
    <div v-if="tab === 'overview'" class="ap-body">
      <p v-if="loading && !ov" class="ap-msg">读取中…</p>
      <template v-else-if="ov">
        <div class="ap-grid">
          <div class="ap-stat"><b>{{ ov.stats.runs }}</b><small>近 7 天运行</small></div>
          <div class="ap-stat" :class="{ warn: degradedPct > 0 }">
            <b>{{ degradedPct }}%</b><small>降级率</small>
          </div>
          <div class="ap-stat"><b>{{ fmtMs(ov.stats.latency_ms_p95) }}</b><small>P95 延迟</small></div>
          <div class="ap-stat">
            <b>{{ ov.stats.tokens_in + ov.stats.tokens_out }}</b><small>Token 合计</small>
          </div>
          <div class="ap-stat"><b>{{ ov.stats.sources }}</b><small>引用来源</small></div>
          <div class="ap-stat">
            <b>{{ ov.stats.feedback.useful }}/{{ ov.stats.feedback.useless }}</b><small>反馈 有用/无用</small>
          </div>
        </div>

        <div class="ap-chips">
          <span class="ap-chip">步数 {{ ov.budgets.max_steps }}</span>
          <span class="ap-chip">Token 上限 {{ ov.budgets.max_tokens }}</span>
          <span class="ap-chip" :class="{ warn: ov.budgets.allow_write }">
            写回 {{ ov.budgets.allow_write ? ov.budgets.write_policy : '关闭' }}
          </span>
          <span class="ap-chip">记忆 {{ ov.budgets.memory_enabled ? '开' : '关' }}</span>
          <span class="ap-chip">检索 {{ ov.capabilities.retrieval?.mode || '—' }}</span>
        </div>

        <section v-if="ov.trend.length" class="ap-sec">
          <h4>近 {{ ov.trend.length }} 天运行 <small>柱高=运行数，琥珀=含降级/失败</small></h4>
          <div class="ap-trend">
            <div v-for="d in ov.trend" :key="d.day" class="ap-trend-col"
                 :title="`${d.day} · ${d.runs} 次 · 降级 ${d.degraded} · 失败 ${d.failed} · P95 ${fmtMs(d.p95)}`">
              <i :class="{ warn: d.degraded || d.failed }"
                 :style="{ height: `${Math.max(6, (d.runs / trendMax) * 100)}%` }" />
              <span>{{ dayLabel(d.day) }}</span>
            </div>
          </div>
        </section>

        <section class="ap-sec">
          <h4>技能 <small>{{ ov.skills.length }}</small></h4>
          <div v-for="s in ov.skills" :key="s.id" class="ap-skill" :title="s.desc">
            <span class="ap-skill-id">{{ s.id }}</span>
            <span v-if="s.writable" class="ap-badge w">可写</span>
            <span class="ap-skill-n">{{ s.tools.length }} 工具</span>
          </div>
        </section>

        <section class="ap-sec">
          <h4>工具 <small>{{ ov.tools.length }}</small></h4>
          <div class="ap-tools">
            <span v-for="t in ov.tools" :key="t.id" class="ap-tool"
                  :class="{ write: t.write, off: !t.enabled }" :title="t.desc">{{ t.id }}</span>
          </div>
        </section>

        <section v-if="ov.top_tools.length" class="ap-sec">
          <h4>最常用工具</h4>
          <div v-for="t in ov.top_tools" :key="t.name" class="ap-bar-row">
            <span class="ap-bar-name">{{ t.name }}</span>
            <span class="ap-bar"><i :style="{ width: `${Math.max(6, (t.count / topMax) * 100)}%` }" /></span>
            <span class="ap-bar-n">{{ t.count }}</span>
          </div>
        </section>

        <section v-if="ov.degraded_reasons.length" class="ap-sec">
          <h4>降级原因</h4>
          <div v-for="d in ov.degraded_reasons" :key="d.reason" class="ap-reason">
            <span>{{ d.reason }}</span><b>{{ d.count }}</b>
          </div>
        </section>

        <p v-if="ov.last_run" class="ap-last">
          最近一次：{{ ov.last_run.at.replace('T', ' ') }} · {{ ov.last_run.status }} · {{ ov.last_run.query || '—' }}
        </p>
        <p v-else class="ap-msg">还没有运行记录。去对话面板问一个问题，这里就会出现数据。</p>
      </template>
    </div>

    <!-- 架构：技术文档式现状 -->
    <div v-else-if="tab === 'arch'" class="ap-body">
      <p v-if="loading && !arch" class="ap-msg">读取中…</p>
      <template v-else-if="arch && ov">
        <div class="ap-doc-head">
          <span>架构现状</span>
          <small>{{ arch.mode === 'real' ? '真实模型' : '离线 demo' }} ·
            {{ arch.generated_at.slice(0, 16).replace('T', ' ') }}</small>
        </div>
        <div class="ap-chips">
          <span v-for="c in scaleChips" :key="c.k" class="ap-chip">{{ c.k }} {{ c.v }}</span>
        </div>

        <section class="ap-sec">
          <h4>七层架构 <small>按职责自外向内</small></h4>
          <div v-for="(l, i) in arch.layers" :key="l.id" class="ap-layer">
            <div class="ap-layer-head">
              <span class="ap-layer-no">{{ i + 1 }}</span>
              <b>{{ l.name }}</b>
              <span v-if="l.id === 'governance'" class="ap-here">本面板</span>
              <span class="ap-st" :class="l.status">{{ stLabel(l.status) }}</span>
            </div>
            <p class="ap-layer-role">{{ l.role }}</p>
            <div v-for="it in l.items" :key="it.name" class="ap-item" :class="it.status">
              <i class="ap-item-dot" />
              <span class="ap-item-name">{{ it.name }}</span>
              <span class="ap-item-note">{{ it.note }}</span>
            </div>
          </div>
        </section>

        <section class="ap-sec">
          <h4>模型与 Prompt <small>路由 / 注册表</small></h4>
          <div class="ap-chips">
            <span class="ap-chip">小模型 {{ arch.model.small_model || '未启用' }}</span>
          </div>
          <div class="ap-route">
            <span v-for="r in arch.model.routes" :key="r.task" class="ap-chip">
              {{ r.task }} → {{ r.mode }}
            </span>
          </div>
          <div v-for="p in arch.model.prompts" :key="`${p.id}@${p.version}`" class="ap-item done">
            <i class="ap-item-dot" />
            <span class="ap-item-name">{{ p.id }}</span>
            <span class="ap-item-note">{{ p.version }} · {{ p.desc }}</span>
          </div>
        </section>

        <section class="ap-sec">
          <h4>技能 × 工具</h4>
          <div class="ap-matrix">
            <table>
              <thead>
                <tr>
                  <th>技能</th>
                  <th v-for="t in ov.tools" :key="t.id" :title="t.id">{{ t.id.slice(0, 2) }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in ov.skill_tools" :key="s.skill">
                  <th :title="s.skill">{{ s.skill }}<em v-if="s.writable">写</em></th>
                  <td v-for="t in ov.tools" :key="t.id">
                    <i class="ap-cell" :class="{ on: s.tools.includes(t.id), w: t.write && s.tools.includes(t.id) }" />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="ap-sec">
          <h4>记忆 / 索引 / 评测</h4>
          <div class="ap-check" :class="{ warn: ov.memory.pending > 0 }">
            <b>{{ ov.memory.pending > 0 ? '!' : '✓' }}</b>
            <span>记忆：待审批 {{ ov.memory.pending }} · 活跃 {{ ov.memory.active }} ·
              失效 {{ ov.memory.invalidated }}</span>
          </div>
          <div class="ap-check" :class="{ warn: ov.index.rebuild_failed > 0 }">
            <b>{{ ov.index.rebuild_failed > 0 ? '!' : '✓' }}</b>
            <span>索引：v{{ ov.index.version }} · {{ ov.index.status }} ·
              {{ ov.index.chunk_total }} 块{{ ov.index.updated_at ? ` · ${ov.index.updated_at.replace('T', ' ')}` : '' }}</span>
          </div>
          <div class="ap-check" :class="{ warn: !ov.eval.has_baseline }">
            <b>{{ ov.eval.has_baseline ? '✓' : '!' }}</b>
            <span v-if="ov.eval.has_baseline">评测基线：{{ ov.eval.metric }} = {{ ov.eval.value }} ·
              容差 {{ ov.eval.tolerance }}</span>
            <span v-else>评测基线：未登记（eval-gate 将 skipped）</span>
          </div>
        </section>

        <section class="ap-sec">
          <h4>存储 <small>{{ fmtBytes(ov.storage.db_bytes) }} · 回收站 {{ ov.storage.trash }}</small></h4>
          <div class="ap-store">
            <span v-for="(n, t) in ov.storage.tables" :key="t">{{ t }} <b>{{ n }}</b></span>
          </div>
        </section>

        <section v-if="ov.guardrails.length || ov.access.total" class="ap-sec">
          <h4>护栏与接入</h4>
          <div v-if="ov.guardrails.length" class="ap-chips">
            <span v-for="g in ov.guardrails" :key="`${g.source}-${g.rule}`" class="ap-chip warn">
              {{ g.rule }} ×{{ g.count }}
            </span>
          </div>
          <div class="ap-store">
            <span>请求 <b>{{ ov.access.total }}</b></span>
            <span>2xx <b>{{ ov.access.by_status['2xx'] || 0 }}</b></span>
            <span>4xx <b>{{ ov.access.by_status['4xx'] || 0 }}</b></span>
            <span>5xx <b>{{ ov.access.by_status['5xx'] || 0 }}</b></span>
          </div>
        </section>

        <section class="ap-sec">
          <h4>处理流程 <small>一次提问的完整链路</small></h4>
          <div v-for="f in arch.flow" :key="f.step" class="ap-flow">
            <span class="ap-flow-no">{{ f.step }}</span>
            <div class="ap-flow-main">
              <div class="ap-flow-title">{{ f.name }} <code>{{ f.where }}</code></div>
              <p>{{ f.desc }}</p>
            </div>
          </div>
        </section>

        <section class="ap-sec">
          <h4>安全设计</h4>
          <div v-for="s in arch.security" :key="s.name" class="ap-doc-item">
            <b>🛡 {{ s.name }}</b>
            <p>{{ s.desc }}</p>
          </div>
        </section>

        <section class="ap-sec">
          <h4>兜底策略</h4>
          <div v-for="s in arch.fallback" :key="s.name" class="ap-doc-item">
            <b>↩ {{ s.name }}</b>
            <p>{{ s.desc }}</p>
          </div>
        </section>
        <p class="ap-foot">状态口径：已落地 / 部分（有实现但覆盖不全）/ 规划（未实现或已决策暂缓）。</p>
      </template>
    </div>

    <!-- 运行记录 -->
    <div v-else-if="tab === 'runs'" class="ap-body">
      <div v-if="!detail" class="ap-filter">
        <select v-model="runStatus" @change="loadRuns">
          <option value="">全部状态</option>
          <option value="ok">ok</option>
          <option value="degraded">degraded</option>
          <option value="failed">failed</option>
        </select>
        <span class="ap-count">共 {{ runTotal }} 条</span>
      </div>

      <template v-if="!detail">
        <p v-if="loading" class="ap-msg">读取中…</p>
        <p v-else-if="!runs.length" class="ap-msg">暂无运行记录。</p>
        <button v-for="r in runs" :key="r.id" class="ap-run" type="button" @click="openRun(r.id)">
          <span class="ap-dot" :class="r.status" />
          <span class="ap-run-q">{{ r.query || '(空查询)' }}</span>
          <span class="ap-run-meta">
            {{ r.skill || 'auto' }} · {{ fmtMs(r.duration_ms) }} ·
            {{ tokens(r).total }} tok
          </span>
          <span class="ap-run-time">{{ r.created_at.slice(5, 16).replace('T', ' ') }}</span>
        </button>
      </template>

      <template v-else>
        <div class="ap-detail-head">
          <button class="ap-back" type="button" @click="detail = null">← 返回</button>
          <span class="ap-dot" :class="detail.run.status" />
          <span class="ap-run-q">{{ detail.run.query || '(空查询)' }}</span>
        </div>
        <p v-if="detailLoading" class="ap-msg">读取中…</p>
        <div class="ap-kv">
          <span>运行</span><b>{{ detail.run.id.slice(0, 12) }}</b>
          <span>会话</span><b>{{ (detail.run.session_id || '—').slice(0, 12) }}</b>
          <span>技能</span><b>{{ detail.run.skill || 'auto' }}</b>
          <span>范围</span><b>{{ detail.run.scope || '—' }}</b>
          <span>模式</span><b>{{ detail.run.mode || '—' }}</b>
          <span>耗时</span><b>{{ fmtMs(detail.run.duration_ms) }}</b>
          <span>Token</span><b>{{ tokens(detail.run).tin }} / {{ tokens(detail.run).tout }}</b>
          <span>来源</span><b>{{ detail.run.source_count }}</b>
        </div>
        <p v-if="detail.run.degraded_reason" class="ap-msg err">降级：{{ detail.run.degraded_reason }}</p>
        <div v-if="detail.run.tool_calls?.length" class="ap-tools">
          <span v-for="(n, i) in detail.run.tool_calls" :key="i" class="ap-tool">{{ n }}</span>
        </div>

        <section class="ap-sec">
          <h4>执行步骤 <small>Trace 时间线</small></h4>
          <div v-for="s in detail.steps" :key="s.seq" class="ap-step" :class="s.status">
            <span class="ap-step-ico">{{ stepIcon(s.kind) }}</span>
            <span class="ap-step-name">{{ s.name }}</span>
            <span class="ap-step-ms">{{ fmtMs(s.duration_ms) }}</span>
            <span v-if="s.detail" class="ap-step-detail">{{ s.detail }}</span>
          </div>
          <p v-if="!detail.steps.length" class="ap-msg">该运行未采集步骤（旧运行）。</p>
        </section>

        <section class="ap-sec">
          <h4>这次回答</h4>
          <div v-for="(m, i) in detail.messages" :key="i" class="ap-msg-row" :class="m.role">
            <span class="ap-role">{{ m.role === 'user' ? '问' : '答' }}</span>
            <p>{{ m.content }}</p>
          </div>
          <p v-if="!detail.messages.length" class="ap-msg">该运行没有可回放的消息。</p>
        </section>

        <section class="ap-sec">
          <h4>这次结果有用吗</h4>
          <input v-model="note" class="ap-note" placeholder="备注（可选，用于后续调优）" maxlength="300" />
          <div class="ap-fb">
            <button class="ap-fb-btn good" :disabled="fbBusy" @click="sendFeedback(true)">👍 有用</button>
            <button class="ap-fb-btn bad" :disabled="fbBusy" @click="sendFeedback(false)">👎 无用</button>
          </div>
        </section>
      </template>
    </div>

    <!-- 活动日志 -->
    <div v-else class="ap-body">
      <div class="ap-filter">
        <select v-model="logKind" @change="loadLogs">
          <option value="">全部类型</option>
          <option value="chat">对话</option>
          <option value="maintenance">管理任务</option>
          <option value="write">写回</option>
          <option value="error">异常</option>
          <option value="system">系统</option>
        </select>
        <span class="ap-count">共 {{ logTotal }} 条</span>
      </div>
      <p v-if="loading" class="ap-msg">读取中…</p>
      <p v-else-if="!logs.length" class="ap-msg">暂无活动日志。</p>
      <div v-for="l in logs" :key="l.id" class="ap-log">
        <div class="ap-log-top">
          <span class="ap-kind">{{ l.kind }}</span>
          <span class="ap-dot" :class="l.status" />
          <span class="ap-log-title">{{ l.title }}</span>
          <span class="ap-run-time">{{ l.ts.slice(5, 16).replace('T', ' ') }}</span>
        </div>
        <p v-if="l.detail" class="ap-log-detail">{{ l.detail }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ap{flex:1;min-height:0;display:flex;flex-direction:column;gap:10px;padding:12px;overflow:hidden}
.ap-head{display:flex;align-items:center;gap:8px}
.ap-title{font-size:13px;font-weight:700;color:var(--ink)}
.ap-pill{font-size:11px;color:var(--ink-3);border:1px solid var(--line);border-radius:99px;padding:2px 9px}
.ap-pill.on{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 35%,transparent)}
.ap-refresh{margin-left:auto;background:transparent;border:1px solid var(--line);border-radius:8px;color:var(--ink-3);cursor:pointer;font-size:12px;padding:3px 9px}
.ap-refresh:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 35%,transparent)}
.ap-tabs{display:flex;gap:6px;border-bottom:1px solid var(--line);padding-bottom:6px}
.ap-tabs button{background:transparent;border:1px solid transparent;border-radius:8px;color:var(--ink-3);font-size:12px;padding:4px 10px;cursor:pointer}
.ap-tabs button.on{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 30%,transparent);background:color-mix(in srgb,var(--brand) 7%,transparent);font-weight:700}
.ap-body{flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;gap:10px}
.ap-msg{font-size:12px;color:var(--ink-3);line-height:1.7;margin:0}
.ap-msg.err{color:#c2453f}
.ap-msg.ok{color:var(--brand)}
.ap-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.ap-stat{border:1px solid var(--line);border-radius:10px;padding:8px 10px;background:var(--surface-3);display:flex;flex-direction:column;gap:2px}
.ap-stat b{font-size:16px;color:var(--ink);font-weight:700}
.ap-stat small{font-size:10.5px;color:var(--ink-3)}
.ap-stat.warn b{color:#c2453f}
.ap-chips{display:flex;flex-wrap:wrap;gap:6px}
.ap-chip{font-size:10.5px;color:var(--ink-2);border:1px solid var(--line);border-radius:99px;padding:2px 8px}
.ap-chip.warn{color:#c2453f;border-color:color-mix(in srgb,#c2453f 30%,transparent)}
.ap-sec{display:flex;flex-direction:column;gap:6px}
.ap-sec h4{margin:0;font-size:11px;color:var(--ink-3);font-weight:600;letter-spacing:.02em}
.ap-sec h4 small{color:var(--ink-3);font-weight:400}
.ap-skill{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--ink-2);padding:4px 6px;border-radius:8px}
.ap-skill:hover{background:var(--surface-2)}
.ap-skill-id{font-weight:650;color:var(--ink)}
.ap-skill-n{margin-left:auto;font-size:10.5px;color:var(--ink-3)}
.ap-badge{font-size:10px;border-radius:99px;padding:0 6px;border:1px solid var(--line)}
.ap-badge.w{color:#c2453f;border-color:color-mix(in srgb,#c2453f 30%,transparent)}
.ap-tools{display:flex;flex-wrap:wrap;gap:5px}
.ap-tool{font-size:10.5px;color:var(--ink-2);border:1px solid var(--line);border-radius:99px;padding:1px 7px}
.ap-tool.write{color:#c2453f;border-color:color-mix(in srgb,#c2453f 30%,transparent)}
.ap-tool.off{opacity:.45;text-decoration:line-through}
.ap-bar-row{display:flex;align-items:center;gap:7px;font-size:11.5px;color:var(--ink-2)}
.ap-bar-name{width:112px;flex-shrink:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ap-bar{flex:1;height:6px;border-radius:99px;background:var(--surface-2);overflow:hidden}
.ap-bar i{display:block;height:100%;border-radius:99px;background:color-mix(in srgb,var(--brand) 55%,transparent)}
.ap-bar-n{width:24px;text-align:right;font-size:10.5px;color:var(--ink-3)}
.ap-reason{display:flex;justify-content:space-between;gap:8px;font-size:11.5px;color:var(--ink-2)}
.ap-reason b{color:var(--ink-3);font-weight:600}
.ap-last{font-size:11px;color:var(--ink-3);margin:0}
.ap-filter{display:flex;align-items:center;gap:8px}
.ap-filter select{font-size:11.5px;color:var(--ink-2);background:var(--surface-3);border:1px solid var(--line);border-radius:8px;padding:3px 8px}
.ap-count{margin-left:auto;font-size:10.5px;color:var(--ink-3)}
.ap-run{display:grid;grid-template-columns:8px 1fr auto;grid-template-rows:auto auto;gap:2px 8px;
  text-align:left;background:transparent;border:1px solid var(--line);border-radius:9px;padding:7px 9px;cursor:pointer}
.ap-run:hover{background:var(--surface-2)}
.ap-dot{width:7px;height:7px;border-radius:99px;background:var(--ink-3);display:inline-block}
.ap-dot.ok{background:#3f9d63}
.ap-dot.degraded{background:#d9a13b}
.ap-dot.failed{background:#c2453f}
.ap-dot.running{background:var(--brand)}
.ap-run-q{grid-column:2;font-size:12px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ap-run-meta{grid-column:2;font-size:10.5px;color:var(--ink-3)}
.ap-run-time{grid-column:3;grid-row:1/3;align-self:center;font-size:10.5px;color:var(--ink-3)}
.ap-detail-head{display:flex;align-items:center;gap:8px}
.ap-back{background:transparent;border:none;color:var(--brand);font-size:12px;cursor:pointer;padding:2px 0}
.ap-kv{display:grid;grid-template-columns:auto 1fr auto 1fr;gap:3px 8px;font-size:11.5px;color:var(--ink-3)}
.ap-kv b{font-weight:600;color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ap-msg-row{display:flex;gap:7px;font-size:11.5px;line-height:1.65;color:var(--ink-2)}
.ap-msg-row p{margin:0;white-space:pre-wrap;word-break:break-word;max-height:180px;overflow:auto}
.ap-role{flex-shrink:0;font-size:10px;color:var(--ink-3);border:1px solid var(--line);border-radius:6px;height:18px;padding:0 5px}
.ap-msg-row.assistant .ap-role{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 30%,transparent)}
.ap-note{font-size:11.5px;background:var(--surface-3);border:1px solid var(--line);border-radius:8px;padding:6px 9px;color:var(--ink-2)}
.ap-fb{display:flex;gap:8px}
.ap-fb-btn{font-size:11.5px;border-radius:8px;padding:4px 12px;cursor:pointer;background:transparent;border:1px solid var(--line);color:var(--ink-2)}
.ap-fb-btn.good:hover{color:#3f9d63;border-color:#3f9d63}
.ap-fb-btn.bad:hover{color:#c2453f;border-color:#c2453f}
.ap-log{border-left:2px solid var(--line);padding:2px 0 2px 9px;display:flex;flex-direction:column;gap:3px}
.ap-log-top{display:flex;align-items:center;gap:6px}
.ap-kind{font-size:10px;color:var(--ink-3);border:1px solid var(--line);border-radius:6px;padding:0 5px}
.ap-log-title{font-size:11.5px;color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ap-log-detail{margin:0;font-size:10.5px;color:var(--ink-3);line-height:1.55}
/* 架构页：技术文档式排版 */
.ap-doc-head{display:flex;align-items:baseline;gap:8px}
.ap-doc-head span{font-size:12.5px;font-weight:700;color:var(--ink)}
.ap-doc-head small{margin-left:auto;font-size:10.5px;color:var(--ink-3)}
.ap-layer{border:1px solid var(--line);border-radius:10px;padding:8px 10px;display:flex;flex-direction:column;gap:5px;background:var(--surface-3)}
.ap-layer-head{display:flex;align-items:center;gap:7px}
.ap-layer-head b{font-size:12px;color:var(--ink);font-weight:700}
.ap-layer-no{width:17px;height:17px;border-radius:99px;background:var(--surface-2);color:var(--ink-3);
  font-size:10px;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.ap-here{margin-left:auto;font-size:9.5px;color:var(--brand);border:1px solid color-mix(in srgb,var(--brand) 30%,transparent);border-radius:99px;padding:0 6px}
.ap-st{margin-left:auto;font-size:9.5px;border-radius:99px;padding:0 6px;border:1px solid var(--line);color:var(--ink-3)}
.ap-layer-head .ap-here + .ap-st{margin-left:4px}
.ap-st.done{color:#3f9d63;border-color:color-mix(in srgb,#3f9d63 35%,transparent)}
.ap-st.partial{color:#b8862f;border-color:color-mix(in srgb,#b8862f 35%,transparent)}
.ap-st.planned{color:var(--ink-3)}
.ap-layer-role{margin:0;font-size:10.5px;color:var(--ink-3);line-height:1.55}
.ap-item{display:grid;grid-template-columns:10px auto 1fr;gap:3px 6px;font-size:11px;align-items:baseline;padding:2px 0;border-top:1px dashed var(--line)}
.ap-item-dot{width:5px;height:5px;border-radius:99px;background:#3f9d63;margin-top:5px}
.ap-item.partial .ap-item-dot{background:#b8862f}
.ap-item.planned .ap-item-dot{background:var(--ink-3);opacity:.5}
.ap-item-name{color:var(--ink-2);font-weight:600;white-space:nowrap}
.ap-item-note{color:var(--ink-3);line-height:1.5}
.ap-flow{display:flex;gap:8px;position:relative;padding-bottom:8px}
.ap-flow:not(:last-child)::before{content:'';position:absolute;left:8px;top:18px;bottom:0;width:1px;background:var(--line)}
.ap-flow-no{width:17px;height:17px;border-radius:99px;flex-shrink:0;background:color-mix(in srgb,var(--brand) 10%,transparent);
  color:var(--brand);font-size:10px;display:flex;align-items:center;justify-content:center;z-index:1}
.ap-flow-main{display:flex;flex-direction:column;gap:2px}
.ap-flow-title{font-size:11.5px;font-weight:650;color:var(--ink-2);display:flex;align-items:baseline;gap:6px;flex-wrap:wrap}
.ap-flow-title code{font-size:9.5px;color:var(--ink-3);background:var(--surface-2);border-radius:4px;padding:0 4px;font-family:var(--mono,monospace)}
.ap-flow-main p{margin:0;font-size:10.5px;color:var(--ink-3);line-height:1.55}
.ap-doc-item{border-left:2px solid var(--line);padding:1px 0 1px 8px}
.ap-doc-item b{font-size:11px;color:var(--ink-2);font-weight:650}
.ap-doc-item p{margin:2px 0 0;font-size:10.5px;color:var(--ink-3);line-height:1.55}
.ap-foot{margin:0;font-size:10px;color:var(--ink-3)}
/* P1/P2 增强：趋势、矩阵、健康、存储、步骤 */
.ap-trend{display:flex;align-items:flex-end;gap:4px;height:52px;padding:2px 0 0}
.ap-trend-col{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:3px}
.ap-trend-col i{display:block;width:100%;max-width:14px;border-radius:3px 3px 0 0;background:color-mix(in srgb,var(--brand) 45%,transparent)}
.ap-trend-col i.warn{background:color-mix(in srgb,#b8862f 70%,transparent)}
.ap-trend-col span{font-size:9px;color:var(--ink-3);white-space:nowrap}
.ap-route{display:flex;flex-wrap:wrap;gap:5px}
.ap-matrix{overflow-x:auto;border:1px solid var(--line);border-radius:8px}
.ap-matrix table{border-collapse:collapse;width:100%;font-size:10px}
.ap-matrix th,.ap-matrix td{padding:3px 4px;text-align:center;color:var(--ink-3);white-space:nowrap;border-bottom:1px solid var(--line)}
.ap-matrix thead th{font-weight:600;color:var(--ink-3);background:var(--surface-2)}
.ap-matrix tbody th{text-align:left;color:var(--ink-2);font-weight:600;position:sticky;left:0;background:var(--surface-3)}
.ap-matrix tbody th em{font-style:normal;font-size:9px;color:#c2453f;margin-left:3px}
.ap-cell{display:inline-block;width:5px;height:5px;border-radius:99px;background:var(--line)}
.ap-cell.on{background:color-mix(in srgb,var(--brand) 60%,transparent)}
.ap-cell.w{background:#c2453f}
.ap-check{display:flex;gap:6px;align-items:flex-start;font-size:10.5px;color:var(--ink-3);line-height:1.5}
.ap-check b{width:14px;flex-shrink:0;color:#3f9d63;text-align:center}
.ap-check.warn b{color:#b8862f}
.ap-store{display:grid;grid-template-columns:repeat(2,1fr);gap:2px 8px;font-size:10px;color:var(--ink-3)}
.ap-store b{color:var(--ink-2);font-weight:600}
.ap-step{display:grid;grid-template-columns:14px 1fr auto;gap:2px 6px;font-size:10.5px;color:var(--ink-2);padding:2px 0;border-bottom:1px dashed var(--line)}
.ap-step-ico{color:var(--ink-3);text-align:center}
.ap-step-name{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ap-step-ms{color:var(--ink-3);font-size:10px}
.ap-step-detail{grid-column:2/4;color:var(--ink-3);font-size:10px}
.ap-step.failed .ap-step-ico,.ap-step.failed .ap-step-ms{color:#c2453f}
.ap-step.pending .ap-step-ico,.ap-step.pending .ap-step-ms{color:#b8862f}
</style>
