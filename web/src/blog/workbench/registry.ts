// 工作台面板静态注册表：新增面板 = 新建组件 + 在此加一行，容器与路由零改动。
// 组件统一用 defineAsyncComponent，首次打开才加载；不用的面板不会进入首屏包。
//
// kind 决定入口：app 进左侧面板库、可多槽并排；preset 是工作台自带能力，
// 只出现在右侧顶栏、固定占最右列（见 useWorkspace 的预置槽不变量）。
import { defineAsyncComponent } from 'vue'
import type { PanelDescriptor, PanelId } from './types'

export const PANEL_REGISTRY: PanelDescriptor[] = [
  {
    id: 'trending',
    title: 'GitHub 趋势',
    desc: '按语言与时间窗浏览热门仓库',
    kind: 'app',
    icon: 'trending',
    component: defineAsyncComponent(() => import('./panels/TrendingPanel.vue')),
    access: 'author',
    trust: 'external',
    defaultFlex: 0.45,
    minWidth: 280,
    maxInstances: 1,
    order: 1,
  },
  {
    id: 'web',
    title: '网页',
    desc: '内联打开外部链接并阅读正文',
    kind: 'app',
    icon: 'link',
    component: defineAsyncComponent(() => import('./panels/WebPanel.vue')),
    access: 'author',
    trust: 'external',
    defaultFlex: 0.5,
    minWidth: 280,
    maxInstances: 2,
    order: 2,
  },
  {
    id: 'briefing',
    title: '每日简报',
    desc: '按日浏览已生成的趋势简报（只读缓存，不触发抓取）',
    kind: 'app',
    icon: 'news',
    component: defineAsyncComponent(() => import('./panels/BriefingPanel.vue')),
    access: 'author',
    trust: 'external',
    defaultFlex: 0.45,
    minWidth: 280,
    maxInstances: 1,
    order: 3,
  },
  {
    id: 'agent',
    title: 'Agent 观测',
    desc: '看 Agent 状态、技能工具、运行记录与活动日志',
    kind: 'app',
    icon: 'activity',
    component: defineAsyncComponent(() => import('./panels/AgentPanel.vue')),
    access: 'author',
    trust: 'library',
    defaultFlex: 0.45,
    minWidth: 300,
    maxInstances: 1,
    order: 4,
  },
  {
    id: 'chat',
    title: '对话',
    desc: '工作台唯一的 AI 入口：问答、查库、联网均在这里',
    kind: 'preset',
    icon: 'chat',
    component: defineAsyncComponent(() => import('./panels/ChatPanel.vue')),
    access: 'author',
    trust: 'mixed',
    defaultFlex: 0.55,
    minWidth: 280,
    maxInstances: 1,
    order: 5,
  },
  {
    id: 'draft',
    title: '记录',
    desc: '随手写下的想法，落成知识库中的私有文档',
    kind: 'preset',
    icon: 'pencil',
    component: defineAsyncComponent(() => import('./panels/DraftPanel.vue')),
    access: 'author',
    trust: 'library',
    defaultFlex: 0.5,
    minWidth: 280,
    maxInstances: 1,
    order: 6,
  },
]

export function panelDef(id: PanelId): PanelDescriptor | undefined {
  return PANEL_REGISTRY.find((p) => p.id === id)
}

/** 注册表顺序副本（按 order 升序，不修改原数组） */
export function sortedPanels(): PanelDescriptor[] {
  return [...PANEL_REGISTRY].sort((a, b) => a.order - b.order)
}

/** 左侧面板库只展示应用面板 */
export function libraryPanels(): PanelDescriptor[] {
  return sortedPanels().filter((p) => p.kind === 'app')
}

/** 右侧顶栏只展示预置能力 */
export function presetPanels(): PanelDescriptor[] {
  return sortedPanels().filter((p) => p.kind === 'preset')
}

