import { http } from './client'
import type { WikiDoc } from './types'

export interface WikiEntry { title: string; content: string }

export interface LedgerRecord { id: string; title: string; folder: string; public: boolean; in_wiki: boolean; compiled: boolean; wiki_name: string }
export interface LedgerCollect { path: string; name: string; format: string; in_wiki: boolean; compiled: boolean; wiki_name: string }
export interface Ledger { records: LedgerRecord[]; collects: LedgerCollect[] }

export interface WikiChunkRef { chunk_id: string; source_path: string; content: string }
export interface WikiRelated { doc_id: string; title: string; score: number }
export interface WikiDetail {
  id: string
  name: string
  wiki_title: string
  status: string
  compiled: boolean
  chunk_count: number
  compiled_at: string
  chunks: WikiChunkRef[]
  related: WikiRelated[]
  confidence: number | null
}

export const wikiApi = {
  docs: () => http.get<WikiDoc[]>('/llmwiki/docs'),
  detail: (id: string) => http.get<WikiDetail>(`/llmwiki/docs/${id}/detail`),
  wiki: () => http.get<WikiEntry[]>('/llmwiki/wiki'),
  reingest: (id: string) => http.post<WikiDoc>(`/llmwiki/docs/${id}/reingest`),
  remove: (id: string) => http.del<{ ok: boolean }>(`/llmwiki/docs/${id}`),
  compile: (id: string, force = false) =>
    http.post<CompileResult>(`/llmwiki/docs/${id}/compile${force ? '?force=true' : ''}`),
  compileMany: (ids: string[]) =>
    http.post<CompileBatchResult>('/llmwiki/compile-docs', { doc_ids: ids }),
  ingest: (file: File, track: 'auto' | 'compile' | 'raw_cut' = 'auto') => {
    const fd = new FormData()
    fd.append('files', file)
    const q = track !== 'auto' ? `?track=${track}` : ''
    return fetch(`/api/llmwiki/ingest${q}`, { method: 'POST', body: fd }).then(async (r) => {
      const data = await r.json().catch(() => null)
      if (!r.ok) throw new Error((data && data.detail) || '导入失败')
      return data
    })
  },
  ingestFolder: (path: string) => http.post('/llmwiki/ingest-folder', undefined, { timeout: 0 }).then(() => path),
  // 进入知识库管线（记录/收集 → LLMwiki）
  ledger: () => http.get<Ledger>('/llmwiki/ledger'),
  ingestSource: (source_type: 'record' | 'collect', id: string, path: string) =>
    http.post<{ wiki_name: string; chunk_count: number }>('/llmwiki/ingest-source', { source_type, id, path }),
  evictSource: (source_type: 'record' | 'collect', id: string, path: string) =>
    http.post<{ ok: boolean }>('/llmwiki/evict-source', { source_type, id, path }),
}

export interface CompileResult {
  id: string
  status: string
  compiled: number
  chunk_count?: number
  wiki_title?: string
  error?: string
  skipped?: boolean
}

export interface CompileBatchResult {
  compiled: number
  failed: number
  items: CompileResult[]
}
