// 知识库效果数据化（M5 / P0）：健康度快照 + 检索质量 + 分层评估 + 评估集引导生成。
import { http } from './client'

export interface HealthIndex {
  version: number
  status: string
  scope: string
  updated_at: string | null
  live_status: string
}
export interface HealthVectors {
  backend: string
  total: number
  compiled: number
  raw_cut: number
  other: number
}
export interface HealthFacts {
  manifest: number
  raw_files: number
  wiki_entries: number
  coverage: number | null
}
export interface HealthGraph { nodes: number; edges: number }
export interface GitStatus {
  enabled: boolean
  repo_exists: boolean
  dirty: boolean
  last_commit?: string | null
  [k: string]: unknown
}
export interface Health {
  index: HealthIndex
  vectors: HealthVectors
  facts: HealthFacts
  fts: { wiki_raw: number }
  graph: HealthGraph
  rebuild: { failed_logs: number }
  git: GitStatus
  eval_set_path: string
}

export type RetrieverName = 'bm25' | 'vector' | 'hybrid' | 'production'
export type MetricsScore = Record<string, number>
export interface Latency { mean: number; p50: number; p95: number; p99: number }

// P0：一次评估运行的完整报告（旧 metrics 字段全部保留）
export interface Metrics {
  evaluated: boolean
  queries: number
  ks?: number[]
  layers?: Record<string, number>
  per_retriever: Partial<Record<RetrieverName, MetricsScore>>
  per_layer?: Record<string, Partial<Record<RetrieverName, MetricsScore>>>
  latency_ms?: Partial<Record<RetrieverName, Latency>>
  note: string | null
}

export interface EvalSetInfo {
  configured: boolean
  path: string | null
  queries: number
  total_relevant_docs: number
  total_gold_chunks?: number
  by_layer?: Record<string, number>
  target?: number
  gap_to_target?: number
  [k: string]: unknown
}

export interface RunReq {
  retrievers?: RetrieverName[]
  ks?: number[]
  layers?: string[]
  trace?: boolean
}

export interface BootstrapResult {
  written: boolean
  reason?: string
  path?: string
  queries?: number
  target?: number
  gap_to_target?: number
  by_layer?: Record<string, number>
  note?: string
}

// 六维质量（P4）：覆盖/新鲜/连通/精度/域内聚/域分离 + 域操作建议
export interface QualityDomain {
  domain_id: string
  name: string
  cohesion?: number
  separation?: number | null
  members?: number
}
export interface QualityDiagnostic {
  level: string
  kind: string
  domain_id: string
  message: string
}
export interface Quality {
  D1_coverage: { value: number | null; raw_files: number; wiki_entries: number }
  D2_freshness: { value: number | null; stale: number; total: number; indexed_at: string | null }
  D3_connectivity: { nodes: number; edges: number; avg_degree: number; island_rate: number; islands: number }
  D4_retrieval: Metrics
  D5_cohesion: { mean: number | null; domains: QualityDomain[]; threshold: number }
  D6_separation: { mean: number | null; domains: QualityDomain[]; threshold: number }
  diagnostics: QualityDiagnostic[]
}

export const evalApi = {
  health: () => http.get<Health>('/eval/health'),
  metrics: () => http.get<Metrics>('/eval/metrics'),
  run: (body: RunReq) => http.post<Metrics>('/eval/run', body),
  quality: () => http.get<Quality>('/eval/quality'),
  evalSet: () => http.get<EvalSetInfo>('/eval/eval-set'),
  bootstrap: (body: { target?: number; force?: boolean }) =>
    http.post<BootstrapResult>('/eval/eval-set/bootstrap', body),
}
