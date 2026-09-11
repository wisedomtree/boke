import { http } from './client'

export interface ShowcaseProject {
  id: string
  name: string
  github: string
  has_html: boolean
  html_url: string
  downloads: { name: string; url: string }[]
}

export interface ShowcaseUpsert {
  id?: string
  name: string
  github: string
}

export const showcaseApi = {
  list: () => http.get<ShowcaseProject[]>('/showcase'),
  upsert: (body: ShowcaseUpsert) => http.post<ShowcaseProject>('/showcase', body),
  remove: (id: string) => http.del<{ ok: boolean }>(`/showcase/${id}`),
  uploadHtml: (id: string, file: File | Blob) => http.upload<ShowcaseProject>(`/showcase/${id}/html`, file, 'file'),
  uploadDownload: (id: string, file: File | Blob) => http.upload<ShowcaseProject>(`/showcase/${id}/download`, file, 'file'),
  removeDownload: (id: string, name: string) => http.del<{ ok: boolean }>(`/showcase/${id}/download/${encodeURIComponent(name)}`),
}