// Agent 运维层（v2.0 M2）：权限矩阵 / 预算 / 记忆 / 上下文 / 管理任务 / 活动日志。
// 与 /api/ai/capabilities（只读能力清单）配套；写操作只走 /api/ai/ops 白名单。
import { http } from './client'

export type WritePolicy = 'blocked' | 'confirm' | 'auto'
export type TrustLevel = 'high' | 'medium' | 'low'

export interface AgentToolMeta {
  id: string
  name: string
  desc: string
  write: boolean
  enabled: boolean
}

export interface AgentSkillMeta {
  id: string
  desc: string
  tools: string[]
  writable: boolean
}

export interface AgentWorkflowMeta {
  id: string
  name: string
  desc: string
  writable: boolean
}

export interface AgentTrustRule {
  id: 'library' | 'external' | 'inference' | 'none'
  name: string
  desc: string
}

export interface AgentCapabilities {
  mode?: 'real' | 'demo'
  status?: string
  skills: AgentSkillMeta[]
  tools: AgentToolMeta[]
  workflows: AgentWorkflowMeta[]
  trust: AgentTrustRule[]
  writePolicy: WritePolicy
  writePolicies: WritePolicy[]
  defaultSwitches: { library: boolean; web: boolean; tools: boolean; workflow: boolean }
  agent?: {
    langgraph: boolean
    allow_write: boolean
    write_policy: WritePolicy
    max_steps: number
    max_tokens: number
    memory_enabled: boolean
    context_enabled: boolean
  }
}

export interface McpServer {
  name: string
  command: string
  args: string[]
  env: Record<string, string>
  allow: string[]
  timeout: number
  enabled?: boolean
}

export interface AgentOps {
  writePolicy: WritePolicy
  writePolicies: WritePolicy[]
  allowWrite: boolean
  toolsDisabled: string[]
  effectiveTools: Record<string, string[]>
  memory: { enabled: boolean; profileLimit: number }
  context: { enabled: boolean; maxTurns: number; keepTurns: number; maxTokens: number }
  budget: { maxSteps: number; maxTokens: number; retryAttempts: number }
  activity: { retentionDays: number }
  management: { collect_digest?: boolean; kb_inventory?: boolean; wiki_curate?: boolean }
  mcp: { enabled: boolean; servers: McpServer[] }
}

export type AgentOpsPatch = Partial<Pick<AgentOps, 'writePolicy' | 'allowWrite' | 'management'>> & {
  toolsDisabled?: string[]
  memory?: Partial<AgentOps['memory']>
  context?: Partial<AgentOps['context']>
  budget?: Partial<AgentOps['budget']>
  activity?: Partial<AgentOps['activity']>
  mcp?: Partial<AgentOps['mcp']>
}

export interface AgentActivityItem {
  id: string
  ts: string
  kind: 'chat' | 'maintenance' | 'write' | 'error' | 'system'
  title: string
  detail?: string | null
  status: 'ok' | 'degraded' | 'failed'
  run_id?: string | null
  refs?: unknown
  duration_ms?: number | null
}

export interface AgentActivityResp {
  items: AgentActivityItem[]
  total: number
  limit: number
  offset: number
}

export const agentOpsApi = {
  capabilities: () => http.get<AgentCapabilities>('/ai/capabilities'),
  get: () => http.get<AgentOps>('/ai/ops'),
  update: (patch: AgentOpsPatch) => http.put<AgentOps>('/ai/ops', patch),
  activity: (p: { kind?: string; status?: string; limit?: number; offset?: number } = {}) =>
    http.get<AgentActivityResp>(`/ai/activity${http.qs(p as Record<string, unknown>)}`),
  clearActivity: () => http.del<{ removed: number }>('/ai/activity'),
  runJob: (id: string) => http.post<{ ok: boolean; title: string; detail?: string }>(
    `/ai/jobs/${id}/run`, {}, { timeout: 120000 }),
}
