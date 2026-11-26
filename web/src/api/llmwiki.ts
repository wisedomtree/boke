import { http } from './client'
import type { FolderNode, WikiDoc } from './types'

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

// 词条血缘（P5）：来源类型 + Raw→Wiki 阶段轨迹（由 superseded 派生）
export type WikiOrigin = 'record' | 'collect' | 'upload'
export interface WikiLineage {
  id: string
  name: string
  wiki_title: string
  status: string
  origin: WikiOrigin
  origin_ref: string
  source_path: string
  stages: { raw: number; raw_superseded: number; compiled: number }
  created_at: string
  compiled_at: string
}

export const wikiApi = {
  docs: () => http.get<WikiDoc[]>('/llmwiki/docs'),
  detail: (id: string) => http.get<WikiDetail>(`/llmwiki/docs/${id}/detail`),
  lineage: (id: string) => http.get<WikiLineage>(`/llmwiki/docs/${id}/lineage`),
  wiki: () => http.get<WikiEntry[]>('/llmwiki/wiki'),
  reingest: (id: string) => http.post<WikiDoc>(`/llmwiki/docs/${id}/reingest`),
  remove: (id: string) => http.del<{ ok: boolean }>(`/llmwiki/docs/${id}`),
  compile: (id: string, force = false) =>
    http.post<CompileResult>(`/llmwiki/docs/${id}/compile${force ? '?force=true' : ''}`),
  compileMany: (ids: string[]) =>
    http.post<CompileBatchResult>('/llmwiki/compile-docs', { doc_ids: ids }),
  ingest: (file: File, track: 'auto' | 'compile' | 'raw_cut' = 'auto', folder = '') => {
    const fd = new FormData()
    fd.append('files', file)
    // folder = llmwiki/raw 下的真实子目录；空串即根目录（未归类）
    if (folder) fd.append('folder', folder)
    const q = track !== 'auto' ? `?track=${track}` : ''
    return fetch(`/api/llmwiki/ingest${q}`, { method: 'POST', body: fd }).then(async (r) => {
      const data = await r.json().catch(() => null)
      if (!r.ok) throw new Error((data && data.detail) || '导入失败')
      return data
    })
  },
  // ---- 文件夹（真实子目录）：移动会派生新 doc_id（后端已迁移派生索引，返回新 id）----
  folders: () => http.get<FolderNode[]>('/llmwiki/folders'),
  createFolder: (name: string, parent = '') =>
    http.post<FolderNode>('/llmwiki/folders', { name, parent }),
  renameFolder: (path: string, name: string) =>
    http.post<FolderNode>('/llmwiki/folders/rename', { path, name }),
  deleteFolder: (path: string) =>
    http.del<{ ok: boolean }>(`/llmwiki/folders${http.qs({ path })}`),
  move: (id: string, folder: string) =>
    http.post<{ id: string; name: string; folder: string }>(`/llmwiki/docs/${id}/move`, { folder }),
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
