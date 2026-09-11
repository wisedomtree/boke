// 与 boke-desktop Electron 壳通信：检测是否运行于壳内，并驱动内嵌 DeepSeek 视图。
// 在普通浏览器中（无 bokeEmbed）本模块全部空转，保持原有“浏览器打开”回退。
export interface BokeEmbedApi {
  isElectron: boolean
  mount(url?: string): void
  unmount(): void
  bounds(b: { x: number; y: number; width: number; height: number }): void
  clearLogin(): void
  openDataRoot(p: string): Promise<{ ok: boolean; error?: string }>
}

declare global {
  interface Window { bokeEmbed?: BokeEmbedApi }
}

export const DEEPSEEK_URL = 'https://chat.deepseek.com'

export const embedApi: BokeEmbedApi = {
  isElectron: !!window.bokeEmbed,
  mount(url) { window.bokeEmbed?.mount(url || DEEPSEEK_URL) },
  unmount() { window.bokeEmbed?.unmount() },
  bounds(b) { window.bokeEmbed?.bounds(b) },
  clearLogin() { window.bokeEmbed?.clearLogin() },
  openDataRoot(p: string) {
    return window.bokeEmbed?.openDataRoot(p) ?? Promise.resolve({ ok: false, error: 'not-electron' })
  },
}

// 把宿主元素的视口矩形同步给主进程，让 WebContentsView 精确贴合该元素
export interface Bounds { x: number; y: number; width: number; height: number }
export function syncEmbedBounds(el: HTMLElement | null): Bounds | null {
  if (!el) return null
  const r = el.getBoundingClientRect()
  if (r.width < 4 || r.height < 4) return null
  const b = { x: r.left, y: r.top, width: r.width, height: r.height }
  embedApi.bounds(b)
  return b
}