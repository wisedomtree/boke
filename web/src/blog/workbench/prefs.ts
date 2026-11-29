// 工作台个人化偏好：纯数据与校验（不发起请求，便于单测）。
// 这些内容随账号同步（ADR-102）；面板开合/宽度等会话布局仍在浏览器本地，见 useWorkspace。
import type { IconName } from '@/components/Ui/Icon'
import { PANEL_IDS, type PanelId } from './types'
import { panelDef, sortedPanels } from './registry'

export type PaperPattern = 'plain' | 'grain' | 'grid' | 'ruled'

/** 桌面壁纸：内置纸样或用户上传图；dim 为压暗强度，保证图标与文字始终可读 */
export interface Wallpaper {
  kind: 'paper' | 'upload'
  pattern: PaperPattern
  src: string
  dim: number
}

export interface Favorite {
  id: string
  title: string
  url: string
  icon: IconName
}

/** 桌面图标位置：key = `panel:<面板>` 或 `fav:<收藏>`，x/y 为网格坐标（不是像素） */
export interface DesktopIcon {
  key: string
  x: number
  y: number
}

/** 应用的外观覆盖：title/icon 为空表示沿用注册表 */
export interface AppStyle {
  title: string
  icon: IconName | ''
}

export interface WorkbenchPrefs {
  pinned: PanelId[]
  desktop: DesktopIcon[]
  favorites: Favorite[]
  apps: Partial<Record<PanelId, AppStyle>>
  wallpaper: Wallpaper
}

export const MAX_DESKTOP_X = 23
export const MAX_DESKTOP_Y = 59
const MAX_FAVORITES = 40

const ICON_RE = /^[a-z][a-z0-9-]{0,31}$/
const FAV_KEY_RE = /^fav:([A-Za-z0-9_-]{1,40})$/

export function desktopKey(id: PanelId): string {
  return `panel:${id}`
}

export function favKey(id: string): string {
  return `fav:${id}`
}

/** 桌面图标的 panelId（收藏图标返回 null） */
export function keyPanelId(key: string): PanelId | null {
  if (!key.startsWith('panel:')) return null
  const id = key.slice(6) as PanelId
  return PANEL_IDS.includes(id) ? id : null
}

export function keyFavId(key: string): string | null {
  return FAV_KEY_RE.exec(key)?.[1] ?? null
}

export function appPanelIds(): PanelId[] {
  return sortedPanels().filter((p) => p.kind === 'app').map((p) => p.id)
}

/** 默认：应用全部固定、全部上桌面，预置能力也上桌面（对话/记录是常用入口） */
export function defaultPrefs(): WorkbenchPrefs {
  const panels = sortedPanels()
  const desktop: DesktopIcon[] = panels.map((p, i) => ({ key: desktopKey(p.id), x: i % 5, y: Math.floor(i / 5) }))
  return {
    pinned: appPanelIds(),
    desktop,
    favorites: [],
    apps: {},
    wallpaper: { kind: 'paper', pattern: 'grain', src: '', dim: 0.12 },
  }
}

function clampInt(raw: unknown, max: number, fallback = 0): number {
  if (typeof raw !== 'number' || !Number.isFinite(raw)) return fallback
  return Math.min(max, Math.max(0, Math.round(raw)))
}

function normalizeIcon(raw: unknown): IconName | '' {
  return typeof raw === 'string' && ICON_RE.test(raw) ? (raw as IconName) : ''
}

function validHttpUrl(raw: unknown): string {
  if (typeof raw !== 'string' || !raw) return ''
  try {
    const u = new URL(raw)
    return u.protocol === 'http:' || u.protocol === 'https:' ? raw : ''
  } catch {
    return ''
  }
}

function parseFavorites(raw: unknown): Favorite[] {
  if (!Array.isArray(raw)) return []
  const out: Favorite[] = []
  const ids = new Set<string>()
  const urls = new Set<string>()
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const o = item as Record<string, unknown>
    const id = typeof o.id === 'string' ? o.id.trim() : ''
    const url = validHttpUrl(o.url)
    if (!id || !url || ids.has(id) || urls.has(url)) continue
    const title = typeof o.title === 'string' && o.title.trim() ? o.title.trim().slice(0, 80) : url
    ids.add(id)
    urls.add(url)
    out.push({ id, title, url, icon: normalizeIcon(o.icon) || 'link' })
    if (out.length >= MAX_FAVORITES) break
  }
  return out
}

function parseDesktop(raw: unknown, favorites: Favorite[]): DesktopIcon[] {
  if (!Array.isArray(raw)) return []
  const valid = new Set<string>(PANEL_IDS.map(desktopKey))
  for (const f of favorites) valid.add(favKey(f.id))
  const out: DesktopIcon[] = []
  const seen = new Set<string>()
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const o = item as Record<string, unknown>
    const key = typeof o.key === 'string' ? o.key : ''
    if (!valid.has(key) || seen.has(key)) continue
    seen.add(key)
    out.push({ key, x: clampInt(o.x, MAX_DESKTOP_X), y: clampInt(o.y, MAX_DESKTOP_Y) })
  }
  return out
}

/** 逐项校验并补默认值：坏数据只丢坏项，不整份回退（账号同步内容可能来自旧版本） */
export function parsePrefs(raw: unknown): WorkbenchPrefs {
  const base = defaultPrefs()
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return base
  const o = raw as Record<string, unknown>

  const pinned: PanelId[] = []
  if (Array.isArray(o.pinned)) {
    for (const id of o.pinned) {
      const pid = id as PanelId
      if (appPanelIds().includes(pid) && !pinned.includes(pid)) pinned.push(pid)
    }
  }

  const favorites = parseFavorites(o.favorites)

  const apps: Partial<Record<PanelId, AppStyle>> = {}
  if (o.apps && typeof o.apps === 'object' && !Array.isArray(o.apps)) {
    for (const [k, v] of Object.entries(o.apps as Record<string, unknown>)) {
      if (!PANEL_IDS.includes(k as PanelId) || !v || typeof v !== 'object') continue
      const s = v as Record<string, unknown>
      const title = typeof s.title === 'string' ? s.title.trim().slice(0, 40) : ''
      const icon = normalizeIcon(s.icon)
      if (title || icon) apps[k as PanelId] = { title, icon }
    }
  }

  const w = (o.wallpaper && typeof o.wallpaper === 'object' ? o.wallpaper : {}) as Record<string, unknown>
  const pattern = (['plain', 'grain', 'grid', 'ruled'] as const).includes(w.pattern as PaperPattern)
    ? (w.pattern as PaperPattern)
    : base.wallpaper.pattern
  const src = typeof w.src === 'string' && (w.src.startsWith('/api/') || validHttpUrl(w.src)) ? w.src : ''
  const wallpaper: Wallpaper = {
    kind: w.kind === 'upload' && src ? 'upload' : 'paper',
    pattern,
    src,
    dim: typeof w.dim === 'number' && Number.isFinite(w.dim) ? Math.min(0.7, Math.max(0, w.dim)) : base.wallpaper.dim,
  }

  // 只有「字段缺失」才回退默认摆放；显式清空（[]）表示用户确实不想要桌面图标
  const desktop = Array.isArray(o.desktop) ? parseDesktop(o.desktop, favorites) : base.desktop

  return {
    pinned,
    desktop,
    favorites,
    apps,
    wallpaper,
  }
}

export function isCellTaken(icons: DesktopIcon[], x: number, y: number, exceptKey?: string): DesktopIcon | undefined {
  return icons.find((i) => i.x === x && i.y === y && i.key !== exceptKey)
}

/** 顺序重排（保持数组顺序，按 5 列铺满）：用于「恢复默认排列」 */
export function reflowDesktop(icons: DesktopIcon[]): DesktopIcon[] {
  return icons.map((icon, i) => ({ ...icon, x: i % 5, y: Math.floor(i / 5) }))
}

/** 下一个空位（行优先），用于新增收藏/把应用放上桌面 */
export function nextFreeCell(icons: DesktopIcon[]): { x: number; y: number } {
  for (let y = 0; y <= MAX_DESKTOP_Y; y++) {
    for (let x = 0; x < 5; x++) {
      if (!isCellTaken(icons, x, y)) return { x, y }
    }
  }
  return { x: 0, y: 0 }
}

/** 应用/收藏在桌面上的显示名与图标：偏好覆盖优先，其次注册表，最后链接图标 */
export function iconMeta(
  key: string,
  prefs: WorkbenchPrefs,
): { title: string; icon: IconName; panelId: PanelId | null; url?: string } | null {
  const panelId = keyPanelId(key)
  if (panelId) {
    const def = panelDef(panelId)
    if (!def) return null
    const style = prefs.apps[panelId]
    return {
      title: style?.title || def.title,
      icon: (style?.icon || def.icon) as IconName,
      panelId,
    }
  }
  const favId = keyFavId(key)
  if (!favId) return null
  const fav = prefs.favorites.find((f) => f.id === favId)
  if (!fav) return null
  return { title: fav.title, icon: fav.icon, panelId: null, url: fav.url }
}

let favSeq = 0
export function newFavoriteId(): string {
  favSeq += 1
  return `f${Date.now().toString(36)}${favSeq}`
}
