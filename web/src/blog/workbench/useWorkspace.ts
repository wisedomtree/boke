// 工作台布局状态：首页/工作区两个「面」、面板的增删/聚焦、localStorage 读写与校验回退。
// 这里只做纯前端布局，不感知任何面板业务（面板数据与请求归各面板自己）。
// 账号同步的个人化偏好（固定顺序/桌面图标/收藏/壁纸）在 prefs.ts / usePrefs.ts。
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

/**
 * 默认布局：首页（桌面）+ 0 槽。
 * 为什么首页单独成面：桌面可以放图标、换壁纸，是「启动器」；工作区才是并排看面板的地方。
 * 回到首页不关闭面板（surface 只切换可见面），所以刷新后仍能回到刚才的工作区。
 */
export function defaultLayout(width = viewportWidth()): WorkbenchLayout {
  return {
    version: LAYOUT_VERSION,
    surface: 'home',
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
 * 硬性条件（版本、未知面板、槽位数量、paneId 冲突、单例超上限）不满足 → null，
 * 由调用方整体回退默认布局；v1 布局自动升级为 v2（补 surface，不再强制预置列在最右）。
 */
export function parseLayout(raw: unknown): WorkbenchLayout | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const o = raw as Record<string, unknown>
  const version = o.version
  if (version !== 1 && version !== LAYOUT_VERSION) return null
  if (o.mode !== 'split' && o.mode !== 'focus') return null
  // 0 槽是合法状态：首页就是桌面，工作区可以没有任何面板
  if (!Array.isArray(o.panes) || o.panes.length > MAX_PANES) return null

  const panes: PaneState[] = []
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

    const count = (counts.get(panelId) ?? 0) + 1
    if (count > def.maxInstances) return null // 单例多开视为脏数据
    counts.set(panelId, count)

    panes.push({
      paneId: p.paneId,
      panelId,
      params: sanitizeParams(panelId, p.params),
      flex: typeof p.flex === 'number' && Number.isFinite(p.flex) && p.flex > 0 ? p.flex : def.defaultFlex,
    })
    seenPaneIds.add(p.paneId)
  }

  const activePaneId =
    panes.length === 0
      ? ''
      : typeof o.activePaneId === 'string' && panes.some((p) => p.paneId === o.activePaneId)
        ? o.activePaneId
        : panes[0].paneId

  // 没有面板时只能是首页；v1 layout 没有 surface 字段时按「有面板就进工作区」迁移
  const surface = panes.length === 0 ? 'home' : o.surface === 'home' ? 'home' : 'workspace'

  return {
    version: LAYOUT_VERSION,
    surface,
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
  /** 打开面板（单例已开则聚焦；多实例未满则新增；已满则聚焦最近实例） */
  openPanel(id: PanelId, params?: PanelParams): void
  /**
   * 任务栏单击语义（第105轮）：未开 → 打开；已开但非当前 → 切换过去；当前 → 关闭。
   */
  togglePanel(id: PanelId): void
  closePanel(paneId: string): void
  /** 回到首页：只切换可见面，不关闭任何面板（面板保活） */
  goHome(): void
  /** 从首页回到工作区（无面板时无操作） */
  enterWorkspace(): void
  focusPanel(paneId: string): void
  sendContext(to: PanelId, ctx: WorkbenchContext): void
  toggleFocus(): void
  setLibraryOpen(open: boolean): void
  setLibraryWidth(width: number): void
  setPaneFlex(paneId: string, flex: number): void
  resetPaneFlex(paneId: string): void
  /** 拖拽换位：把 from 槽移到 to 槽的位置，宽度比例随面板一起移动 */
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
    layout.surface = 'workspace'
    focusStamp.set(paneId, ++stampSeq)
  }

  function openPanel(id: PanelId, params?: PanelParams) {
    const def = panelDef(id)
    if (!def) return
    const same = layout.panes.filter((p) => p.panelId === id)

    // 单例且已打开：只聚焦，不新增槽位
    if (def.maxInstances === 1 && same.length) {
      if (params !== undefined) same[0].params = params
      focusPane(same[0].paneId)
      return
    }

    // 同类型多实例已满（网页面板）：不销毁已有内容，聚焦最近使用的实例并按需更新参数。
    // 为什么不再「替换最早实例」：桌面/列表单击本意是「再加一个」，静默覆盖已读内容会丢上下文。
    if (same.length >= def.maxInstances) {
      const target = same.reduce((best, p) =>
        (focusStamp.get(p.paneId) ?? 0) >= (focusStamp.get(best.paneId) ?? 0) ? p : best,
      )
      if (params !== undefined) target.params = params
      focusPane(target.paneId)
      return
    }

    // 新面板插到最前（第105轮）：最近打开的就在眼前，不用横向找
    if (layout.panes.length < MAX_PANES) {
      const pane: PaneState = {
        paneId: nextPaneId(layout.panes, id),
        panelId: id,
        params,
        flex: def.defaultFlex,
      }
      layout.panes.unshift(pane)
      focusPane(pane.paneId)
      return
    }

    // 槽位已满：替换当前激活槽（保留其宽度比例），并把它挪到最前
    const target =
      layout.panes.find((p) => p.paneId === layout.activePaneId) ?? layout.panes[layout.panes.length - 1]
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
    layout.panes.unshift(target)
    focusPane(target.paneId)
  }

  function togglePanel(id: PanelId) {
    const same = layout.panes.filter((p) => p.panelId === id)
    if (!same.length) {
      openPanel(id)
      return
    }
    // 「当前」= 工作区可见且激活槽属于该面板；此时再点一次表示关闭
    if (layout.surface === 'workspace' && same.some((p) => p.paneId === layout.activePaneId)) {
      closePanel(layout.activePaneId)
      return
    }
    const target = same.reduce((best, p) =>
      (focusStamp.get(p.paneId) ?? 0) >= (focusStamp.get(best.paneId) ?? 0) ? p : best,
    )
    focusPane(target.paneId)
  }

  function closePanel(paneId: string) {
    const idx = layout.panes.findIndex((p) => p.paneId === paneId)
    if (idx < 0) return
    layout.panes.splice(idx, 1)
    bus.dispose(paneId)
    focusStamp.delete(paneId)
    if (!layout.panes.length) {
      // 关掉最后一个面板 → 回首页，而不是停在一块空工作区
      layout.activePaneId = ''
      layout.surface = 'home'
      layout.mode = 'split'
      return
    }
    if (layout.activePaneId === paneId) {
      const next = layout.panes[Math.min(idx, layout.panes.length - 1)]
      layout.activePaneId = next.paneId
    }
  }

  function goHome() {
    layout.surface = 'home'
    layout.mode = 'split'
  }

  function enterWorkspace() {
    if (!layout.panes.length) return
    if (!layout.activePaneId) layout.activePaneId = layout.panes[0].paneId
    layout.surface = 'workspace'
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
    togglePanel,
    closePanel,
    goHome,
    enterWorkspace,
    focusPanel: focusPane,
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
