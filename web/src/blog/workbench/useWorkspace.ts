// 工作台布局状态：槽位的增删/聚焦、面板替换规则、localStorage 读写与校验回退。
// 这里只做纯前端布局，不感知任何面板业务（面板数据与请求归各面板自己）。
import { reactive, watch } from 'vue'
import { panelDef } from './registry'
import { createPanelBus } from './usePanelContext'
import {
  LAYOUT_VERSION,
  MAX_PANES,
  PANEL_IDS,
  STORAGE_KEY,
  type ContextHandler,
  type PanelId,
  type PanelParams,
  type PaneState,
  type WorkbenchContext,
  type WorkbenchLayout,
  type WorkspaceApi,
} from './types'

const PERSIST_DELAY = 200
export const NARROW_BREAKPOINT = 900
// 左栏宽度与展示页左列表同口径：可拖拽、有上下限，收起时由 Shell 切到 rail 宽度
export const MIN_LIBRARY_WIDTH = 180
export const MAX_LIBRARY_WIDTH = 360
export const DEFAULT_LIBRARY_WIDTH = 236

function viewportWidth(): number {
  // 测试/SSR 环境没有 window 时按宽屏处理，保证默认布局可预测
  return typeof window === 'undefined' ? 1280 : window.innerWidth
}

function isPreset(id: PanelId): boolean {
  return panelDef(id)?.kind === 'preset'
}

/**
 * 默认布局：空桌面（第104轮）。
 * 为什么不再预置「趋势 + 对话」：预置面板会让用户误以为左侧库是「单选切换」而非「添加面板」；
 * 空桌面 + 面板卡片把「选什么、开几个」交还给用户。已保存过布局的用户仍读自己的布局。
 */
export function defaultLayout(width = viewportWidth()): WorkbenchLayout {
  return {
    version: LAYOUT_VERSION,
    mode: 'split',
    libraryOpen: width >= NARROW_BREAKPOINT,
    libraryWidth: DEFAULT_LIBRARY_WIDTH,
    panes: [],
    activePaneId: '',
  }
}

/** 参数按面板类型逐类校验：坏参数只丢参数本身，不牵连整份布局 */
function sanitizeParams(panelId: PanelId, raw: unknown): PanelParams {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return undefined
  const o = raw as Record<string, unknown>
  if (panelId === 'web') {
    if (typeof o.url !== 'string' || !o.url) return undefined
    return { url: o.url, title: typeof o.title === 'string' ? o.title : undefined }
  }
  if (panelId === 'trending') {
    if (typeof o.owner !== 'string' || typeof o.name !== 'string') return undefined
    return { owner: o.owner, name: o.name }
  }
  if (panelId === 'draft') {
    return typeof o.docId === 'string' && o.docId ? { docId: o.docId } : undefined
  }
  return undefined
}

// 旧版本把「检索」作为独立预置面板；检索现已并入对话，旧数据在读取时迁移为 chat，
// 不让一次需求调整把用户已保存的布局整体判脏回退。
const LEGACY_PANEL_IDS: Record<string, PanelId> = { search: 'chat' }

/**
 * 校验并归一化持久化布局。
 * 硬性条件（版本、未知面板、槽位数量、paneId 冲突、应用超单例上限）不满足 → null，
 * 由调用方整体回退默认布局；旧布局里的多个预置面板则按迁移处理：
 * 只保留第一个，并统一挪到数组末尾（预置列固定在右区最右）。
 */
export function parseLayout(raw: unknown): WorkbenchLayout | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const o = raw as Record<string, unknown>
  if (o.version !== LAYOUT_VERSION) return null
  if (o.mode !== 'split' && o.mode !== 'focus') return null
  // 0 槽是合法状态：工作台「初始桌面」不放任何面板（见 defaultLayout）
  if (!Array.isArray(o.panes) || o.panes.length > MAX_PANES) return null

  const apps: PaneState[] = []
  let preset: PaneState | null = null
  const seenPaneIds = new Set<string>()
  const counts = new Map<PanelId, number>()

  for (const item of o.panes) {
    if (!item || typeof item !== 'object') return null
    const p = item as Record<string, unknown>
    if (typeof p.paneId !== 'string' || !p.paneId || seenPaneIds.has(p.paneId)) return null
    // 先做旧面板 id 迁移再校验，未知 id 仍然整体回退
    const rawId = typeof p.panelId === 'string' ? p.panelId : ''
    const panelId = LEGACY_PANEL_IDS[rawId] ?? (rawId as PanelId)
    if (!PANEL_IDS.includes(panelId)) return null
    const def = panelDef(panelId)
    if (!def) return null

    const pane: PaneState = {
      paneId: p.paneId,
      panelId,
      params: sanitizeParams(panelId, p.params),
      flex: typeof p.flex === 'number' && Number.isFinite(p.flex) && p.flex > 0 ? p.flex : def.defaultFlex,
    }
    seenPaneIds.add(pane.paneId)

    if (def.kind === 'preset') {
      if (preset) continue // 旧数据可能是多个预置：只保留第一个
      preset = pane
      continue
    }

    const count = (counts.get(panelId) ?? 0) + 1
    if (count > def.maxInstances) return null // 单例多开视为脏数据
    counts.set(panelId, count)
    apps.push(pane)
  }

  const panes = preset ? [...apps, preset] : apps
  const activePaneId =
    panes.length === 0
      ? ''
      : typeof o.activePaneId === 'string' && panes.some((p) => p.paneId === o.activePaneId)
        ? o.activePaneId
        : panes[0].paneId

  return {
    version: LAYOUT_VERSION,
    mode: o.mode,
    libraryOpen: o.libraryOpen !== false,
    libraryWidth: normalizeLibraryWidth(o.libraryWidth),
    panes,
    activePaneId,
  }
}

/** 旧布局没有 libraryWidth 时使用默认值；非法值只回退这一项，不牵连整份布局 */
function normalizeLibraryWidth(raw: unknown): number {
  if (typeof raw !== 'number' || !Number.isFinite(raw)) return DEFAULT_LIBRARY_WIDTH
  return Math.min(MAX_LIBRARY_WIDTH, Math.max(MIN_LIBRARY_WIDTH, raw))
}

function readLayout(): WorkbenchLayout {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null')
    return parseLayout(raw) ?? defaultLayout()
  } catch {
    // 存储被禁用/内容损坏：本次会话用默认布局，后续写入失败也静默
    return defaultLayout()
  }
}

function nextPaneId(panes: PaneState[], panelId: PanelId): string {
  const used = new Set(panes.map((p) => p.paneId))
  for (let i = 1; i <= 9; i++) {
    const candidate = `${panelId}-${i}`
    if (!used.has(candidate)) return candidate
  }
  return `${panelId}-${Date.now().toString(36)}`
}

export interface WorkbenchWorkspace extends WorkspaceApi {
  layout: WorkbenchLayout
  openPanel(id: PanelId, params?: PanelParams): void
  closePanel(paneId: string): void
  /** 回到初始桌面（关闭全部槽位，保留左栏偏好） */
  clearPanels(): void
  focusPanel(paneId: string): void
  /** 顶栏预置按钮：点已激活的预置 → 关闭；点其他预置 → 切换最右列内容 */
  togglePreset(id: PanelId): void
  sendContext(to: PanelId, ctx: WorkbenchContext): void
  toggleFocus(): void
  setLibraryOpen(open: boolean): void
  setLibraryWidth(width: number): void
  setPaneFlex(paneId: string, flex: number): void
  resetPaneFlex(paneId: string): void
  /** 拖拽换位：把 from 槽移到 to 槽的位置，宽度比例随面板一起移动（仅应用槽） */
  movePane(fromPaneId: string, toPaneId: string): void
  registerContext(paneId: string, handler: ContextHandler): () => void
  /** 立即落盘（跳过去抖；测试与卸载时使用） */
  flush(): void
  dispose(): void
}

export function useWorkspace(): WorkbenchWorkspace {
  const layout = reactive<WorkbenchLayout>(readLayout())
  const bus = createPanelBus()
  // 记录槽位最近一次被聚焦的先后顺序：同一面板类多实例时，把意图投给最近使用的那个
  const focusStamp = new Map<string, number>()
  let stampSeq = 0
  let timer: number | null = null

  function persist() {
    if (timer !== null) {
      window.clearTimeout(timer)
      timer = null
    }
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(layout))
    } catch {
      // 隐私模式/配额满：布局只在本次会话内有效
    }
  }

  function schedulePersist() {
    if (timer !== null) window.clearTimeout(timer)
    timer = window.setTimeout(persist, PERSIST_DELAY)
  }

  const stopWatch = watch(layout, schedulePersist, { deep: true })

  function focusPane(paneId: string) {
    if (!layout.panes.some((p) => p.paneId === paneId)) return
    layout.activePaneId = paneId
    focusStamp.set(paneId, ++stampSeq)
  }

  /** 把预置面板放到最右列；已有别的预置则原地换内容（保留宽度比例） */
  function openPreset(id: PanelId, params?: PanelParams) {
    const def = panelDef(id)
    if (!def || def.kind !== 'preset') return
    const current = layout.panes.find((p) => isPreset(p.panelId))

    if (current) {
      if (current.panelId === id) {
        if (params !== undefined) current.params = params
        focusPane(current.paneId)
        return
      }
      const oldId = current.paneId
      bus.dispose(oldId)
      focusStamp.delete(oldId)
      current.paneId = nextPaneId(
        layout.panes.filter((p) => p !== current),
        id,
      )
      current.panelId = id
      current.params = params
      // 预置列不变量：始终位于数组末尾
      layout.panes.splice(layout.panes.indexOf(current), 1)
      layout.panes.push(current)
      focusPane(current.paneId)
      return
    }

    let created: PaneState
    if (layout.panes.length < MAX_PANES) {
      created = { paneId: nextPaneId(layout.panes, id), panelId: id, params, flex: def.defaultFlex }
      layout.panes.push(created)
    } else {
      // 槽位已满：把最后一个应用槽改成预置，并移到最右（保留其宽度比例）
      const target = [...layout.panes].reverse().find((p) => !isPreset(p.panelId))
      if (!target) return
      const oldId = target.paneId
      bus.dispose(oldId)
      focusStamp.delete(oldId)
      target.paneId = nextPaneId(
        layout.panes.filter((p) => p !== target),
        id,
      )
      target.panelId = id
      target.params = params
      layout.panes.splice(layout.panes.indexOf(target), 1)
      layout.panes.push(target)
      created = target
    }
    focusPane(created.paneId)
  }

  function openPanel(id: PanelId, params?: PanelParams) {
    const def = panelDef(id)
    if (!def) return
    if (def.kind === 'preset') {
      openPreset(id, params)
      return
    }
    const same = layout.panes.filter((p) => p.panelId === id)

    // 单例且已打开：只聚焦，不新增槽位
    if (def.maxInstances === 1 && same.length) {
      if (params !== undefined) same[0].params = params
      focusPane(same[0].paneId)
      return
    }

    // 同类型多实例已满（网页面板）：不销毁已有内容，聚焦最近使用的实例并按需更新参数。
    // 为什么不再「替换最早实例」：左侧库单击本意是「再加一个」，静默覆盖已读内容会丢上下文；
    // 满额时退化为聚焦，用户可先关掉一个再开。
    if (same.length >= def.maxInstances) {
      const target = same.reduce((best, p) =>
        (focusStamp.get(p.paneId) ?? 0) >= (focusStamp.get(best.paneId) ?? 0) ? p : best,
      )
      if (params !== undefined) target.params = params
      focusPane(target.paneId)
      return
    }

    // 还有空槽：追加（预置列固定在末尾，追加应用时插到它前面）
    if (layout.panes.length < MAX_PANES) {
      const pane: PaneState = {
        paneId: nextPaneId(layout.panes, id),
        panelId: id,
        params,
        flex: def.defaultFlex,
      }
      const presetIdx = layout.panes.findIndex((p) => isPreset(p.panelId))
      layout.panes.splice(presetIdx < 0 ? layout.panes.length : presetIdx, 0, pane)
      focusPane(pane.paneId)
      return
    }

    // 槽位已满：替换当前激活的应用槽（保留其宽度比例）；激活的是预置时退到最后一个应用槽
    const active =
      layout.panes.find((p) => p.paneId === layout.activePaneId && !isPreset(p.panelId)) ??
      [...layout.panes].reverse().find((p) => !isPreset(p.panelId))
    if (!active) return
    const oldId = active.paneId
    bus.dispose(oldId)
    focusStamp.delete(oldId)
    active.paneId = nextPaneId(
      layout.panes.filter((p) => p !== active),
      id,
    )
    active.panelId = id
    active.params = params
    focusPane(active.paneId)
  }

  function togglePreset(id: PanelId) {
    if (!isPreset(id)) return
    const current = layout.panes.find((p) => isPreset(p.panelId))
    if (current?.panelId === id) closePanel(current.paneId)
    else openPreset(id)
  }

  function closePanel(paneId: string) {
    const idx = layout.panes.findIndex((p) => p.paneId === paneId)
    if (idx < 0) return
    layout.panes.splice(idx, 1)
    bus.dispose(paneId)
    focusStamp.delete(paneId)
    // 允许关到 0：空布局 = 初始桌面（卡片页），不再强制留一个面板
    if (!layout.panes.length) {
      layout.activePaneId = ''
      return
    }
    if (layout.activePaneId === paneId) {
      const next = layout.panes[Math.min(idx, layout.panes.length - 1)]
      layout.activePaneId = next.paneId
    }
  }

  /** 回到初始桌面：关闭全部槽位，但保留面板库宽度/开合等布局偏好 */
  function clearPanels() {
    for (const p of layout.panes) {
      bus.dispose(p.paneId)
      focusStamp.delete(p.paneId)
    }
    layout.panes.splice(0, layout.panes.length)
    layout.activePaneId = ''
    layout.mode = 'split'
  }

  function sendContext(to: PanelId, ctx: WorkbenchContext) {
    let candidates = layout.panes.filter((p) => p.panelId === to)
    if (!candidates.length) {
      openPanel(to)
      candidates = layout.panes.filter((p) => p.panelId === to)
    }
    if (!candidates.length) return
    // 多实例：投给最近聚焦的实例；没有历史时取第一个
    const target = candidates.reduce((best, p) =>
      (focusStamp.get(p.paneId) ?? 0) > (focusStamp.get(best.paneId) ?? 0) ? p : best,
    )
    focusPane(target.paneId)
    bus.deliver(target.paneId, ctx)
  }

  function toggleFocus() {
    layout.mode = layout.mode === 'focus' ? 'split' : 'focus'
  }

  function setLibraryOpen(open: boolean) {
    layout.libraryOpen = open
  }

  function setLibraryWidth(width: number) {
    if (!Number.isFinite(width)) return
    layout.libraryWidth = Math.min(MAX_LIBRARY_WIDTH, Math.max(MIN_LIBRARY_WIDTH, width))
  }

  function setPaneFlex(paneId: string, flex: number) {
    const pane = layout.panes.find((p) => p.paneId === paneId)
    if (!pane || !Number.isFinite(flex)) return
    pane.flex = Math.max(0.1, Math.min(10, flex))
  }

  function resetPaneFlex(paneId: string) {
    const pane = layout.panes.find((p) => p.paneId === paneId)
    if (!pane) return
    pane.flex = panelDef(pane.panelId)?.defaultFlex ?? 0.5
  }

  function movePane(fromPaneId: string, toPaneId: string) {
    if (fromPaneId === toPaneId) return
    const from = layout.panes.findIndex((p) => p.paneId === fromPaneId)
    const to = layout.panes.findIndex((p) => p.paneId === toPaneId)
    if (from < 0 || to < 0) return
    // 预置列固定在右侧，不参与应用槽之间的换位
    if (isPreset(layout.panes[from].panelId) || isPreset(layout.panes[to].panelId)) return
    const [moved] = layout.panes.splice(from, 1)
    layout.panes.splice(to, 0, moved)
    focusPane(moved.paneId)
  }

  function registerContext(paneId: string, handler: ContextHandler) {
    return bus.register(paneId, handler)
  }

  function flush() {
    persist()
  }

  function dispose() {
    stopWatch()
    persist()
    bus.clear()
  }

  return {
    layout,
    openPanel,
    closePanel,
    clearPanels,
    focusPanel: focusPane,
    togglePreset,
    sendContext,
    toggleFocus,
    setLibraryOpen,
    setLibraryWidth,
    setPaneFlex,
    resetPaneFlex,
    movePane,
    registerContext,
    flush,
    dispose,
  }
}
