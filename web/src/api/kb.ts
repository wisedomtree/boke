import { http } from './client'
import type { DocListItem, DocOut, DocUpsert } from './types'

export const kbApi = {
  list: (p: { kind?: string; category?: string; tag?: string } = {}) =>
    http.get<DocListItem[]>(`/kb/docs${http.qs(p as Record<string, unknown>)}`),
  get: (id: string) => http.get<DocOut>(`/kb/docs/${id}`),
  create: (body: DocUpsert) => http.post<DocOut>('/kb/docs', body),
  update: (id: string, body: DocUpsert) => http.put<DocOut>(`/kb/docs/${id}`, body),
  remove: (id: string) => http.del<null>(`/kb/docs/${id}`),
  rebuild: () => http.post<{ indexed: number }>('/kb/rebuild-index'),
  openFolder: (id: string) => http.post<{ ok: boolean; path: string }>(`/kb/docs/${id}/open-folder`),
}