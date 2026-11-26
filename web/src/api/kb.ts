import { http } from './client'
import type { DocListItem, DocOut, DocUpsert } from './types'

export interface TrashItem {
  id: string
  title: string
  kind: string
  category: string
  public: boolean
  rel_path: string
  deleted_at: string
}

export const kbApi = {
  list: (p: { kind?: string; category?: string; tag?: string } = {}) =>
    http.get<DocListItem[]>(`/kb/docs${http.qs(p as Record<string, unknown>)}`),
  get: (id: string) => http.get<DocOut>(`/kb/docs/${id}`),
  create: (body: DocUpsert) => http.post<DocOut>('/kb/docs', body),
  update: (id: string, body: DocUpsert) => http.put<DocOut>(`/kb/docs/${id}`, body),
  remove: (id: string) => http.del<null>(`/kb/docs/${id}`),
  rebuild: () => http.post<{ indexed: number }>('/kb/rebuild-index'),
  openFolder: (id: string) => http.post<{ ok: boolean; path: string }>(`/kb/docs/${id}/open-folder`),
  // C-7 回收站
  listTrash: () => http.get<TrashItem[]>('/kb/trash'),
  restoreTrash: (id: string) => http.post<{ ok: boolean; id: string }>(`/kb/trash/${id}/restore`),
  purgeTrash: (id: string) => http.del<null>(`/kb/trash/${id}`),
  clearTrash: () => http.del<null>('/kb/trash'),
}