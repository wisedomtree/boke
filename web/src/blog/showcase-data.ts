// ============================================================
// 展示页数据框架（schema 驱动）
// ------------------------------------------------------------
// 更新方式：新增/修改项目，只需在下方 SHOW_ITEMS 中增改一个条目，
// 渲染端（BlogShowcase.vue）自动适配，无需改动组件。
// 完整规范见项目根目录 docs/showcase-framework.md
// ============================================================

export type ShowStatus = 'active' | 'wip' | 'archived'

export interface ShowLink {
  label: string      // 按钮文案，如「在线演示」
  url: string        // 链接地址
  icon?: 'github' | 'link' | 'download' | 'rss'
}

export interface ShowMetric {
  label: string      // 指标名，如「后端」
  value: string      // 指标值，如「FastAPI」
}

export interface ShowItem {
  /** 唯一 id：用于选中态与将来路由锚点 */
  id: string
  /** 项目名称 */
  name: string
  /** 一句话介绍（Hero 副标题 + 左栏卡片摘要） */
  tagline: string
  /** 技术 / 属性标签 */
  tags: string[]
  /** Hero 主视觉 emoji（右上大号水印） */
  emoji: string
  /** Hero 沉浸式主视觉渐变 */
  grad: string
  /** 强调色：按钮 / 指标高亮，缺省用品牌色 */
  accent?: string
  /** 项目状态：active 活跃 / wip 进行中 / archived 归档 */
  status?: ShowStatus
  /** 起始年份，如 '2026' */
  year?: string
  /** 分类，如 工具 / 知识库 / 站点 */
  category?: string
  /** 亮点指标条（Hero 底部数据带） */
  metrics?: ShowMetric[]
  /** 自定义外链（GitHub 之外可追加多个） */
  links?: ShowLink[]
  /** GitHub 仓库地址（渲染为 GitHub 按钮，可在设置中隐藏） */
  github?: string
  /** 右侧「项目信息」补充说明 */
  note: string
  /** 正文：多行，普通行为段落，"- " 开头行为要点 */
  desc: string
}

// ---- 框架工具（渲染端使用，也可在业务代码中调用） ----
export const STATUS_META: Record<ShowStatus, { label: string; cls: string }> = {
  active: { label: '活跃', cls: 'st-active' },
  wip: { label: '进行中', cls: 'st-wip' },
  archived: { label: '归档', cls: 'st-archived' },
}

export function statusMeta(s?: ShowStatus) {
  return s ? STATUS_META[s] : null
}

/** 项目强调色：优先 accent，缺省品牌色 */
export function accentOf(it: ShowItem): string {
  return it.accent || 'var(--brand)'
}

// ============================================================
// 项目数据（在这里增改项目）
// ============================================================
export const SHOW_ITEMS: ShowItem[] = [
  {
    id: 'home', name: 'Boke 花园', tagline: '这里展示我做过、正在做的东西',
    tags: ['项目秀场', '概览'], emoji: '🌱',
    grad: 'linear-gradient(135deg,#26264f,#5E5CE6 55%,#8E7BFF)',
    accent: '#8E7BFF',
    status: 'active', year: '2026', category: '站点',
    metrics: [
      { label: '写作', value: 'Markdown' },
      { label: '收集', value: '多格式' },
      { label: '知识', value: 'LLM 索引' },
    ],
    note: '左侧浏览项目，右侧看效果与详情。项目不算多，但每个都用心打磨。',
    desc: [
      'Boke 是一个本地优先的个人知识库与博客系统。',
      '- 一处沉淀：写作、收集、知识都在同一个工作台完成；',
      '- 多形态绽放：公开的内容会自动投影为博客；',
      '- 隐私至上：全部数据保存在本机，随时可迁移；',
      '- 个性化：强调色 / 圆角 / 密度 / 背景氛围皆可调。',
    ].join('\n'),
  },
  {
    id: 'boke', name: 'Boke · 个人知识库与博客', tagline: '一处沉淀，多形态绽放',
    tags: ['Vue3', 'FastAPI', '本地优先'], emoji: '✨',
    grad: 'linear-gradient(135deg,#FF9F0A,#FF375F 60%,#8E7BFF)',
    accent: '#FF9F0A',
    status: 'active', year: '2026', category: '应用',
    metrics: [
      { label: '前端', value: 'Vue3' },
      { label: '后端', value: 'FastAPI' },
      { label: '检索', value: 'LanceDB' },
    ],
    github: 'https://github.com/',
    note: '本页「关于本项目」读取知识库根目录 about.md，可在设置里二次编辑。',
    desc: [
      'Boke 把"写"与"收"放进同一个桌面应用，以 Markdown 为事实来源，SQLite 轻索引、LanceDB 向量检索。',
      '- 写作：所见即所得 Markdown，落笔即存档；',
      '- 收集：沉淀外部资料，保留原文与来源；',
      '- 博客：知识库「公开」自动投影为博客首页；',
      '- 个性化：强调色 / 圆角 / 密度 / 背景氛围 / 玻璃通透度，皆可调。',
    ].join('\n'),
  },
  {
    id: 'collect', name: '收集夹 · 不是我写的', tagline: '把值得留下的东西沉淀进来',
    tags: ['收藏', '整理'], emoji: '📥',
    grad: 'linear-gradient(135deg,#0A84FF,#5AC8FA 55%,#64D2FF)',
    accent: '#0A84FF',
    status: 'wip', year: '2026', category: '功能',
    metrics: [
      { label: '格式', value: '6+' },
      { label: '存储', value: '本地' },
      { label: '流向', value: '记录/词条' },
    ],
    note: '数据非写死：后端扫描 collect 目录返回真实文件清单。',
    desc: [
      '「收集」不重复发明轮子，后端扫描 collect 目录沉淀外部资料。',
      '- 自动汇总外部文章/网页/文件；',
      '- 支持按来源、类型筛选；',
      '- 与写作区同源，随时可转引用或整理进知识库。',
    ].join('\n'),
  },
  {
    id: 'wiki', name: 'LLMwiki · 知识整理', tagline: '把零散知识按块整理成可回顾的条目',
    tags: ['知识库', '检索'], emoji: '🧩',
    grad: 'linear-gradient(135deg,#30D158,#54E07A 55%,#5AC8FA)',
    accent: '#30D158',
    status: 'wip', year: '2026', category: '功能',
    metrics: [
      { label: '分块', value: 'Chunk' },
      { label: '检索', value: 'RAG' },
      { label: '入口', value: '收集/导入' },
    ],
    note: '分块存储，为 RAG 混合检索与 AI 问答（后续版本）做准备。',
    desc: [
      'LLMwiki 按块（chunk）整理零散知识，配合向量检索支持问答式回顾。',
      '- 分块存储，天然适合 RAG 混合检索；',
      '- 与「收集」「写作」形成知识闭环；',
      '- 当前为结构化展示，AI 问答能力在后续版本接入。',
    ].join('\n'),
  },
]
