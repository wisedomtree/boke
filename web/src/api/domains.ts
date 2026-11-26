import { http } from './client'

// 域（knowledge-system-blueprint v1.0 / P1）：作者侧整理视图，整路由 require_author。
export type DomainLifecycle = 'candidate' | 'active' | 'deprecated'

export interface DomainItem {
  id: string
  slug: string
  name: string
  summary: string
  color: string
  icon: string
  pinned: boolean
  parent_id: string | null
  merged_into: string | null
  lifecycle: DomainLifecycle
  stability: number
  sort: number
  created_at: string
  updated_at: string
  members: number
  auto_members: number
}

// 域发现候选（P3 由 domain_discovery 产出；未达冷启动门槛时为空）
export interface DomainCandidate {
  id: string
  name: string
  size: number
  cohesion: number
  docs: { id: string; title: string }[]
}

export interface SuggestResult {
  enabled: boolean
  min_docs: number
  allow_llm: boolean
  has_optional_clusterer: boolean
  candidates: DomainCandidate[]
}

export interface DiscoverResult {
  status: 'ok' | 'skipped' | 'error'
  reason?: string
  docs?: number
  clusters?: number
  candidates?: number
  adopted?: number
  duration_ms?: number
}

export interface DomainPatch {
  name?: string
  summary?: string
  color?: string
  icon?: string
  pinned?: boolean
}

export interface DocDomainRef {
  domain_id: string
  name: string
  role: 'primary' | 'secondary' | string
  confidence: number
  source: 'manual' | 'auto' | string
  color: string
  icon: string
}

export interface Backlink {
  doc_id: string | null
  title: string
  anchor: string
}

export const domainApi = {
  list: () => http.get<DomainItem[]>('/domains'),
  create: (body: { name: string; summary?: string; color?: string; icon?: string; pinned?: boolean }) =>
    http.post<DomainItem>('/domains', body),
  update: (id: string, body: DomainPatch) => http.put<DomainItem>(`/domains/${id}`, body),
  remove: (id: string) => http.del<null>(`/domains/${id}`),
  pin: (id: string, pinned = true) => http.post<DomainItem>(`/domains/${id}/pin?pinned=${pinned}`),
  rebuild: () => http.post<{ domains: number; docs: number; tags: number; links: number }>('/domains/rebuild'),
  suggest: () => http.get<SuggestResult>('/domains/suggest'),
  // 显式触发一次域发现（默认零 token、三重节流；force 跳过时间/变化节流）
  discover: (force = false) => http.post<DiscoverResult>(`/domains/discover?force=${force}`, {}),
  // 采纳候选域：候选 → 正式域（沿用候选 id 落事实源，成员提升为人工归属）
  adopt: (id: string) => http.post<DomainItem>(`/domains/${id}/adopt`, {}),
  // 增量归属：未手工归类的条目按相似度归入现存域中心
  assignAuto: () => http.post<{ assigned: number; scanned: number }>('/domains/assign', {}),
  docDomains: (docId: string) => http.get<DocDomainRef[]>(`/domains/doc/${docId}`),
  assign: (docId: string, body: { domain: string; domains: string[] }) =>
    http.post<DocDomainRef[]>(`/domains/doc/${docId}/assign`, body),
  backlinks: (docId: string) => http.get<Backlink[]>(`/domains/doc/${docId}/backlinks`),
}
