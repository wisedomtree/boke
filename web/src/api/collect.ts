import { http } from './client'
import type { CollectFile } from './types'

export interface CollectPreview {
  path: string
  name: string
  format: string
  text: string
  preview: boolean
}

export const collectApi = {
  list: () => http.get<CollectFile[]>('/kb/collect'),
  content: (path: string) =>
    http.get<CollectPreview>(`/kb/collect/content${http.qs({ path })}`),
  upload: (file: File | Blob) => http.upload<CollectFile>('/kb/collect/upload', file, 'file'),
  addWebClip: (url: string, title: string = '') =>
    http.post<CollectFile>('/kb/collect/web', { url, title }),
  importToKb: (path: string, title: string = '') =>
    http.post<{ id: string; title: string }>('/kb/collect/import', { path, title }),
  importToWiki: (path: string) =>
    http.post<{ status: string; chunk_count: number; wiki_title: string }>('/kb/collect/to-wiki', { path, title: '' }),
}
