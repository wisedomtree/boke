// 工作台面板契约：容器（WorkbenchShell）与面板（panels/*）只通过本文件的类型通信。
// 面板之间禁止互相 import，只允许调用 WorkspaceApi 发意图（见设计稿 workbench-platform_v0.1）。
import type { Component } from 'vue'
import type { IconName } from '@/components/Ui/Icon'

export const PANEL_IDS = ['trending', 'web', 'briefing', 'agent', 'chat', 'draft'] as const
export type PanelId = (typeof PANEL_IDS)[number]

// 预置 = 工作台自带能力（对话 / 记录），由右侧顶栏按钮切换，固定在右区最右列；
// 应用 = 从左侧面板库打开的内容型面板（趋势 / 网页），可多槽并排与拖拽换位。
// 检索不再作为独立面板：库内检索隐含在对话中（与知识库右侧 AI 对话同一套能力）。
export type PanelKind = 'preset' | 'app'

// 内容可信度：external = 外部抓取（只读不可信），library = 站内库，mixed = 两者都有
export type PanelTrust = 'external' | 'library' | 'mixed'

export const STORAGE_KEY = 'boke.workbench.layout.v1'
export const LAYOUT_VERSION = 2
export const MAX_PANES = 3

export interface PanelDescriptor {
  id: PanelId
  title: string
  desc: string
  kind: PanelKind
  /** 面板库图标：沿用全站 SVG 线性图标（第103轮起不再用 emoji，避免平台彩色破坏纸面气质） */
  icon: IconName
  component: Component
  access: 'author'
  trust: PanelTrust
  /** 初始/复位时占用的宽度比例 */
  defaultFlex: number
  /** 渲染时的最小像素宽度，防止拖拽把面板压成不可读 */
  minWidth: number
  /** 1 = 单例；网页面板为 2 */
  maxInstances: number
  /** 面板库 / 顶栏排序 */
  order: number
}

export type PanelParams =
  | { url: string; title?: string } // web
  | { owner: string; name: string } // trending
  | { docId?: string } // draft：从知识库继续写时指定记录
  | undefined // chat

export type Attachment =
  | { kind: 'web'; url: string; title: string; fetchedAt: string }
  | { kind: 'repo'; owner: string; name: string }

// 面板间协作的意图（只描述「做什么」，不携带业务实现）
export type WorkbenchContext =
  | { kind: 'open-web'; url: string; title?: string }
  | { kind: 'open-repo'; owner: string; name: string }
  | { kind: 'ask'; question: string; attachment?: Attachment }

export interface PaneState {
  paneId: string // 'trending-1' / 'web-1'
  panelId: PanelId
  params?: PanelParams
  flex: number // 宽度比例，不存像素
}

export interface WorkbenchLayout {
  version: 2
  /** 当前可见面：home = 桌面（启动器，保留已开面板），workspace = 面板工作区 */
  surface: 'home' | 'workspace'
  mode: 'split' | 'focus'
  libraryOpen: boolean
  /** 左栏（面板库）宽度：与展示页一致，可拖拽；收起时走 rail 宽度 */
  libraryWidth: number
  panes: PaneState[] // 1..MAX_PANES
  activePaneId: string
}

export type ContextHandler = (ctx: WorkbenchContext) => void

// 面板可用的工作区能力：只给意图入口，不暴露布局内部状态
export interface WorkspaceApi {
  openPanel(id: PanelId, params?: PanelParams): void
  closePanel(paneId: string): void
  focusPanel(paneId: string): void
  sendContext(to: PanelId, ctx: WorkbenchContext): void
}

// 注入到每个面板实例的上下文（useWorkspacePanel 读取）
export interface PanelInjected {
  paneId: string
  params?: PanelParams
  /** 聚焦模式/窄视口下被隐藏时为 false：面板必须暂停轮询、抓取与定时器 */
  visible: boolean
  /** 是否为当前激活槽位；与 visible 独立（可见但未聚焦仍需保持运行） */
  focused: boolean
  workspace: WorkspaceApi
  /** 注册本面板的上下文处理器，返回注销函数；卸载时必须调用，避免悬挂引用 */
  onContext(handler: ContextHandler): () => void
}
