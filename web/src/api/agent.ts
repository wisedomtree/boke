import { http } from './client'
import type { AgentAnswer, SourceRef } from './types'

export interface AskOpts {
  query: string
  scope?: string
  mode?: string
  skill?: 'general_qa' | 'wiki_maintain' | 'summarize' | 'writing' | string
}

export interface AgentStatus {
  mode: 'real' | 'demo'
  llm: { configured: boolean; model: string; base_url: string }
  embedder: { mode: 'remote' | 'hash'; model: string; dim: number }
}

export const agentApi = {
  status: () => http.get<AgentStatus>('/ai/status'),

  ask: (o: AskOpts) => http.post<AgentAnswer>('/agent/ask', {
    query: o.query, scope: o.scope || 'unified', mode: o.mode || 'balanced',
    skill: o.skill || undefined, stream: false,
  }),

  // SSE 流式：返回可取消流，逐事件回调
  askStream(o: AskOpts, onEvent: (ev: StreamEvent) => void, onDone: () => void, onErr: (e: Error) => void): () => void {
    const ctrl = new AbortController()
    ;(async () => {
      try {
        const res = await fetch('/api/agent/ask/stream', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            query: o.query, scope: o.scope || 'unified', mode: o.mode || 'balanced',
            skill: o.skill || undefined, stream: true,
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
  | { type: 'begin'; mode: string }
  | { type: 'tool_call'; name: string; params: Record<string, unknown>; result_summary: string }
  | { type: 'sources'; sources: SourceRef[] }
  | { type: 'delta'; text: string }
  | { type: 'done'; answer: string; sources: SourceRef[]; token_usage: Record<string, number> }

// 后端事件形如 {event, data}（见 server/ai/agent_service.stream），归一化为扁平 StreamEvent。
type RawStream = { event: string; data?: unknown }
function normalizeStream(raw: RawStream): StreamEvent {
  switch (raw.event) {
    case 'plan_start':
      return { type: 'begin', mode: ((raw.data as { mode?: string }) || {}).mode || '' }
    case 'tool_call': {
      const d = (raw.data || {}) as { name: string; params: Record<string, unknown>; result_summary: string }
      return { type: 'tool_call', name: d.name, params: d.params || {}, result_summary: d.result_summary || '' }
    }
    case 'sources':
      return { type: 'sources', sources: (raw.data as SourceRef[]) || [] }
    case 'delta':
      return { type: 'delta', text: String(raw.data ?? '') }
    case 'done':
      return { type: 'done', answer: '', sources: [], token_usage: ((raw.data as { token_usage?: Record<string, number> }) || {}).token_usage || {} }
    default:
      return { type: 'begin', mode: '' }
  }
}