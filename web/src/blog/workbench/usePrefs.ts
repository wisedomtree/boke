// 工作台偏好 store：模块级单例，Shell / 桌面 / 设置弹窗共享同一份数据。
// 读取以账号同步为准（失败保留默认值，不影响使用）；写入防抖，避免拖动图标时逐帧请求。
import { reactive, watch } from 'vue'
import { workbenchApi, type WorkbenchPrefsDTO } from '@/api/workbench'
import { defaultPrefs, keyPanelId, parsePrefs, type WorkbenchPrefs } from './prefs'

const SAVE_DELAY = 500

const state = reactive<WorkbenchPrefs>(defaultPrefs())
let loaded = false
let ready = false
let timer: number | null = null
let inflight: Promise<void> | null = null

function validUrl(raw: string): boolean {
  try {
    const u = new URL(raw)
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

function toDTO(prefs: WorkbenchPrefs): WorkbenchPrefsDTO {
  const apps: WorkbenchPrefsDTO['apps'] = {}
  for (const [id, style] of Object.entries(prefs.apps)) {
    if (style) apps[id] = { title: style.title, icon: style.icon }
  }
  // 发送前再过滤一次：输入框里可能正停着非法 URL/重复地址，不能让这类中间态把整次保存打回 400
  const favorites = prefs.favorites.filter((f) => validUrl(f.url))
  const urls = new Set<string>()
  const cleanFavs = favorites.filter((f) => (urls.has(f.url) ? false : (urls.add(f.url), true)))
  const favKeys = new Set(cleanFavs.map((f) => `fav:${f.id}`))
  return {
    pinned: [...prefs.pinned],
    desktop: prefs.desktop
      .filter((i) => favKeys.has(i.key) || keyPanelId(i.key) !== null)
      .map((i) => ({ key: i.key, x: i.x, y: i.y })),
    favorites: cleanFavs.map((f) => ({ id: f.id, title: f.title, url: f.url, icon: f.icon })),
    apps,
    wallpaper: { ...prefs.wallpaper },
  }
}

/** 失败时静默：偏好不是关键路径，下次改动会再次尝试 */
async function save(): Promise<void> {
  if (!ready) return
  if (inflight) return inflight
  inflight = (async () => {
    try {
      await workbenchApi.putPrefs(toDTO(state))
    } catch {
      // 忽略：离线/未登录时保留本地状态
    } finally {
      inflight = null
    }
  })()
  return inflight
}

function scheduleSave() {
  if (timer !== null) window.clearTimeout(timer)
  timer = window.setTimeout(() => {
    timer = null
    void save()
  }, SAVE_DELAY)
}

watch(state, scheduleSave, { deep: true })

export function usePrefs() {
  return {
    prefs: state,
    /** 首次进入工作台时调用；重复调用只生效一次 */
    async load() {
      if (loaded) return
      loaded = true
      try {
        const r = await workbenchApi.getPrefs()
        if (r?.prefs) Object.assign(state, parsePrefs(r.prefs))
      } catch {
        // 后端未就绪/未登录：使用默认偏好，保证工作台可正常使用
      }
      // 载入完成才开启写回，避免把「载入结果」当成改动再存一遍
      ready = true
    },
    /** 立即保存（关闭弹窗、离开页面时调用） */
    async flush() {
      if (timer !== null) {
        window.clearTimeout(timer)
        timer = null
      }
      ready = true
      await save()
    },
    /** 恢复默认偏好（保留收藏，避免误删用户资产） */
    resetLayout() {
      const base = defaultPrefs()
      state.pinned = base.pinned
      state.desktop = base.desktop
      state.apps = base.apps
      state.wallpaper = base.wallpaper
    },
  }
}
