// 与后端 Pydantic schemas 对齐的前端类型契约
export type DocKind = 'article' | 'note' | 'preference' | 'habit' | 'memory' | 'wiki'
export type ContentType = 'article' | 'video' | 'music' | 'link' | 'project'
export type SourceKind = 'personal' | 'llmwiki'

export type SourceTrust = 'library' | 'external' | 'inference' | 'none'

export interface SourceRef {
  source_type: string
  source_id: string
  source_path: string
  source_content: string
  source_chunk_id?: string
  kind: string
  score: number
  // 可信度四级（v2.0）：库内原文 / 外部抓取 / 推断 / 无依据
  trust?: SourceTrust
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
  words?: number        // 列表项真实字数（正文已加载时由后端补齐，缺省 0）
  folder?: string       // 所属文件夹（空=未分组）
  cover?: string        // 封面（相对 /api/images/...，空=无封面）
  domain?: string       // 主域名称（空=未归类；事实源 = frontmatter.domain）
  domains?: string[]    // 从属域名称列表
}

export interface DocOut extends DocListItem {
  content: string
  version: number
  doc_meta: Record<string, unknown>
  related?: string[]    // 双向链接（[[标题]] 字符串）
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
  domain?: string
  domains?: string[]
  related?: string[]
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

// 公开文章统计（/blog/stats）：字数与文章数的唯一口径在后端 markdown_util.word_count，
// 前端只做展示，不得再用摘要长度估算。
export interface BlogStatRow { k: string; posts: number; words: number }
export interface BlogMonthRow { month: string; posts: number; words: number }
export interface BlogStats {
  total_posts: number
  total_words: number
  avg_words: number
  read_minutes: number
  categories: BlogStatRow[]
  tags: BlogStatRow[]
  types: BlogStatRow[]
  monthly: BlogMonthRow[]          // 近 12 个月，已补零
  first_published_at: string       // 最早公开文章的创建时间（日粒度可能是 YYYY-MM-DD）
  last_updated_at: string
  site_days: number                // 建站天数 = 今天 - 最早公开文章创建日
}

export interface SearchHit {
  doc_id: string
  title: string
  kind: string
  snippet: string
  tags: string[]
  category: string
  domain?: string                       // 条目主域（P4 结果标注）
  hit_via?: string                      // keyword|vector|graph（P4 召回来源）
  public: boolean
  score: number
  source: SourceRef
}

export interface SearchResp {
  query: string
  rewritten_query?: string             // 开启查询改写且实际变化时非空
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
  folder?: string     // 所属文件夹（llmwiki/raw 下真实子目录相对路径；空=未归类）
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
  trust?: 'high' | 'medium' | 'low'
  degraded_reason?: string
  /** 运行标识（P0）：可回放的活动记录 / 服务端会话关联 */
  run_id?: string
  session_id?: string
  trace_id?: string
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
  folder?: string    // 所属文件夹（collect 下真实子目录相对路径；空=未归类）
  url?: string       // web 类型收藏的原链接
  in_wiki?: boolean    // 索引轨：是否已进入 LLMwiki
  compiled?: boolean   // 编译轨：是否已生成整理词条
  // 归一化状态：native=原文即 Markdown / ready=已转换 / missing=待转换 / unsupported
  md_status?: string
  md_size?: number
}

/** 收集归一化结果（原始文件 → LLM 可读 Markdown） */
export interface CollectMarkdown {
  status: string
  md_path: string
  md_size: number
  reason: string
  text: string
}

/** 真实子目录节点（收集 / LLMwiki 共用）：path 为相对目录，count 为直属文件数 */
export interface FolderNode {
  path: string
  name: string
  count: number
}