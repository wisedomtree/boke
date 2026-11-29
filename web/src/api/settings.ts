// 设置中心：AI 设置 / 检索与生成 / 知识编译 运行时配置（后端 settings.json，覆盖环境变量）。
import { http } from './client'

export interface CompileSchema {
  summary_len: number
  tags: 'auto' | 'frontmatter' | 'none'
  links: 'auto' | 'off'
}

// 设置中心重设计：LLM 账号（后端 runtime_settings.llm_keys 持久化，key 不回显明文但回传）
export interface LlmKeyItem {
  id: string
  name: string
  provider: 'demo' | 'doubao' | 'openai'
  baseUrl: string
  key: string
  model: string
  enabled: boolean
}

export interface LlmActiveInfo {
  model: string
  base_url: string
  has_key: boolean
  source: 'runtime' | 'env'
}

export interface LlmKeysResp {
  llm_keys: LlmKeyItem[]
  active?: LlmActiveInfo
  saved?: boolean
}

export interface AgentSettings {
  retrieval_mode: 'fast' | 'balanced' | 'quality'
  top_k: number
  min_score: number
  agent_allow_write: boolean
  temperature: number
  chunk_size: number
  chunk_overlap: number
  embedding_model: string
  schema: CompileSchema
}

// 知识库基础设施（M5）：索引后端 / 重建 / Git 版本化 / 评估集 / 看板开关
export interface InfraSettings {
  vector_backend: 'bruteforce' | 'sqlite_vec'
  rebuild_on_startup: boolean
  rebuild_batch: number
  embed_batch_size: number
  git_enabled: boolean
  git_auto_commit: boolean
  git_ignore: string
  eval_set_path: string
  eval_dashboard: boolean
  open_api_enabled: boolean
  // IM 出站推送（ADR-99）：单向文本消息，默认关闭
  notify_enabled: boolean
  notify_webhook: string
  notify_channel: 'auto' | 'feishu' | 'wecom' | 'generic'
  data_root?: string
}

// 设置中心重设计 G5：检索与生成（retrieve 分组）
export interface ChunkerStrategy {
  id: string
  name: string
  desc: string
  scene: string
  params: { name: string; label: string; type: string; default: number; min: number; max: number; step: number; hint: string }[]
}

export interface RetrieveSettings {
  retrieval_mode: 'fast' | 'balanced' | 'quality'
  top_k: number
  min_score: number
  rrf_k: number
  query_rewrite: boolean
  chunker_strategy: string
  chunker_params: Record<string, number>
  chunk_size: number
  chunk_overlap: number
  embedding_model: string
  embed_batch_size: number
}

export interface CompileSettings {
  compile_advanced: {
    summary_len: number
    tags_min: number
    tags_max: number
    key_points_min: number
    key_points_max: number
    aliases_max: number
    sections_max: number
  }
}

// 设置中心重设计 G4：AI 调用记录 / 连通 / 向量化自检
export interface AiCallLog {
  id: string
  service: 'boke' | 'harness'
  ts: string
  action: string
  status: 'ok' | 'demo' | 'error'
  latency_ms: number | null
  tokens_in: number | null
  tokens_out: number | null
  query: string
  error: string | null
}

export interface ConnectivityResp {
  target: string
  reachable: boolean
  status: string
  reason?: string | null
  code?: number
}

export interface EmbedTestResp {
  ok: boolean
  mode: 'remote' | 'hash'
  model: string
  dim: number
  latency_ms: number
  sample: number[]
}

export interface WikiSchemaManifest {
  fields: { name: string; type: string; required: boolean; constraints: string; desc: string }[]
  example: string
  frontmatter_rules: string
  compile_advanced: Record<string, number>
}

export const settingsApi = {
  getAgent: () => http.get<AgentSettings>('/settings/agent'),
  putAgent: (body: AgentSettings) => http.put<AgentSettings>('/settings/agent', body),
  getKb: () => http.get<InfraSettings>('/settings/kb'),
  putKb: (body: InfraSettings) => http.put<InfraSettings>('/settings/kb', body),
  // IM 出站推送连通性测试（忽略总开关，但要求已配置合法 Webhook）
  testNotify: (text = '') => http.post<{ status: string; channel?: string }>('/settings/notify/test', { text }),
  getLlmKeys: () => http.get<LlmKeysResp>('/settings/ai'),
  putLlmKeys: (body: { llm_keys: LlmKeyItem[] }) => http.put<LlmKeysResp & { saved: boolean }>('/settings/ai', body),
  // G5 检索与生成 + 编译
  getRetrieve: () => http.get<RetrieveSettings>('/settings/retrieve'),
  putRetrieve: (body: RetrieveSettings) => http.put<RetrieveSettings>('/settings/retrieve', body),
  getStrategies: () => http.get<{ strategies: ChunkerStrategy[]; current: string }>('/settings/strategies'),
  getCompile: () => http.get<CompileSettings>('/settings/compile'),
  putCompile: (body: CompileSettings) => http.put<CompileSettings>('/settings/compile', body),
  // G4 AI 调用记录 / 连通 / 向量化
  getAiLogs: (service?: string, limit = 50) => http.get<{ service?: string; logs: AiCallLog[] }>(`/ai/logs?limit=${limit}${service ? `&service=${service}` : ''}`),
  clearAiLogs: (service?: string) => http.del<{ removed: number }>(`/ai/logs${service ? `?service=${service}` : ''}`),
  connectivity: (target = 'deepseek-web') => http.get<ConnectivityResp>(`/ai/connectivity?target=${target}`),
  embedTest: (text: string) => http.post<EmbedTestResp>('/ai/embed-test', { text }),
  getWikiSchema: () => http.get<WikiSchemaManifest>('/llmwiki/schema'),
}