// 工作台 API：作者专属。外部内容只读，写回仅“保存为记录草稿”。
import { authToken, http } from './client'

export interface TrendingItem {
  owner: string
  repo: string
  full_name: string
  url: string
  description: string
  language: string
  stars_today: number
}

export interface TrendingResp {
  items: TrendingItem[]
  language: string
  since: string
  fetched_at: string
  source_url: string
}

export interface RepoFile {
  name: string
  type: string
  size: number
}

export interface RepoDetail {
  full_name: string
  url: string
  description: string
  stars: number
  forks: number
  language: string
  topics: string[]
  readme: string
  files: RepoFile[]
  fetched_at: string
}

export interface PageExtract {
  url: string
  final_url: string
  title: string
  text: string
  truncated: boolean
  fetched_at: string
}

export interface WorkSource {
  source_type?: string
  source_id?: string
  source_path?: string
  source_content?: string
  kind?: string
  score?: number
}

export interface WorkAnswer {
  answer: string
  sources: WorkSource[]
  external: { url: string; title: string; fetched_at: string } | null
  trusted: boolean
}

export interface DraftOut {
  id: string
  title: string
  kind: string
  public: boolean
  path: string
}

/** 例行简报（P2-6）：后端缓存产物，查看不触发抓取与 AI 调用 */
export interface Briefing {
  date: string
  language: string
  generated_at: string
  source_url: string
  items: TrendingItem[]
}

export interface BriefingIndex {
  items: { date: string }[]
  enabled: boolean
  time: string
}

/** 工作台个人化偏好（ADR-102）：随账号同步；会话布局仍在浏览器本地 */
export interface WorkbenchPrefsDTO {
  pinned: string[]
  desktop: { key: string; x: number; y: number }[]
  favorites: { id: string; title: string; url: string; icon: string }[]
  apps: Record<string, { title: string; icon: string }>
  wallpaper: { kind: string; pattern: string; src: string; dim: number }
}

export const workbenchApi = {
  trending: (language = '', since: 'daily' | 'weekly' | 'monthly' = 'daily', limit = 20) =>
    http.get<TrendingResp>(`/workbench/trending${http.qs({ language, since, limit })}`),
  repo: (fullName: string) =>
    http.get<RepoDetail>(`/workbench/repo${http.qs({ full_name: fullName })}`),
  page: (url: string) => http.post<PageExtract>('/workbench/page', { url }, { timeout: 30000 }),
  ask: (question: string, context?: { url: string; title: string; text: string; fetched_at: string }) =>
    http.post<WorkAnswer>('/workbench/ask', { question, context }, { timeout: 60000 }),
  draft: (payload: { title: string; content: string; source_url?: string; fetched_at?: string }) =>
    http.post<DraftOut>('/workbench/draft', payload),
  briefings: (limit = 14) => http.get<BriefingIndex>(`/workbench/briefings${http.qs({ limit })}`),
  briefing: (day: string) => http.get<Briefing>(`/workbench/briefings/${day}`),
  runBriefing: (day: string) => http.post<Briefing>(`/workbench/briefings/${day}/run`, {}),
  getPrefs: () => http.get<{ prefs: WorkbenchPrefsDTO | null }>('/workbench/prefs'),
  putPrefs: (prefs: WorkbenchPrefsDTO) => http.put<{ prefs: WorkbenchPrefsDTO }>('/workbench/prefs', prefs),
}

/** 带 Authorization 下载 zip（浏览器原生 <a> 无法设置请求头）。 */
export async function downloadExport(scope: string): Promise<void> {
  const res = await fetch(`/api/export/${scope}.zip`, {
    headers: authToken() ? { Authorization: `Bearer ${authToken()}` } : {},
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    const detail = data?.detail
    const msg = typeof detail === 'string' ? detail : detail?.message
    throw new Error(msg || `导出失败(${res.status})`)
  }
  const blob = await res.blob()
  const name = `boke-${scope}.zip`
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}
