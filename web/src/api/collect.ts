import { authToken, http } from './client'
import type { CollectFile, CollectMarkdown, FolderNode } from './types'

/** 预览渲染方式（第63轮扩充）：前端据此选择原生标签或结构化排版 */
export type PreviewKind =
  | 'text' | 'html' | 'pdf' | 'image' | 'audio' | 'video'
  | 'docx' | 'xlsx' | 'pptx' | 'binary'
  // 'web' 是前端方言：网页速记没有 kind 字段，由 format==='web' 归一到卡片渲染
  | 'web'

/** docx 结构块：标题 / 段落 / 列表项 / 表格 */
export interface DocxBlock {
  t: 'h' | 'p' | 'li' | 'table'
  lv?: number
  text?: string
  rows?: string[][]
}

export interface SheetData { name: string; rows: string[][] }
export interface SlideData { title: string; lines: string[] }

export interface CollectPreview {
  path: string
  name: string
  format: string
  text: string
  preview: boolean
  kind?: PreviewKind
  /** docx：按顺序的标题/段落/列表/表格 */
  blocks?: DocxBlock[]
  /** xlsx：工作表列表（首行通常表头） */
  sheets?: SheetData[]
  /** pptx：按页拆分 */
  slides?: SlideData[]
}

export const collectApi = {
  list: () => http.get<CollectFile[]>('/kb/collect'),
  content: (path: string) =>
    http.get<CollectPreview>(`/kb/collect/content${http.qs({ path })}`),
  // 归一化：原始文件 → LLM 可读 Markdown（派生层，首次打开详情时懒转换）
  normalize: (path: string, force = false) =>
    http.post<CollectMarkdown>('/kb/collect/normalize', { path, force }),
  // 原始文件流：pdf 交给浏览器原生阅读器，前端不再自己解析二进制。
  // iframe/fetch 无法带 Authorization 头，走后端的查询令牌变体（参数名 t，require_author_qs）。
  rawUrl: (path: string) => `/api/kb/collect/raw${http.qs({ path, t: authToken() || undefined })}`,
  // 文件夹 = collect 目录下的真实子目录（后端递归扫描，空 path 即根目录「未归类」）
  folders: () => http.get<FolderNode[]>('/kb/collect/folders'),
  createFolder: (name: string, parent = '') =>
    http.post<FolderNode>('/kb/collect/folders', { name, parent }),
  renameFolder: (path: string, name: string) =>
    http.post<FolderNode>('/kb/collect/folders/rename', { path, name }),
  deleteFolder: (path: string) =>
    http.del<{ ok: boolean }>(`/kb/collect/folders${http.qs({ path })}`),
  move: (path: string, folder: string) =>
    http.post<{ path: string; name: string; folder: string }>('/kb/collect/move', { path, folder }),
  upload: (file: File | Blob, folder = '') =>
    http.upload<CollectFile>('/kb/collect/upload', file, 'file', undefined, { folder }),
  addWebClip: (url: string, title: string = '') =>
    http.post<CollectFile>('/kb/collect/web', { url, title }),
  importToKb: (path: string, title: string = '') =>
    http.post<{ id: string; title: string }>('/kb/collect/import', { path, title }),
  importToWiki: (path: string) =>
    http.post<{ status: string; chunk_count: number; wiki_title: string }>('/kb/collect/to-wiki', { path, title: '' }),
}
