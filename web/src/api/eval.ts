// 知识库效果数据化（M5）：健康度快照 + 检索质量指标 + 评估集元信息，全部只读。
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

export type RetrieverName = 'bm25' | 'vector' | 'hybrid'
export type MetricsScore = Record<string, number>
export interface Metrics {
  evaluated: boolean
  queries: number
  per_retriever: Partial<Record<RetrieverName, MetricsScore>>
  note: string | null
}

export interface EvalSetInfo {
  configured: boolean
  path: string | null
  queries: number
  total_relevant_docs: number
}

export const evalApi = {
  health: () => http.get<Health>('/eval/health'),
  metrics: () => http.get<Metrics>('/eval/metrics'),
  evalSet: () => http.get<EvalSetInfo>('/eval/eval-set'),
}