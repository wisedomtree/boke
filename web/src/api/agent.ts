import { http, authHeaders } from './client'
import type { AgentAnswer, SourceRef } from './types'

export interface AskOpts {
  query: string
  scope?: string
  mode?: string
  skill?: 'general_qa' | 'wiki_maintain' | 'summarize' | 'writing' | string
  /** 本轮能力开关（查库 / 联网 / 工具 / 工作流），后端据此收窄工具集 */
  capabilities?: { library?: boolean; web?: boolean; tools?: boolean; workflow?: boolean }
  /** 服务端会话 id：为空则由后端新建，done 事件回传后由前端持久化 */
  sessionId?: string
}

export interface AgentStatus {
  mode: 'real' | 'demo'
  llm: { configured: boolean; model: string; base_url: string }
  embedder: { mode: 'remote' | 'hash'; model: string; dim: number }
}

export interface AgentSessionItem {
  id: string
  title: string
  scope: string
  skill: string
  message_count: number
  last_run_id: string
  created_at: string
  updated_at: string
}

export interface AgentMessageRow {
  id: string
  session_id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  run_id?: string
  trust?: string
  sources: SourceRef[]
  created_at: string
}

export interface AgentRunRow {
  id: string
  trace_id: string
  session_id?: string
  query?: string
  scope?: string
  skill?: string
  mode?: string
  status: string
  trust?: string
  degraded_reason?: string
  token_usage: Record<string, number>
  tool_calls: string[]
  source_count: number
  duration_ms?: number
  created_at: string
}

export interface AgentSessionDetail {
  session: AgentSessionItem
  messages: AgentMessageRow[]
  runs: AgentRunRow[]
}

// ---- Agent 观测（第96轮）：工作台面板数据 ----
export interface AgentToolInfo {
  id: string
  name: string
  desc: string
  write: boolean
  enabled: boolean
}
export interface AgentSkillInfo {
  id: string
  name?: string
  desc: string
  tools: string[]
  writable: boolean
}
export interface AgentOverview {
  window_days: number
  since: string
  capabilities: AgentStatus & { status?: string; retrieval?: Record<string, unknown> }
  skills: AgentSkillInfo[]
  tools: AgentToolInfo[]
  skill_tools: { skill: string; writable: boolean; tools: string[] }[]
  prompts: { id: string; version: string; desc: string }[]
  trend: { day: string; runs: number; degraded: number; failed: number; tokens: number; p95: number | null }[]
  memory: Record<string, number>
  index: {
    version: number; status: string; updated_at: string | null
    chunks: Record<string, number>; chunk_total: number; rebuild_failed: number
  }
  eval: { has_baseline: boolean; metric?: string; value?: number; tolerance?: number; updated_at?: string; error?: string }
  storage: { db_bytes: number; tables: Record<string, number>; trash: number }
  guardrails: { source: string; rule: string; count: number }[]
  access: { total: number; by_status: Record<string, number>; top_paths: { path: string; count: number }[] }
  budgets: {
    max_steps: number; max_tokens: number; write_policy: string
    allow_write: boolean; memory_enabled: boolean; context_enabled: boolean
  }
  stats: {
    sessions: number; runs: number
    status: Record<string, number>
    degraded_rate: number
    latency_ms_avg: number | null
    latency_ms_p95: number | null
    tokens_in: number; tokens_out: number; sources: number
    feedback: { useful: number; useless: number }
  }
  top_tools: { name: string; count: number }[]
  skill_use: { skill: string; count: number }[]
  degraded_reasons: { reason: string; count: number }[]
  activity: Record<string, number>
  last_run: { query: string; status: string; skill: string; at: string } | null
}
export interface AgentActivityItem {
  id: string
  ts: string
  kind: string
  title: string
  detail?: string
  status: string
  run_id?: string
  duration_ms?: number
}
export interface AgentRunStep {
  seq: number
  kind: 'model' | 'tool' | 'confirm'
  name: string
  status: string
  duration_ms: number | null
  detail: string
}
export interface AgentRunDetail {
  run: AgentRunRow
  messages: { role: string; content: string; trust?: string; created_at: string }[]
  steps: AgentRunStep[]
}

// ---- 架构现状（技术文档式） ----
export type ArchStatus = 'done' | 'partial' | 'planned'
export interface ArchItem { name: string; status: ArchStatus; note: string }
export interface ArchLayer {
  id: string
  name: string
  role: string
  status: ArchStatus
  items: ArchItem[]
}
export interface AgentArchitecture {
  generated_at: string
  mode: string
  counts: Record<string, number>
  model: {
    small_model: string
    routes: { task: string; mode: string }[]
    prompts: { id: string; version: string; desc: string }[]
  }
  layers: ArchLayer[]
  flow: { step: number; name: string; where: string; desc: string }[]
  security: { name: string; desc: string }[]
  fallback: { name: string; desc: string }[]
}

export const agentApi = {
  status: () => http.get<AgentStatus>('/ai/status'),

  // ---- 观测面板 ----
  overview: (days = 7) => http.get<AgentOverview>(`/agent/overview${http.qs({ days })}`),
  architecture: () => http.get<AgentArchitecture>('/agent/architecture'),
  runs: (p: { limit?: number; offset?: number; status?: string; skill?: string; days?: number } = {}) =>
    http.get<{ items: AgentRunRow[]; total: number; limit: number; offset: number }>(
      `/agent/runs${http.qs(p as Record<string, unknown>)}`),
  run: (id: string) => http.get<AgentRunDetail>(`/agent/runs/${id}`),
  feedback: (id: string, useful: boolean, note = '') =>
    http.post<{ ok: boolean; useful: boolean }>(`/agent/runs/${id}/feedback`, { useful, note }),
  activity: (p: { kind?: string; status?: string; days?: number; limit?: number; offset?: number } = {}) =>
    http.get<{ items: AgentActivityItem[]; total: number; limit: number; offset: number }>(
      `/agent/activity${http.qs(p as Record<string, unknown>)}`),

  ask: (o: AskOpts) => http.post<AgentAnswer>('/agent/ask', {
    query: o.query, scope: o.scope || 'unified', mode: o.mode || 'balanced',
    skill: o.skill || undefined, stream: false, capabilities: o.capabilities,
    session_id: o.sessionId || undefined,
  }),

  /** 确认/拒绝 confirm 策略下的写操作；拒绝不产生副作用 */
  approve: (p: { name: string; params: Record<string, unknown>; approve: boolean }) =>
    http.post<{ ok: boolean; applied?: boolean; message?: string }>('/agent/ask/approve', p),

  // ---- 服务端会话（P0）：历史列表 / 详情 / 删除 ----
  sessions: (limit = 20, offset = 0) =>
    http.get<{ items: AgentSessionItem[]; total: number }>(
      `/agent/sessions${http.qs({ limit, offset })}`),
  session: (id: string) => http.get<AgentSessionDetail>(`/agent/sessions/${id}`),
  deleteSession: (id: string) => http.del<{ removed: boolean }>(`/agent/sessions/${id}`),

  // SSE 流式：返回可取消流，逐事件回调
  askStream(o: AskOpts, onEvent: (ev: StreamEvent) => void, onDone: () => void, onErr: (e: Error) => void): () => void {
    const ctrl = new AbortController()
    ;(async () => {
      try {
        const res = await fetch('/api/agent/ask/stream', {
          method: 'POST',
          // SSE 走裸 fetch，必须显式带登录令牌，否则作者守卫会返回 401
          headers: { 'Content-Type': 'application/json', ...authHeaders() },
          body: JSON.stringify({
            query: o.query, scope: o.scope || 'unified', mode: o.mode || 'balanced',
            skill: o.skill || undefined, stream: true, capabilities: o.capabilities,
            session_id: o.sessionId || undefined,
          }),
          signal: ctrl.signal,
        })
        if (!res.ok || !res.body) throw new Error(`agent 流式请求失败 ${res.status}`)
        const reader = res.body.getReader()
        const dec = new TextDecoder()
        let buf = ''
        for (;;) {
          const { done, value } = await reader.read()
          if (done) break
          buf += dec.decode(value, { stream: true })
          let idx: number
          while ((idx = buf.indexOf('\n\n')) >= 0) {
            const raw = buf.slice(0, idx)
            buf = buf.slice(idx + 2)
            if (!raw.startsWith('data:')) continue
            const data = raw.slice(5).trim()
            if (data === '[DONE]') { onDone(); return }
            try { onEvent(normalizeStream(JSON.parse(data))) } catch { /* 忽略非法帧 */ }
          }
        }
        onDone()
      } catch (e) {
        if ((e as Error).name !== 'AbortError') onErr(e as Error)
      }
    })()
    return () => ctrl.abort()
  },
}

export type StreamEvent =
  | { type: 'begin'; mode: string; degraded_reason?: string; run_id?: string; session_id?: string; trace_id?: string }
  | { type: 'tool_call'; name: string; params: Record<string, unknown>; result_summary: string; need_approval?: boolean }
  | { type: 'sources'; sources: SourceRef[] }
  | { type: 'delta'; text: string }
  | { type: 'done'; answer: string; sources: SourceRef[]; token_usage: Record<string, number>;
      trust?: 'high' | 'medium' | 'low'; degraded_reason?: string
      run_id?: string; session_id?: string; trace_id?: string }

// 后端事件形如 {event, data}（见 server/ai/agent_service.stream），归一化为扁平 StreamEvent。
type RawStream = { event: string; data?: unknown }
function normalizeStream(raw: RawStream): StreamEvent {
  switch (raw.event) {
    case 'plan_start': {
      const d = (raw.data || {}) as { mode?: string; degraded_reason?: string; run_id?: string; session_id?: string; trace_id?: string }
      return { type: 'begin', mode: d.mode || '', degraded_reason: d.degraded_reason,
        run_id: d.run_id, session_id: d.session_id, trace_id: d.trace_id }
    }
    case 'tool_call': {
      const d = (raw.data || {}) as {
        name: string; params: Record<string, unknown>; result_summary: string; need_approval?: boolean
      }
      return { type: 'tool_call', name: d.name, params: d.params || {},
        result_summary: d.result_summary || '', need_approval: !!d.need_approval }
    }
    case 'sources':
      return { type: 'sources', sources: (raw.data as SourceRef[]) || [] }
    case 'delta':
      return { type: 'delta', text: String(raw.data ?? '') }
    case 'done': {
      const d = (raw.data || {}) as {
        answer?: string; sources?: SourceRef[]; token_usage?: Record<string, number>
        trust?: 'high' | 'medium' | 'low'; degraded_reason?: string
        run_id?: string; session_id?: string; trace_id?: string
      }
      return { type: 'done', answer: d.answer || '', sources: d.sources || [],
        token_usage: d.token_usage || {}, trust: d.trust, degraded_reason: d.degraded_reason,
        run_id: d.run_id, session_id: d.session_id, trace_id: d.trace_id }
    }
    default:
      return { type: 'begin', mode: '' }
  }
}