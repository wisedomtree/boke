// 设置页「子页签」的唯一来源。
// 为什么单独抽文件：这些页签原先分散在 4 个面板组件里（个性化 / AI 设置 / 博客配置 / 侧边栏管理），
// 每个都自带一段 .set-subtabs 渲染。第57轮把页签上移到中栏顶栏后，顶栏与内容面板必须引用同一份
// 定义 —— 否则两边各写一遍，改名/增删页签时必然漂移。
import type { SettingsTab, AiZone, BlogTab, PersonalTab, WidgetPage } from '@/stores/ui'
import type { IconName } from '@/components/Ui/Icon'

export interface SubTab<K extends string> { k: K; t: string; ic?: IconName }

// 空 tab 视为「个性化」；读者（非作者）误入作者专属 tab 时在呈现层矫正（不改 store 语义）
export const AUTHOR_ONLY_TABS: ReadonlySet<string> = new Set([
  'ai', 'retrieve', 'compile', 'blog', 'sidebar', 'infra', 'eval', 'admin', 'comments', 'dashboard',
])
export function resolveSettingsTab(t: SettingsTab, isAuthor: boolean): SettingsTab {
  const cur = t === '' ? 'personal' : t
  return !isAuthor && AUTHOR_ONLY_TABS.has(cur) ? 'personal' : cur
}

// 个性化：初始页 / 显示 / 图层（「知识库布局」第56轮已迁入博客配置 → 博客）
export const PERSONAL_TABS: readonly SubTab<PersonalTab>[] = [
  { k: 'hero', t: '初始页', ic: 'star' },
  { k: 'display', t: '显示', ic: 'eye' },
  { k: 'layer', t: '图层', ic: 'list' },
]

// AI 设置四块：Boke Agent / Agent 运维 / DeepSeek 官网 / Harness
export const AI_TABS: readonly SubTab<AiZone>[] = [
  { k: 'boke', t: 'Boke Agent', ic: 'chat' },
  { k: 'ops', t: 'Agent 运维', ic: 'list' },
  { k: 'website', t: 'DeepSeek 官网', ic: 'link' },
  { k: 'harness', t: 'Harness', ic: 'kb' },
]

// 博客配置：博客 / 展示 / 关于（侧边栏管理第56轮已提级为顶级设置项）
export const BLOG_TABS: readonly SubTab<BlogTab>[] = [
  { k: 'blog', t: '博客', ic: 'blog' },
  { k: 'showcase', t: '展示', ic: 'eye' },
  { k: 'about', t: '关于', ic: 'doc' },
]

// 侧边栏管理：三套页面方案（首页 / 详情 / 关于）
export const SIDEBAR_TABS: readonly SubTab<WidgetPage>[] = [
  { k: 'home', t: '首页' },
  { k: 'detail', t: '详情' },
  { k: 'about', t: '关于' },
]
