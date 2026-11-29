<script setup lang="ts">
// 工作台设置：应用 / 桌面 / 收藏 三页签。
// 所有修改直接写 usePrefs 单例（防抖同步账号），关闭弹窗时由 Shell 负责 flush。
import { computed, ref } from 'vue'
import Icon from '@/components/Ui/Icon'
import type { IconName } from '@/components/Ui/Icon'
import { http } from '@/api/client'
import { sortedPanels } from './registry'
import {
  desktopKey,
  favKey,
  isCellTaken,
  nextFreeCell,
  newFavoriteId,
  reflowDesktop,
  type Favorite,
  type PaperPattern,
  type Wallpaper,
} from './prefs'
import { usePrefs } from './usePrefs'
import type { PanelId } from './types'

const emit = defineEmits<{ (e: 'close'): void }>()
const { prefs, resetLayout } = usePrefs()

type Tab = 'apps' | 'desktop' | 'favorites'
const tab = ref<Tab>('apps')

const panels = sortedPanels()

// 可选图标：沿用全站线性图标子集，避免出现平台彩色 emoji
const ICON_CHOICES: IconName[] = [
  'trending', 'link', 'news', 'activity', 'chat', 'pencil', 'doc', 'note', 'file', 'folder',
  'star', 'grid', 'rss', 'github', 'chart', 'tag', 'cat', 'clock', 'calendar', 'image',
  'music', 'video', 'play', 'quote', 'code', 'mail', 'user', 'key', 'eye',
]

function appIcon(id: PanelId): IconName {
  return (prefs.apps[id]?.icon || panels.find((p) => p.id === id)?.icon || 'file') as IconName
}

function setAppTitle(id: PanelId, e: Event) {
  const value = (e.target as HTMLInputElement).value.trim().slice(0, 40)
  const current = prefs.apps[id] ?? { title: '', icon: '' as const }
  prefs.apps[id] = { ...current, title: value }
}

function setAppIcon(id: PanelId, icon: IconName | '') {
  const current = prefs.apps[id] ?? { title: '', icon: '' as const }
  prefs.apps[id] = { ...current, icon }
  iconEdit.value = null
}

const iconEdit = ref<PanelId | null>(null)

// ---- 应用：左栏固定 / 桌面显示 ----
const isPinned = (id: PanelId) => prefs.pinned.includes(id)
const isPinnedUi = (id: PanelId) => panels.find((p) => p.id === id)?.kind === 'app'

function togglePin(id: PanelId) {
  const at = prefs.pinned.indexOf(id)
  if (at >= 0) prefs.pinned.splice(at, 1)
  else prefs.pinned.push(id)
}

function movePin(id: PanelId, dir: -1 | 1) {
  const at = prefs.pinned.indexOf(id)
  const to = at + dir
  if (at < 0 || to < 0 || to >= prefs.pinned.length) return
  const [item] = prefs.pinned.splice(at, 1)
  prefs.pinned.splice(to, 0, item)
}

const onDesktop = (id: PanelId) => prefs.desktop.some((i) => i.key === desktopKey(id))

function toggleDesktop(id: PanelId) {
  const key = desktopKey(id)
  const at = prefs.desktop.findIndex((i) => i.key === key)
  if (at >= 0) {
    prefs.desktop.splice(at, 1)
    return
  }
  const cell = nextFreeCell(prefs.desktop)
  prefs.desktop.push({ key, ...cell })
}

// ---- 桌面：壁纸 ----
const PATTERNS: { id: PaperPattern; label: string }[] = [
  { id: 'plain', label: '素色' },
  { id: 'grain', label: '纸纹' },
  { id: 'grid', label: '方格' },
  { id: 'ruled', label: '横线' },
]

const uploadError = ref('')
const uploading = ref(false)
const fileEl = ref<HTMLInputElement | null>(null)

function setKind(kind: Wallpaper['kind']) {
  prefs.wallpaper.kind = kind
}

function setPattern(pattern: PaperPattern) {
  prefs.wallpaper.pattern = pattern
  prefs.wallpaper.kind = 'paper'
}

async function onPickFile(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file) return
  uploadError.value = ''
  uploading.value = true
  try {
    const r = await http.upload<{ url: string }>('/upload/image', file, 'file')
    prefs.wallpaper.src = r.url
    prefs.wallpaper.kind = 'upload'
  } catch (err) {
    uploadError.value = err instanceof Error ? err.message : '上传失败'
  } finally {
    uploading.value = false
    if (fileEl.value) fileEl.value.value = ''
  }
}

function resetDesktop() {
  prefs.desktop = reflowDesktop(prefs.desktop)
}

// ---- 收藏 ----
const newTitle = ref('')
const newUrl = ref('')
const addError = ref('')
const favIconEdit = ref<string | null>(null)
const lastGoodUrl = new Map<string, string>(prefs.favorites.map((f) => [f.id, f.url]))

function validHttp(raw: string): boolean {
  try {
    const u = new URL(raw)
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

function addFavorite() {
  addError.value = ''
  const url = newUrl.value.trim()
  if (!validHttp(url)) {
    addError.value = '请输入 http(s) 开头的完整链接'
    return
  }
  if (prefs.favorites.some((f) => f.url === url)) {
    addError.value = '这个地址已经收藏过了'
    return
  }
  const id = newFavoriteId()
  const title = newTitle.value.trim().slice(0, 80) || url
  prefs.favorites.push({ id, title, url, icon: 'link' })
  const cell = nextFreeCell(prefs.desktop)
  if (!isCellTaken(prefs.desktop, cell.x, cell.y)) prefs.desktop.push({ key: favKey(id), ...cell })
  lastGoodUrl.set(id, url)
  newTitle.value = ''
  newUrl.value = ''
}

function removeFavorite(fav: Favorite) {
  const i = prefs.favorites.findIndex((f) => f.id === fav.id)
  if (i >= 0) prefs.favorites.splice(i, 1)
  const d = prefs.desktop.findIndex((x) => x.key === favKey(fav.id))
  if (d >= 0) prefs.desktop.splice(d, 1)
  lastGoodUrl.delete(fav.id)
}

function moveFavorite(fav: Favorite, dir: -1 | 1) {
  const at = prefs.favorites.findIndex((f) => f.id === fav.id)
  const to = at + dir
  if (at < 0 || to < 0 || to >= prefs.favorites.length) return
  const [item] = prefs.favorites.splice(at, 1)
  prefs.favorites.splice(to, 0, item)
}

/** URL 离开输入框时校验：非法或重复则回退到上次有效值，避免把坏数据写进账号 */
function fixUrl(fav: Favorite) {
  const url = fav.url.trim()
  const good = lastGoodUrl.get(fav.id) ?? ''
  const dup = prefs.favorites.some((f) => f.id !== fav.id && f.url === url)
  if (!validHttp(url) || dup) {
    fav.url = good
    return
  }
  fav.url = url
  lastGoodUrl.set(fav.id, url)
}

function setFavIcon(fav: Favorite, icon: IconName) {
  fav.icon = icon
  favIconEdit.value = null
}

const favOnDesktop = (fav: Favorite) => prefs.desktop.some((i) => i.key === favKey(fav.id))

function toggleFavDesktop(fav: Favorite) {
  const key = favKey(fav.id)
  const at = prefs.desktop.findIndex((i) => i.key === key)
  if (at >= 0) {
    prefs.desktop.splice(at, 1)
    return
  }
  const cell = nextFreeCell(prefs.desktop)
  prefs.desktop.push({ key, ...cell })
}

const tabTitle = computed(() => ({ apps: '应用', desktop: '桌面', favorites: '收藏' })[tab.value])
</script>

<template>
  <div class="wbs-mask" @click.self="emit('close')">
    <div class="wbs" role="dialog" aria-modal="true" :aria-label="`工作台设置 · ${tabTitle}`">
      <header class="wbs-head">
        <b>工作台设置</b>
        <span class="wbs-spacer"></span>
        <button class="wbs-x" title="关闭" aria-label="关闭" @click="emit('close')">
          <Icon name="close" :size="14" />
        </button>
      </header>

      <nav class="wbs-tabs" role="tablist">
        <button :class="{ 'is-on': tab === 'apps' }" role="tab" @click="tab = 'apps'">应用</button>
        <button :class="{ 'is-on': tab === 'desktop' }" role="tab" @click="tab = 'desktop'">桌面</button>
        <button :class="{ 'is-on': tab === 'favorites' }" role="tab" @click="tab = 'favorites'">收藏</button>
      </nav>

      <div class="wbs-body">
        <!-- ===== 应用 ===== -->
        <section v-if="tab === 'apps'" class="wbs-pane">
          <p class="wbs-hint">「左栏」决定它是否常驻任务栏；「桌面」决定首页是否放图标。改名与图标只影响工作台内的显示。</p>
          <div v-for="def in panels" :key="def.id" class="wbs-row">
            <button class="wbs-ico" :title="'更换图标'" @click="iconEdit = iconEdit === def.id ? null : def.id">
              <Icon :name="appIcon(def.id)" :size="16" />
            </button>
            <div class="wbs-col">
              <input
                class="wbs-input"
                :value="prefs.apps[def.id]?.title ?? def.title"
                maxlength="40"
                :aria-label="`${def.title} 的显示名`"
                @change="setAppTitle(def.id, $event)"
              />
              <span class="wbs-sub">{{ def.kind === 'preset' ? '预置能力' : '应用' }} · {{ def.desc }}</span>
            </div>
            <label v-if="isPinnedUi(def.id)" class="wbs-check">
              <input type="checkbox" :checked="isPinned(def.id)" @change="togglePin(def.id)" />
              <span>左栏</span>
            </label>
            <div v-if="isPinnedUi(def.id) && isPinned(def.id)" class="wbs-arrows">
              <button title="上移" @click="movePin(def.id, -1)"><Icon name="arrow-back" :size="12" class="up" /></button>
              <button title="下移" @click="movePin(def.id, 1)"><Icon name="arrow-back" :size="12" class="down" /></button>
            </div>
            <label class="wbs-check">
              <input type="checkbox" :checked="onDesktop(def.id)" @change="toggleDesktop(def.id)" />
              <span>桌面</span>
            </label>
          </div>

          <div v-if="iconEdit" class="wbs-icon-row">
            <span class="wbs-icon-label">选择图标</span>
            <button
              v-for="ic in ICON_CHOICES"
              :key="ic"
              class="wbs-icon-btn"
              :class="{ 'is-on': (prefs.apps[iconEdit]?.icon || '') === ic }"
              :title="ic"
              @click="setAppIcon(iconEdit, ic)"
            >
              <Icon :name="ic" :size="14" />
            </button>
            <button class="wbs-icon-btn" title="恢复默认图标" @click="setAppIcon(iconEdit, '')">
              <Icon name="undo" :size="14" />
            </button>
          </div>

          <div class="wbs-actions">
            <button class="wbs-btn" @click="resetLayout()">恢复默认外观与排列</button>
          </div>
        </section>

        <!-- ===== 桌面 ===== -->
        <section v-else-if="tab === 'desktop'" class="wbs-pane">
          <p class="wbs-hint">壁纸只作用于工作台首页，不影响站点其它页面。上传的图片会存到你的账号数据里。</p>

          <div class="wbs-field">
            <span class="wbs-label">壁纸</span>
            <div class="wbs-seg">
              <button :class="{ 'is-on': prefs.wallpaper.kind === 'paper' }" @click="setKind('paper')">纸样</button>
              <button :class="{ 'is-on': prefs.wallpaper.kind === 'upload' }" @click="setKind('upload')">图片</button>
            </div>
          </div>

          <div v-if="prefs.wallpaper.kind === 'paper'" class="wbs-field">
            <span class="wbs-label">纹理</span>
            <div class="wbs-patterns">
              <button
                v-for="p in PATTERNS"
                :key="p.id"
                class="wbs-pat"
                :class="[`pat-${p.id}`, { 'is-on': prefs.wallpaper.pattern === p.id }]"
                @click="setPattern(p.id)"
              >
                <span class="wbs-pat-face"></span>
                <span>{{ p.label }}</span>
              </button>
            </div>
          </div>

          <div v-else class="wbs-field">
            <span class="wbs-label">图片</span>
            <div class="wbs-upload">
              <button class="wbs-btn" :disabled="uploading" @click="fileEl?.click()">
                {{ uploading ? '上传中…' : prefs.wallpaper.src ? '更换图片' : '上传图片' }}
              </button>
              <button v-if="prefs.wallpaper.src" class="wbs-btn" @click="prefs.wallpaper.src = ''; prefs.wallpaper.kind = 'paper'">清除</button>
              <input ref="fileEl" type="file" accept="image/png,image/jpeg,image/webp" hidden @change="onPickFile" />
            </div>
            <p v-if="uploadError" class="wbs-err">{{ uploadError }}</p>
          </div>

          <div class="wbs-field">
            <span class="wbs-label">压暗</span>
            <input v-model.number="prefs.wallpaper.dim" class="wbs-range" type="range" min="0" max="0.6" step="0.02" />
            <span class="wbs-val">{{ Math.round(prefs.wallpaper.dim * 100) }}%</span>
          </div>

          <div class="wbs-actions">
            <button class="wbs-btn" @click="resetDesktop()">重置图标排列</button>
          </div>
        </section>

        <!-- ===== 收藏 ===== -->
        <section v-else class="wbs-pane">
          <p class="wbs-hint">收藏 = 常去的网页。点击后在工作台里以「网页」面板打开；同一地址只会收藏一次。</p>

          <div class="wbs-add">
            <input v-model="newTitle" class="wbs-input" placeholder="名称（可留空）" maxlength="80" />
            <input v-model="newUrl" class="wbs-input wbs-url" placeholder="https://example.com" @keyup.enter="addFavorite" />
            <button class="wbs-btn" @click="addFavorite">添加</button>
          </div>
          <p v-if="addError" class="wbs-err">{{ addError }}</p>

          <div v-for="fav in prefs.favorites" :key="fav.id" class="wbs-row">
            <button class="wbs-ico" title="更换图标" @click="favIconEdit = favIconEdit === fav.id ? null : fav.id">
              <Icon :name="fav.icon" :size="16" />
            </button>
            <div class="wbs-col">
              <input v-model="fav.title" class="wbs-input" maxlength="80" aria-label="收藏名称" />
              <input v-model="fav.url" class="wbs-input wbs-url" aria-label="收藏地址" @blur="fixUrl(fav)" />
            </div>
            <label class="wbs-check">
              <input type="checkbox" :checked="favOnDesktop(fav)" @change="toggleFavDesktop(fav)" />
              <span>桌面</span>
            </label>
            <div class="wbs-arrows">
              <button title="上移" @click="moveFavorite(fav, -1)"><Icon name="arrow-back" :size="12" class="up" /></button>
              <button title="下移" @click="moveFavorite(fav, 1)"><Icon name="arrow-back" :size="12" class="down" /></button>
            </div>
            <button class="wbs-del" title="删除收藏" @click="removeFavorite(fav)">
              <Icon name="close" :size="13" />
            </button>
          </div>

          <div v-if="favIconEdit" class="wbs-icon-row">
            <span class="wbs-icon-label">选择图标</span>
            <button
              v-for="ic in ICON_CHOICES"
              :key="ic"
              class="wbs-icon-btn"
              :class="{ 'is-on': prefs.favorites.find((f) => f.id === favIconEdit)?.icon === ic }"
              :title="ic"
              @click="setFavIcon(prefs.favorites.find((f) => f.id === favIconEdit)!, ic)"
            >
              <Icon :name="ic" :size="14" />
            </button>
          </div>

          <p v-if="!prefs.favorites.length" class="wbs-empty">还没有收藏，添加一个常用地址试试。</p>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.wbs-mask{position:fixed;inset:0;z-index:60;background:rgba(0,0,0,.42);display:flex;align-items:center;justify-content:center;padding:24px}
.wbs{width:min(720px,100%);max-height:min(78vh,720px);display:flex;flex-direction:column;background:var(--surface-2);border:1px solid var(--line);border-radius:14px;box-shadow:0 18px 48px rgba(0,0,0,.28);overflow:hidden}
.wbs-head{display:flex;align-items:center;gap:8px;padding:12px 14px;border-bottom:1px solid var(--line);font-size:13px;color:var(--ink)}
.wbs-spacer{flex:1}
.wbs-x{width:26px;height:26px;border-radius:7px;border:1px solid transparent;background:transparent;color:var(--ink-3);cursor:pointer;display:inline-flex;align-items:center;justify-content:center}
.wbs-x:hover{background:var(--surface-3);color:var(--ink);border-color:var(--line)}
.wbs-tabs{display:flex;gap:2px;padding:8px 12px 0;border-bottom:1px solid var(--line)}
.wbs-tabs button{border:1px solid transparent;background:transparent;color:var(--ink-3);font-size:12.5px;padding:6px 12px;border-radius:8px 8px 0 0;cursor:pointer}
.wbs-tabs button:hover{color:var(--ink)}
.wbs-tabs button.is-on{color:var(--ink);background:var(--surface-3);border-color:var(--line);border-bottom-color:transparent}
.wbs-body{flex:1;min-height:0;overflow:auto;padding:12px 14px 16px}
.wbs-pane{display:flex;flex-direction:column;gap:8px}
.wbs-hint{font-size:11.5px;color:var(--ink-3);line-height:1.7;margin:0 0 4px}
.wbs-row{display:flex;align-items:center;gap:9px;padding:8px;border:1px solid var(--line);border-radius:10px;background:var(--surface-3)}
.wbs-ico{flex:0 0 auto;width:30px;height:30px;border-radius:8px;border:1px solid var(--line);background:var(--surface-4);color:var(--ink);display:grid;place-items:center;cursor:pointer}
.wbs-col{flex:1;min-width:0;display:flex;flex-direction:column;gap:3px}
.wbs-input{width:100%;min-width:0;font-size:12px;color:var(--ink);background:var(--surface-2);border:1px solid var(--line);border-radius:7px;padding:4px 7px;outline:none}
.wbs-input:focus{border-color:color-mix(in srgb,var(--brand) 45%,var(--line))}
.wbs-sub{font-size:10.5px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wbs-check{flex:0 0 auto;display:inline-flex;align-items:center;gap:4px;font-size:11px;color:var(--ink-2);cursor:pointer;user-select:none}
.wbs-check input{width:13px;height:13px;accent-color:var(--brand)}
.wbs-arrows{display:inline-flex;flex-direction:column;gap:1px}
.wbs-arrows button{width:18px;height:14px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink-3);border-radius:4px;cursor:pointer;display:grid;place-items:center;padding:0}
.wbs-arrows button:hover{color:var(--ink)}
.wbs-arrows .up{transform:rotate(90deg)}
.wbs-arrows .down{transform:rotate(-90deg)}
.wbs-del{width:22px;height:22px;border-radius:6px;border:1px solid transparent;background:transparent;color:var(--ink-3);cursor:pointer;display:grid;place-items:center}
.wbs-del:hover{color:#c2453f;border-color:color-mix(in srgb,#c2453f 30%,var(--line))}
.wbs-icon-row{display:flex;flex-wrap:wrap;align-items:center;gap:4px;padding:8px;border:1px dashed var(--line);border-radius:10px}
.wbs-icon-label{font-size:11px;color:var(--ink-3);margin-right:4px}
.wbs-icon-btn{width:26px;height:26px;border-radius:7px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink-2);cursor:pointer;display:grid;place-items:center}
.wbs-icon-btn:hover{color:var(--ink);background:var(--surface-4)}
.wbs-icon-btn.is-on{color:var(--accent);border-color:color-mix(in srgb,var(--accent) 40%,var(--line))}
.wbs-actions{display:flex;gap:8px;padding-top:4px}
.wbs-btn{border:1px solid var(--line);background:var(--surface-3);color:var(--ink);border-radius:8px;padding:5px 11px;font-size:12px;cursor:pointer}
.wbs-btn:hover{background:var(--surface-4)}
.wbs-btn:disabled{opacity:.6;cursor:default}
.wbs-field{display:flex;align-items:center;gap:10px;padding:8px;border:1px solid var(--line);border-radius:10px;background:var(--surface-3)}
.wbs-label{flex:0 0 48px;font-size:11.5px;color:var(--ink-3)}
.wbs-seg{display:inline-flex;gap:2px;background:var(--surface-2);border:1px solid var(--line);border-radius:8px;padding:2px}
.wbs-seg button{border:0;background:transparent;color:var(--ink-3);font-size:11.5px;padding:3px 12px;border-radius:6px;cursor:pointer}
.wbs-seg button.is-on{background:var(--surface-4);color:var(--ink)}
.wbs-patterns{display:flex;gap:6px;flex-wrap:wrap}
.wbs-pat{display:flex;flex-direction:column;align-items:center;gap:4px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink-3);border-radius:8px;padding:5px 8px;font-size:10.5px;cursor:pointer}
.wbs-pat-face{width:44px;height:24px;border-radius:5px;background-color:var(--surface-3);border:1px solid var(--line)}
.wbs-pat.pat-grain .wbs-pat-face{background-image:repeating-linear-gradient(0deg,color-mix(in srgb,var(--ink) 7%,transparent) 0 1px,transparent 1px 3px),repeating-linear-gradient(90deg,color-mix(in srgb,var(--ink) 5%,transparent) 0 1px,transparent 1px 4px)}
.wbs-pat.pat-grid .wbs-pat-face{background-image:repeating-linear-gradient(0deg,color-mix(in srgb,var(--ink) 8%,transparent) 0 1px,transparent 1px 8px),repeating-linear-gradient(90deg,color-mix(in srgb,var(--ink) 8%,transparent) 0 1px,transparent 1px 8px)}
.wbs-pat.pat-ruled .wbs-pat-face{background-image:repeating-linear-gradient(0deg,color-mix(in srgb,var(--ink) 8%,transparent) 0 1px,transparent 1px 8px)}
.wbs-pat.is-on{border-color:color-mix(in srgb,var(--accent) 40%,var(--line));color:var(--ink)}
.wbs-upload{display:flex;gap:8px;flex-wrap:wrap}
.wbs-range{flex:1;min-width:120px;accent-color:var(--brand)}
.wbs-val{font-size:11px;color:var(--ink-3);width:34px;text-align:right}
.wbs-add{display:flex;gap:6px;flex-wrap:wrap}
.wbs-add .wbs-input{flex:1;min-width:120px}
.wbs-add .wbs-url{flex:2;min-width:180px}
.wbs-err{font-size:11px;color:#c2453f;margin:0}
.wbs-empty{font-size:11.5px;color:var(--ink-3)}
</style>
