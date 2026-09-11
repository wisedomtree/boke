// 与后端 Pydantic schemas 对齐的前端类型契约
export type DocKind = 'article' | 'note' | 'preference' | 'habit' | 'memory' | 'wiki'
export type ContentType = 'article' | 'video' | 'music' | 'link' | 'project'
export type SourceKind = 'personal' | 'llmwiki'

export interface SourceRef {
  source_type: string
  source_id: string
  source_path: string
  source_content: string
  source_chunk_id?: string
  kind: string
  score: number
}

export interface DocListItem {
  id: string
  kind: DocKind
  title: string
  content_type: ContentType
  tags: string[]
  category: string
  public: boolean
  source: string
  created_at: string
  updated_at: string
  excerpt: string
  folder?: string       // 所属文件夹（空=未分组）
  cover?: string        // 封面（相对 /api/images/...，空=无封面）
}

export interface DocOut extends DocListItem {
  content: string
  version: number
  doc_meta: Record<string, unknown>
}

export interface DocUpsert {
  kind: DocKind
  title: string
  content: string
  content_type: ContentType
  tags: string[]
  category: string
  public: boolean
  source?: string
  version?: number
  folder?: string
  doc_meta?: Record<string, unknown>
}

export interface BlogPost {
  id: string
  title: string
  content: string
  content_type: ContentType
  tags: string[]
  category: string
  created_at: string
  updated_at: string
  word_count: number
  read_minutes: number
  toc: { level: number; text: string; anchor: string }[]
  source: SourceRef | null
}

export interface BlogListResp {
  items: DocListItem[]
  total: number
  page: number
  page_size: number
}

export interface BlogMeta {
  total: number
  categories: { k: string; v: number }[]
  tags: { k: string; v: number }[]
  content_types: Record<string, number>
  recent: DocListItem[]
}

export interface SearchHit {
  doc_id: string
  title: string
  kind: string
  snippet: string
  tags: string[]
  category: string
  public: boolean
  score: number
  source: SourceRef
}

export interface SearchResp {
  query: string
  hits: SearchHit[]
  mode: string
}

export interface WikiDoc {
  id: string
  name: string
  format: string
  status: 'pending' | 'indexing' | 'ready' | 'pending_compile' | 'compiled' | 'failed' | 'superseded'
  compiled: boolean   // 编译轨：是否已生成整理词条(Raw→Wiki)
  chunk_count: number
  wiki_title: string
  kind: string        // 徽标语义：compiled|pending_compile|raw_cut|pending|indexing|failed
  meta: Record<string, unknown>
}

export interface AgentToolCall {
  name: string
  params: Record<string, unknown>
  result_summary: string
}

export interface AgentAnswer {
  answer: string
  tool_calls: AgentToolCall[]
  sources: SourceRef[]
  token_usage: Record<string, number>
  mode: string
}

export interface GraphNode { id: string; label: string; kind: string; weight: number }
export interface GraphEdge { source: string; target: string; weight: number }
export interface GraphOut { nodes: GraphNode[]; edges: GraphEdge[] }

// ---------- 账号（account.md 单一事实来源） ----------
export interface AccountLink {
  id: string
  label: string
  url: string
  show: boolean
}

export type AccountStyle = 'none' | 'ring' | 'accent' | 'gradient'

export interface AccountOut {
  name: string
  bio: string
  avatar: string
  avatar_style: AccountStyle
  links: AccountLink[]
  updated_at: string
}

export interface AccountIn {
  name: string
  bio: string
  avatar: string
  avatar_style: AccountStyle
  links: AccountLink[]
}

export interface AvatarOut {
  url: string
}

// ---------- 收集（扫描 collect 目录，不硬编码） ----------
export interface CollectFile {
  name: string
  format: string
  path: string
  size: number
  url?: string       // web 类型收藏的原链接
  in_wiki?: boolean    // 索引轨：是否已进入 LLMwiki
  compiled?: boolean   // 编译轨：是否已生成整理词条
}