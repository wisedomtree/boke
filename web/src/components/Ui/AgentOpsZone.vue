<script setup lang="ts">
// 设置中心 · Agent 运维（v2.0 M3）：权限矩阵 / 默认能力 / 记忆与上下文 / 预算 / 管理任务 / 活动日志。
// 只读写后端运维端点，不在这里推断 Agent 行为；能力清单与运行状态同源，避免两处描述漂移。
import { computed, onMounted, ref } from 'vue'
import {
  agentOpsApi,
  type AgentActivityItem,
  type AgentCapabilities,
  type AgentOps,
  type AgentOpsPatch,
  type McpServer,
} from '@/api/agentOps'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const ops = ref<AgentOps | null>(null)
const caps = ref<AgentCapabilities | null>(null)
const activity = ref<AgentActivityItem[]>([])
const activityTotal = ref(0)
const activityKind = ref('')
const loading = ref(true)
const saving = ref(false)
const savingJob = ref('')
const note = ref('')
const errorMsg = ref('')
// MCP 服务器配置以 JSON 文本编辑：保序、可粘贴，提交前本地解析校验
const mcpText = ref('[]')
const mcpNote = ref('')

const toolMeta = computed(() => new Map((caps.value?.tools ?? []).map((t) => [t.id, t])))
const writeLocked = computed(() => !ops.value?.allowWrite || ops.value?.writePolicy === 'blocked')
// 异常摘要直接取活动日志里非 ok 的记录，不再单独落 error 行（一次运行只留一条）
const recentIssues = computed(() => activity.value.filter((a) => a.status !== 'ok').slice(0, 3))

const JOB_META: { id: 'collect_digest' | 'kb_inventory' | 'wiki_curate'; t: string; d: string }[] = [
  { id: 'collect_digest', t: '收集归纳', d: '读取收集箱，分批摘要并归并主题' },
  { id: 'kb_inventory', t: '入库盘点', d: '盘点未入 LLMwiki / 未编译的文档' },
  { id: 'wiki_curate', t: '词条整理', d: '整理 LLMwiki 词条的重复与孤立项' },
]

const KIND_LABEL: Record<string, string> = {
  chat: '对话', maintenance: '管理', write: '写回', error: '异常', system: '系统',
}

function fmtTs(ts: string): string {
  const d = new Date(ts)
  if (Number.isNaN(d.getTime())) return ts
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}-${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`
}

async function load() {
  loading.value = true
  errorMsg.value = ''
  try {
    const [o, c] = await Promise.all([agentOpsApi.get(), agentOpsApi.capabilities()])
    ops.value = o
    syncMcpText()
    caps.value = c
  } catch {
    errorMsg.value = '读取运维设置失败，请确认后端在线'
  } finally {
    loading.value = false
  }
}

async function loadActivity() {
  try {
    const r = await agentOpsApi.activity({
      kind: activityKind.value || undefined, limit: 40,
    })
    activity.value = r.items
    activityTotal.value = r.total
  } catch {
    activity.value = []
    activityTotal.value = 0
  }
}

async function save(patch: AgentOpsPatch) {
  saving.value = true
  errorMsg.value = ''
  try {
    ops.value = await agentOpsApi.update(patch)
    note.value = '已保存'
    window.setTimeout(() => { if (note.value === '已保存') note.value = '' }, 1800)
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : '保存失败'
    await load()
  } finally {
    saving.value = false
  }
}

function pickPolicy(p: AgentOps['writePolicy']) {
  if (ops.value) void save({ writePolicy: p })
}

function toggleAllowWrite() {
  if (ops.value) void save({ allowWrite: !ops.value.allowWrite })
}

function toggleTool(id: string) {
  if (!ops.value) return
  const set = new Set(ops.value.toolsDisabled)
  if (set.has(id)) set.delete(id)
  else set.add(id)
  void save({ toolsDisabled: [...set] })
}

function setMemory(patch: Partial<AgentOps['memory']>) {
  if (ops.value) void save({ memory: { ...ops.value.memory, ...patch } })
}

function setContext(patch: Partial<AgentOps['context']>) {
  if (ops.value) void save({ context: { ...ops.value.context, ...patch } })
}

function syncMcpText() {
  mcpText.value = JSON.stringify(ops.value?.mcp.servers ?? [], null, 2)
}

function setMcpEnabled(v: boolean) {
  if (ops.value) void save({ mcp: { enabled: v, servers: ops.value.mcp.servers } })
}

async function saveMcpServers() {
  if (!ops.value) return
  let parsed: unknown
  try {
    parsed = JSON.parse(mcpText.value || '[]')
  } catch {
    mcpNote.value = 'JSON 解析失败，请检查格式'
    return
  }
  if (!Array.isArray(parsed)) {
    mcpNote.value = '服务器配置必须是数组'
    return
  }
  mcpNote.value = ''
  await save({ mcp: { enabled: ops.value.mcp.enabled, servers: parsed as McpServer[] } })
  syncMcpText()
  mcpNote.value = errorMsg.value ? '' : '已保存'
}

function setBudget(patch: Partial<AgentOps['budget']>) {
  if (ops.value) void save({ budget: { ...ops.value.budget, ...patch } })
}

function setRetention(v: number) {
  if (ops.value) void save({ activity: { retentionDays: v } })
}

function toggleJob(id: 'collect_digest' | 'kb_inventory' | 'wiki_curate') {
  if (!ops.value) return
  void save({ management: { ...ops.value.management, [id]: !ops.value.management[id] } })
}

async function runJob(id: string) {
  savingJob.value = id
  errorMsg.value = ''
  try {
    const r = await agentOpsApi.runJob(id)
    note.value = r.title || '已完成'
    await loadActivity()
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : '执行失败'
  } finally {
    savingJob.value = ''
  }
}

async function clearActivity() {
  if (!confirm('清空 Agent 活动日志？技术调用明细（AI 调用记录）不受影响。')) return
  try {
    await agentOpsApi.clearActivity()
    activity.value = []
    activityTotal.value = 0
    ui.toast('活动日志已清空')
  } catch {
    ui.toast('清空失败')
  }
}

async function changeKind() {
  await loadActivity()
}

onMounted(async () => {
  await load()
  await loadActivity()
})
</script>

<template>
  <div class="ops-zone">
    <div class="ops-head">
      <span class="capsule" :class="caps?.mode === 'real' ? 'ok' : 'warn'">
        {{ caps?.mode === 'real' ? '真实模型' : '离线演示' }}
      </span>
      <span class="ops-sub">
        写策略 {{ ops?.writePolicy ?? '—' }} · 工具 {{ caps?.tools.length ?? 0 }} 个
        · {{ caps?.skills.length ?? 0 }} 个技能
      </span>
      <span class="ops-spacer" />
      <span v-if="saving" class="ops-note">保存中…</span>
      <span v-else-if="note" class="ops-note ok">{{ note }}</span>
      <span v-else-if="errorMsg" class="ops-note warn">{{ errorMsg }}</span>
    </div>

    <div v-if="loading" class="set-hint">读取运维设置…</div>

    <template v-else-if="ops">
      <!-- 1. 权限矩阵 -->
      <div class="sp-block">
        <div class="spb-t">权限矩阵</div>
        <div class="set-row">
          <span class="set-t">允许写回总闸</span>
          <button class="switch" :class="{ on: ops.allowWrite }" @click="toggleAllowWrite"><i /></button>
        </div>
        <div class="seg ops-seg">
          <button v-for="p in ops.writePolicies" :key="p" class="seg-btn"
            :class="{ active: ops.writePolicy === p }" @click="pickPolicy(p)">
            <span class="seg-t">{{ p === 'blocked' ? '禁止' : p === 'confirm' ? '需确认' : '自动执行' }}</span>
            <small class="seg-d">
              {{ p === 'blocked' ? '写工具不下发' : p === 'confirm' ? '排队待确认，拒绝无副作用' : '直接执行写操作' }}
            </small>
          </button>
        </div>
        <div class="ops-tools">
          <div v-for="t in caps?.tools ?? []" :key="t.id" class="ops-tool"
            :class="{ off: ops.toolsDisabled.includes(t.id), locked: t.write && writeLocked }">
            <div class="ops-tool-bd">
              <b>{{ t.name }}</b>
              <small>{{ t.desc }}</small>
            </div>
            <span v-if="t.write" class="ops-tag">写</span>
            <span v-if="t.write && writeLocked" class="ops-tag warn">受总闸/策略限制</span>
            <button class="switch sm" :class="{ on: !ops.toolsDisabled.includes(t.id) }"
              :title="ops.toolsDisabled.includes(t.id) ? '启用' : '停用'"
              @click="toggleTool(t.id)"><i /></button>
          </div>
        </div>
        <div class="set-hint">
          工具停用只收窄当前技能已声明的子集；写工具在「禁止」或总闸关闭时不会进入工具集。
        </div>
      </div>

      <!-- 2. 默认能力 -->
      <div class="sp-block">
        <div class="spb-t">默认能力（首轮对话）</div>
        <div class="ops-defaults">
          <span class="capsule" :class="caps?.defaultSwitches.library ? 'ok' : 'warn'">
            查库 {{ caps?.defaultSwitches.library ? '开' : '关' }}
          </span>
          <span class="capsule" :class="caps?.defaultSwitches.web ? 'ok' : 'warn'">
            联网 {{ caps?.defaultSwitches.web ? '开' : '关' }}
          </span>
          <span class="capsule" :class="caps?.defaultSwitches.tools ? 'ok' : 'warn'">
            工具 {{ caps?.defaultSwitches.tools ? '开' : '关' }}
          </span>
          <span class="capsule" :class="caps?.defaultSwitches.workflow ? 'ok' : 'warn'">
            工作流 {{ caps?.defaultSwitches.workflow ? '开' : '关' }}
          </span>
        </div>
        <div class="ops-trust">
          <div v-for="t in caps?.trust ?? []" :key="t.id" class="ops-trust-item">
            <span class="ops-trust-k" :class="t.id">{{ t.name }}</span>
            <small>{{ t.desc }}</small>
          </div>
        </div>
        <div class="set-hint">默认值由后端能力清单下发，可在每轮对话内临时切换；默认不联网、不自动跑工作流。</div>
      </div>

      <!-- 3. 记忆与上下文 -->
      <div class="sp-block">
        <div class="spb-t">记忆与上下文</div>
        <div class="set-row">
          <span class="set-t">长期记忆注入</span>
          <button class="switch" :class="{ on: ops.memory.enabled }"
            @click="setMemory({ enabled: !ops.memory.enabled })"><i /></button>
        </div>
        <label class="fld"><span>档案块上限（字符）</span>
          <input type="number" min="0" max="8000" step="100" :value="ops.memory.profileLimit"
            @change="setMemory({ profileLimit: Number(($event.target as HTMLInputElement).value) })" />
        </label>
        <div class="ops-divider" />
        <div class="set-row">
          <span class="set-t">多轮上下文</span>
          <button class="switch" :class="{ on: ops.context.enabled }"
            @click="setContext({ enabled: !ops.context.enabled })"><i /></button>
        </div>
        <div class="ops-grid">
          <label class="fld"><span>保留轮数</span>
            <input type="number" min="2" max="40" :value="ops.context.maxTurns"
              @change="setContext({ maxTurns: Number(($event.target as HTMLInputElement).value) })" />
          </label>
          <label class="fld"><span>压缩后保留</span>
            <input type="number" min="0" max="40" :value="ops.context.keepTurns"
              @change="setContext({ keepTurns: Number(($event.target as HTMLInputElement).value) })" />
          </label>
          <label class="fld"><span>token 上限</span>
            <input type="number" min="1000" max="32000" step="1000" :value="ops.context.maxTokens"
              @change="setContext({ maxTokens: Number(($event.target as HTMLInputElement).value) })" />
          </label>
        </div>
        <div class="set-hint">上下文压缩在前端会话层执行；服务端只注入最近「压缩后保留」轮原文，更早内容折叠为提示。</div>
      </div>

      <!-- 4. 外部工具（MCP） -->
      <div class="sp-block">
        <div class="spb-t">外部工具（MCP）</div>
        <div class="set-row">
          <span class="set-t">只读 MCP Client</span>
          <button class="switch" :class="{ on: ops.mcp.enabled }"
            @click="setMcpEnabled(!ops.mcp.enabled)"><i /></button>
        </div>
        <div class="set-hint">仅连接本地 stdio 服务器；默认只暴露声明「只读」的工具，写回类工具不会进入 Agent。</div>
        <label class="fld"><span>服务器配置（JSON 数组）</span>
          <textarea v-model="mcpText" class="ops-json" rows="6" spellcheck="false"
            placeholder='[{"name":"files","command":"npx","args":["-y","@modelcontextprotocol/server-filesystem","D:/data"]}]' />
        </label>
        <div class="ops-mcp-actions">
          <button class="btn btn-ghost btn-sm" :disabled="saving" @click="saveMcpServers">保存服务器</button>
          <small v-if="mcpNote" class="set-hint">{{ mcpNote }}</small>
        </div>
        <div class="set-hint">name/command 必填；args/env/allow/timeout(1–60s) 可选。allow 为空时只启用只读工具，填写后严格按名单启用（请确认均为只读）。</div>
      </div>

      <!-- 5. 预算 -->
      <div class="sp-block">
        <div class="spb-t">工具与预算</div>
        <div class="ops-grid">
          <label class="fld"><span>步数上限</span>
            <input type="number" min="1" max="20" :value="ops.budget.maxSteps"
              @change="setBudget({ maxSteps: Number(($event.target as HTMLInputElement).value) })" />
          </label>
          <label class="fld"><span>token 预算</span>
            <input type="number" min="1000" max="32000" step="1000" :value="ops.budget.maxTokens"
              @change="setBudget({ maxTokens: Number(($event.target as HTMLInputElement).value) })" />
          </label>
          <label class="fld"><span>重试次数</span>
            <input type="number" min="0" max="3" :value="ops.budget.retryAttempts"
              @change="setBudget({ retryAttempts: Number(($event.target as HTMLInputElement).value) })" />
          </label>
        </div>
        <div class="set-hint">达到步数或 token 上限会提前收尾并标注原因；仅只读依赖错误自动重试，写操作不重试。</div>
      </div>

      <!-- 6. 管理任务 -->
      <div class="sp-block">
        <div class="spb-t">管理任务</div>
        <div v-for="j in JOB_META" :key="j.id" class="ops-job">
          <div class="ops-tool-bd">
            <b>{{ j.t }}</b>
            <small>{{ j.d }}</small>
          </div>
          <button class="btn btn-ghost ops-run" :disabled="savingJob === j.id"
            @click="runJob(j.id)">{{ savingJob === j.id ? '执行中…' : '立即执行' }}</button>
          <button class="switch sm" :class="{ on: !!ops.management[j.id] }"
            :title="ops.management[j.id] ? '停用' : '启用'"
            @click="toggleJob(j.id)"><i /></button>
        </div>
        <div class="set-hint">任务产物默认写为私有记录草稿（public=false），不自动公开或进入 LLMwiki。</div>
      </div>

      <!-- 6. 活动日志与最近异常 -->
      <div class="sp-block">
        <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
          <span>活动日志（{{ activityTotal }}）</span>
          <button class="btn btn-ghost btn-sm" :disabled="!activity.length" @click="clearActivity">
            <Icon name="close" :size="12" />清空
          </button>
        </div>
        <div class="ops-logbar">
          <select v-model="activityKind" @change="changeKind">
            <option value="">全部类型</option>
            <option value="chat">对话</option>
            <option value="maintenance">管理</option>
            <option value="write">写回</option>
            <option value="error">异常</option>
            <option value="system">系统</option>
          </select>
          <label class="ops-ret">保留
            <input type="number" min="7" max="365" :value="ops.activity.retentionDays"
              @change="setRetention(Number(($event.target as HTMLInputElement).value))" /> 天
          </label>
        </div>
        <div v-if="recentIssues.length" class="ops-issues">
          <div class="ops-issues-t">最近异常（{{ recentIssues.length }}）</div>
          <div v-for="a in recentIssues" :key="'e' + a.id" class="ops-item">
            <span class="ops-dot" :class="a.status" />
            <div class="ops-item-bd">
              <b>{{ a.title }}</b>
              <small>{{ a.detail || (a.status === 'degraded' ? '已降级完成' : '执行失败') }}</small>
            </div>
            <span class="ops-item-side">{{ fmtTs(a.ts) }}</span>
          </div>
        </div>
        <div class="set-hint">
          降级链：连接异常 → 只读重试 → 离线兜底；权限错误直接中止；预算超限提前收尾并标注原因。
        </div>
        <div v-if="!activity.length" class="set-hint">暂无活动记录。对话、管理任务与写回会各记一条。</div>
        <div v-else class="ops-list">
          <div v-for="a in activity" :key="a.id" class="ops-item">
            <span class="ops-dot" :class="a.status" />
            <div class="ops-item-bd">
              <b>{{ a.title }}</b>
              <small>{{ KIND_LABEL[a.kind] || a.kind }}<template v-if="a.detail"> · {{ a.detail }}</template></small>
            </div>
            <span class="ops-item-side">{{ fmtTs(a.ts) }}</span>
          </div>
        </div>
      </div>
    </template>

    <div v-else class="set-hint">{{ errorMsg || '暂无运维数据' }}</div>
  </div>
</template>

<style scoped>
.ops-zone{display:flex;flex-direction:column;gap:2px}
.ops-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:2px 2px 8px}
.ops-sub{font-size:11px;color:var(--ink-3)}
.ops-spacer{flex:1}
.ops-note{font-size:11px;color:var(--ink-3)}
.ops-note.ok{color:color-mix(in srgb,var(--mint) 60%,#0B1020)}
.ops-note.warn{color:var(--warn,#B45309)}
.capsule{display:inline-flex;align-items:center;padding:3px 9px;border-radius:99px;font-size:10px;font-weight:700;background:rgba(30,32,50,.07);color:var(--ink-2)}
.capsule.ok{background:color-mix(in srgb,var(--mint) 12%,transparent);color:color-mix(in srgb,var(--mint) 58%,#0B1020)}
.capsule.warn{background:rgba(255,159,10,.14);color:#B2500A}
.ops-seg{margin-bottom:8px}
.ops-tools{display:flex;flex-direction:column;gap:6px;margin-top:8px}
.ops-tool,.ops-job{display:flex;align-items:center;gap:8px;padding:7px 9px;border:1px solid var(--line);border-radius:9px}
.ops-tool.off{opacity:.55}
.ops-tool.locked{border-style:dashed}
.ops-tool-bd{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.ops-tool-bd b{font-size:11.5px;color:var(--ink)}
.ops-tool-bd small{font-size:10px;color:var(--ink-3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ops-tag{font-size:9px;font-weight:700;padding:1px 6px;border-radius:99px;background:rgba(30,32,50,.07);color:var(--ink-3);flex-shrink:0}
.ops-tag.warn{background:rgba(255,159,10,.14);color:#B2500A}
.switch.sm{transform:scale(.86);transform-origin:center}
.ops-defaults{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
.ops-trust{display:flex;flex-direction:column;gap:4px}
.ops-trust-item{display:flex;gap:8px;align-items:baseline;font-size:10.5px;color:var(--ink-3)}
.ops-trust-k{flex:0 0 56px;font-weight:700;color:var(--ink-2)}
.ops-trust-k.library{color:color-mix(in srgb,var(--mint) 55%,#0B1020)}
.ops-trust-k.external{color:#B2500A}
.ops-trust-k.inference{color:#7C3AED}
.ops-divider{height:1px;background:var(--line);margin:8px 0}
.ops-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:8px}
.ops-json{width:100%;box-sizing:border-box;min-height:112px;padding:8px 10px;border:1px solid var(--line);border-radius:9px;background:var(--bg);color:var(--fg);font-family:ui-monospace,Consolas,monospace;font-size:11.5px;line-height:1.55;resize:vertical}
.ops-mcp-actions{display:flex;align-items:center;gap:8px;margin-top:6px}
.ops-job .ops-run{flex-shrink:0;padding:4px 9px;font-size:10.5px}
.ops-logbar{display:flex;align-items:center;gap:10px;margin:6px 0 8px}
.ops-logbar select{border:1px solid var(--line);background:var(--surface-2);color:var(--ink);border-radius:7px;padding:4px 8px;font-size:11px}
.ops-ret{display:inline-flex;align-items:center;gap:5px;font-size:10.5px;color:var(--ink-3)}
.ops-ret input{width:58px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink);border-radius:6px;padding:3px 6px;font-size:11px}
.ops-list{display:flex;flex-direction:column;gap:5px;margin-top:6px;max-height:260px;overflow:auto}
.ops-item{display:flex;gap:8px;align-items:flex-start;padding:6px 9px;border:1px solid var(--line);border-radius:8px}
.ops-dot{width:7px;height:7px;border-radius:50%;margin-top:5px;flex-shrink:0;background:color-mix(in srgb,var(--mint) 55%,#0B1020)}
.ops-dot.degraded{background:#F59E0B}
.ops-dot.failed{background:#EF4444}
.ops-item-bd{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.ops-item-bd b{font-size:11px;color:var(--ink);font-weight:600}
.ops-item-bd small{font-size:10px;color:var(--ink-3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ops-item-side{font-size:10px;color:var(--ink-3);flex-shrink:0}
.ops-issues{margin-top:10px;padding-top:8px;border-top:1px dashed var(--line);display:flex;flex-direction:column;gap:5px}
.ops-issues-t{font-size:10.5px;font-weight:700;color:var(--ink-2)}
.btn-sm{padding:5px 10px;font-size:11px;border-radius:7px}
</style>
