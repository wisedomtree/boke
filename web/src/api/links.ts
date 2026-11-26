import { http } from './client'

// 双向链接（knowledge-system-blueprint v1.0 / P2）：作者侧整理视图，整路由 require_author。
export interface BacklinkItem {
  doc_id: string | null   // 引用方条目；链接已解析时非空
  title: string           // 引用方标题
  anchor: string          // 引用处文本（即 [[标题]] 里的标题）
}

export interface OutLinkItem {
  title: string           // 引用目标标题
  doc_id: string | null   // 为空 = 悬空（目标尚不存在，属「待创建」）
}

export interface DanglingItem {
  title: string
  count: number
}

export const linksApi = {
  backlinks: (docId: string) => http.get<BacklinkItem[]>(`/links/backlinks?doc_id=${encodeURIComponent(docId)}`),
  outlinks: (docId: string) => http.get<OutLinkItem[]>(`/links/outlinks?doc_id=${encodeURIComponent(docId)}`),
  dangling: () => http.get<DanglingItem[]>('/links/dangling'),
}
