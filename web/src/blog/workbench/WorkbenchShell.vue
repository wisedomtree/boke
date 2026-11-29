<script setup lang="ts">
// 工作台容器：左栏 = 手机桌面式任务栏（首页 / 固定应用 + 运行中面板 / 工作台设置），
// 右区 = 首页桌面（壁纸 + 网格图标）或面板工作区。两个「面」同时挂载，切换只改可见性，
// 所以回到首页不会关闭或重建任何面板（第105轮核心诉求）。
// 面板业务全部下沉到 panels/*，这里只管理布局、任务栏与偏好入口。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '@/components/Ui/Icon'
import type { IconName } from '@/components/Ui/Icon'
import Split from '@/components/Ui/Split.vue'
import { panelDef } from './registry'
import WorkbenchDesktop from './WorkbenchDesktop.vue'
import WorkbenchPane from './WorkbenchPane.vue'
import WorkbenchSettings from './WorkbenchSettings.vue'
import { MAX_LIBRARY_WIDTH, MIN_LIBRARY_WIDTH, useWorkspace } from './useWorkspace'
import { usePrefs } from './usePrefs'
import type { PanelId, PaneState } from './types'

const ws = useWorkspace()
const layout = ws.layout
const { prefs } = usePrefs()

const isFocus = computed(() => layout.mode === 'focus')
const onHome = computed(() => layout.surface === 'home')

// ---- 首页 / 工作区 ----
function launchKey(key: string) {
  if (key.startsWith('panel:')) {
    ws.openPanel(key.slice(6) as PanelId)
    return
  }
  if (key.startsWith('fav:')) {
    const fav = prefs.favorites.find((f) => f.id === key.slice(4))
    if (fav) ws.openPanel('web', { url: fav.url, title: fav.title })
  }
}

// ---- 左栏任务栏：固定应用 + 运行中面板 ----
function appTitle(id: PanelId): string {
  return prefs.apps[id]?.title || panelDef(id)?.title || id
}

function appIcon(id: PanelId): IconName {
  return (prefs.apps[id]?.icon || panelDef(id)?.icon || 'file') as IconName
}

interface RailItem {
  key: string
  panelId: PanelId
  title: string
  icon: IconName
  kind: 'pin' | 'pane'
  active: boolean
  count: number
  running: boolean
}

const railItems = computed<RailItem[]>(() => {
  const items: RailItem[] = []
  const pinned = new Set(prefs.pinned)
  const activeInWorkspace = layout.surface === 'workspace'

  for (const id of prefs.pinned) {
    if (!panelDef(id)) continue
    const same = layout.panes.filter((p) => p.panelId === id)
    items.push({
      key: `pin:${id}`,
      panelId: id,
      title: appTitle(id),
      icon: appIcon(id),
      kind: 'pin',
      active: activeInWorkspace && same.some((p) => p.paneId === layout.activePaneId),
      count: same.length,
      running: same.length > 0,
    })
  }

  // 预置面板与未固定的应用实例：一个窗口一条，顺序跟随工作区里的槽位顺序
  for (const pane of layout.panes) {
    if (pinned.has(pane.panelId)) continue
    const def = panelDef(pane.panelId)
    if (!def) continue
    const same = layout.panes.filter((p) => p.panelId === pane.panelId)
    const nth = same.findIndex((p) => p.paneId === pane.paneId) + 1
    items.push({
      key: `pane:${pane.paneId}`,
      panelId: pane.panelId,
      title: same.length > 1 ? `${appTitle(pane.panelId)} ${nth}` : appTitle(pane.panelId),
      icon: appIcon(pane.panelId),
      kind: 'pane',
      active: activeInWorkspace && pane.paneId === layout.activePaneId,
      count: 1,
      running: true,
    })
  }
  return items
})

// 单击判定延迟 200ms：给双击「再开一份」留出窗口，避免一次双击先触发两次切换
const CLICK_DELAY = 200
let clickTimer: number | null = null
let pendingItem: RailItem | null = null

function doSingle(item: RailItem) {
  if (item.kind === 'pin') {
    ws.togglePanel(item.panelId)
    return
  }
  const paneId = item.key.slice(5)
  if (layout.surface === 'workspace' && layout.activePaneId === paneId) ws.closePanel(paneId)
  else ws.focusPanel(paneId)
}

function onRailClick(item: RailItem) {
  if (clickTimer !== null) window.clearTimeout(clickTimer)
  pendingItem = item
  clickTimer = window.setTimeout(() => {
    clickTimer = null
    const target = pendingItem
    pendingItem = null
    if (target) doSingle(target)
  }, CLICK_DELAY)
}

function onRailDblClick(item: RailItem) {
  if (clickTimer !== null) {
    window.clearTimeout(clickTimer)
    clickTimer = null
    pendingItem = null
    // 双击的第一次点击不再执行单机语义，直接按「再开一份」
    ws.openPanel(item.panelId)
    return
  }
  ws.openPanel(item.panelId)
}

// 左键按住拖动排序：固定项重排 prefs.pinned，运行项重排工作区槽位顺序
let dragItem: RailItem | null = null

function onRailDragStart(item: RailItem, e: DragEvent) {
  dragItem = item
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', item.key)
  }
}

function onRailDrop(target: RailItem) {
  const src = dragItem
  dragItem = null
  if (!src || src.key === target.key) return
  if (src.kind === 'pin' && target.kind === 'pin') {
    const from = prefs.pinned.indexOf(src.panelId)
    const to = prefs.pinned.indexOf(target.panelId)
    if (from < 0 || to < 0) return
    const [moved] = prefs.pinned.splice(from, 1)
    prefs.pinned.splice(to, 0, moved)
    return
  }
  if (src.kind === 'pane' && target.kind === 'pane') {
    ws.movePane(src.key.slice(5), target.key.slice(5))
  }
}

// ---- 工作台设置弹窗 ----
const settingsOpen = ref(false)

// ---- 窄视口（<900px）：左栏变抽屉，只显示激活槽 ----
const narrow = ref(false)
const drawerOpen = ref(false)
let mq: MediaQueryList | null = null

function syncNarrow() {
  const next = mq ? mq.matches : false
  narrow.value = next
  if (!next) drawerOpen.value = false
}

function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  if (settingsOpen.value) {
    settingsOpen.value = false
    return
  }
  if (drawerOpen.value) {
    drawerOpen.value = false
    return
  }
  if (layout.mode === 'focus') ws.toggleFocus()
}

onMounted(() => {
  void usePrefs().load()
  mq = window.matchMedia('(max-width: 900px)')
  syncNarrow()
  mq.addEventListener('change', syncNarrow)
  window.addEventListener('keydown', onKey)
})

onBeforeUnmount(() => {
  if (clickTimer !== null) window.clearTimeout(clickTimer)
  mq?.removeEventListener('change', syncNarrow)
  window.removeEventListener('keydown', onKey)
  ws.dispose()
  void usePrefs().flush()
})

// ---- 左栏：与展示页同位置、同材质；收起时切成 rail ----
const sideStyle = computed(() =>
  !narrow.value && layout.libraryOpen ? { width: `${layout.libraryWidth}px` } : undefined,
)

function toggleLibrary() {
  if (narrow.value) drawerOpen.value = !drawerOpen.value
  else ws.setLibraryOpen(!layout.libraryOpen)
}

// ---- 槽位可见性：首页只隐藏工作区；分栏模式下全部可见 ----
function paneVisible(pane: PaneState) {
  if (layout.surface !== 'workspace') return false
  if (narrow.value || isFocus.value) return pane.paneId === layout.activePaneId
  return true
}

// 槽位宽度一律按「归一化比例」分配：flex-grow 之和必须为 1。
const totalFlex = computed(() => layout.panes.reduce((sum, p) => sum + p.flex, 0) || 1)

function slotStyle(pane: PaneState) {
  const minWidth = panelDef(pane.panelId)?.minWidth ?? 280
  return { flexGrow: pane.flex / totalFlex.value, flexBasis: 0, minWidth: `min(${minWidth}px, 30%)` }
}

function paneTitle(pane: PaneState) {
  return appTitle(pane.panelId) || pane.paneId
}

// ---- 槽位分隔条：把像素位移换算成相邻两槽的 flex 比例 ----
const panesEl = ref<HTMLElement | null>(null)
const dragging = ref(false)

interface DragState {
  left: PaneState
  right: PaneState
  startX: number
  leftW: number
  rightW: number
  totalFlex: number
}
let drag: DragState | null = null

function onSplitDown(index: number, e: MouseEvent) {
  if (narrow.value || isFocus.value) return
  const left = layout.panes[index]
  const right = layout.panes[index + 1]
  if (!left || !right || !panesEl.value) return
  const leftEl = panesEl.value.querySelector<HTMLElement>(`[data-slot-id="${left.paneId}"]`)
  const rightEl = panesEl.value.querySelector<HTMLElement>(`[data-slot-id="${right.paneId}"]`)
  if (!leftEl || !rightEl) return

  e.preventDefault()
  drag = {
    left,
    right,
    startX: e.clientX,
    leftW: leftEl.getBoundingClientRect().width,
    rightW: rightEl.getBoundingClientRect().width,
    totalFlex: left.flex + right.flex,
  }
  dragging.value = true
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
  window.addEventListener('mousemove', onSplitMove)
  window.addEventListener('mouseup', onSplitUp)
}

function onSplitMove(e: MouseEvent) {
  if (!drag) return
  const leftMin = panelDef(drag.left.panelId)?.minWidth ?? 280
  const rightMin = panelDef(drag.right.panelId)?.minWidth ?? 280
  const total = drag.leftW + drag.rightW
  if (total <= leftMin + rightMin) return
  const leftNext = Math.max(leftMin, Math.min(total - rightMin, drag.leftW + (e.clientX - drag.startX)))
  const ratio = leftNext / total
  drag.left.flex = drag.totalFlex * ratio
  drag.right.flex = drag.totalFlex * (1 - ratio)
}

function onSplitUp() {
  if (!drag) return
  drag = null
  dragging.value = false
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
  window.removeEventListener('mousemove', onSplitMove)
  window.removeEventListener('mouseup', onSplitUp)
}

function onSplitReset(index: number) {
  const left = layout.panes[index]
  const right = layout.panes[index + 1]
  if (!left || !right) return
  left.flex = panelDef(left.panelId)?.defaultFlex ?? 0.5
  right.flex = panelDef(right.panelId)?.defaultFlex ?? 0.5
}

function onSplitKey(index: number, e: KeyboardEvent) {
  if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
  const left = layout.panes[index]
  const right = layout.panes[index + 1]
  if (!left || !right) return
  e.preventDefault()
  const total = left.flex + right.flex
  const delta = total * 0.06 * (e.key === 'ArrowRight' ? 1 : -1)
  const next = Math.max(0.1, Math.min(total - 0.1, left.flex + delta))
  left.flex = next
  right.flex = total - next
}

const pinCount = computed(() => prefs.pinned.length)
</script>

<template>
  <div class="wb-root" :class="{ 'is-dragging': dragging, 'is-narrow': narrow }">
    <div v-if="narrow && drawerOpen && !isFocus" class="wb-mask" @click="drawerOpen = false"></div>

    <aside
      v-if="!isFocus && (!narrow || drawerOpen)"
      class="wb-side"
      :class="{ 'is-rail': !narrow && !layout.libraryOpen, 'is-drawer': narrow }"
      :style="sideStyle"
    >
      <template v-if="narrow || layout.libraryOpen">
        <!-- 顶部：首页（桌面） -->
        <div class="wb-side-top">
          <button class="wb-home-btn" :class="{ 'is-on': onHome }" title="首页（桌面）" @click="ws.goHome()">
            <Icon name="grid" :size="14" />
            <span>首页</span>
          </button>
          <span class="wb-spacer"></span>
          <button class="wb-lib-toggle" :title="narrow ? '关闭' : '收起'" @click="toggleLibrary">
            <Icon name="arrow-back" :size="14" />
          </button>
        </div>

        <!-- 中部：固定应用 + 运行中面板（桌面任务栏） -->
        <div class="wb-rail-list" role="list">
          <button
            v-for="item in railItems"
            :key="item.key"
            class="wb-rail-item"
            :class="{ 'is-active': item.active, 'is-running': item.running, 'is-pin': item.kind === 'pin' }"
            :title="item.kind === 'pin' ? `${item.title}（双击再开一份；按住拖动排序）` : `${item.title}（单击切换/关闭；按住拖动排序）`"
            draggable="true"
            @click="onRailClick(item)"
            @dblclick="onRailDblClick(item)"
            @dragstart="onRailDragStart(item, $event)"
            @dragover.prevent
            @drop.prevent="onRailDrop(item)"
          >
            <span class="wb-rail-ico" aria-hidden="true"><Icon :name="item.icon" :size="15" /></span>
            <span class="wb-rail-name">{{ item.title }}</span>
            <span v-if="item.count > 1" class="wb-rail-count">{{ item.count }}</span>
            <span v-if="item.running" class="wb-rail-dot" aria-hidden="true"></span>
          </button>
          <p v-if="!railItems.length" class="wb-rail-empty">从桌面图标启动应用</p>
        </div>

        <!-- 底部：工作台设置 -->
        <div class="wb-side-foot">
          <button class="wb-foot-btn" title="工作台设置：应用 / 桌面 / 收藏" @click="settingsOpen = true">
            <Icon name="gear" :size="14" />
            <span>工作台设置</span>
            <span v-if="pinCount" class="wb-foot-badge">{{ pinCount }}</span>
          </button>
        </div>
      </template>

      <!-- 收起态：只留图标 -->
      <template v-else>
        <button class="wb-rail-btn" :class="{ 'is-on': onHome }" title="首页（桌面）" @click="ws.goHome()">
          <Icon name="grid" :size="16" />
        </button>
        <button
          v-for="item in railItems"
          :key="item.key"
          class="wb-rail-btn"
          :class="{ 'is-open': item.running, 'is-active': item.active }"
          :title="item.title"
          @click="onRailClick(item)"
          @dblclick="onRailDblClick(item)"
        >
          <Icon :name="item.icon" :size="16" />
        </button>
        <span class="wb-spacer"></span>
        <button class="wb-rail-btn" title="工作台设置" @click="settingsOpen = true">
          <Icon name="gear" :size="16" />
        </button>
        <button class="wb-rail-btn" title="展开左栏" @click="toggleLibrary">
          <Icon name="arrow-r" :size="14" />
        </button>
      </template>
    </aside>

    <Split
      v-if="!narrow && !isFocus"
      :model-value="layout.libraryWidth"
      :dir="1"
      :min="MIN_LIBRARY_WIDTH"
      :max="MAX_LIBRARY_WIDTH"
      @update:model-value="ws.setLibraryWidth($event)"
    />

    <main class="wb-frame mid-face" data-mid-face="workbench">
      <div class="mid-body">
        <!-- 工作区细栏：只保留工作台标识与全局动作，不再放每个面板的标题栏 -->
        <header v-if="!onHome" class="wb-bar">
          <span class="wb-bar-title">工作台</span>
          <span class="wb-spacer"></span>
          <button class="wb-icon-btn" title="回到首页（保留面板）" aria-label="回到首页" @click="ws.goHome()">
            <Icon name="grid" :size="14" />
          </button>
          <button
            class="wb-icon-btn"
            :title="isFocus ? '退出专注' : '专注当前'"
            :aria-label="isFocus ? '退出专注' : '专注当前'"
            @click="ws.toggleFocus()"
          >
            <Icon :name="isFocus ? 'collapse' : 'expand'" :size="14" />
          </button>
        </header>

        <!-- 工作区：用 v-show 保活，回首页时面板不卸载、不重新请求 -->
        <div v-show="!onHome" class="wb-main">
          <div v-if="narrow && !isFocus && layout.panes.length > 1" class="wb-switch">
            <button
              v-for="pane in layout.panes"
              :key="pane.paneId"
              :class="{ 'is-active': pane.paneId === layout.activePaneId }"
              @click="ws.focusPanel(pane.paneId)"
            >
              {{ paneTitle(pane) }}
            </button>
          </div>

          <div ref="panesEl" v-if="layout.panes.length" class="wb-panes">
            <template v-for="(pane, i) in layout.panes" :key="pane.paneId">
              <div v-show="paneVisible(pane)" class="wb-slot" :data-slot-id="pane.paneId" :style="slotStyle(pane)">
                <WorkbenchPane
                  :pane="pane"
                  :active="pane.paneId === layout.activePaneId"
                  :visible="paneVisible(pane)"
                  :workspace="ws"
                  @focus="ws.focusPanel(pane.paneId)"
                  @close="ws.closePanel(pane.paneId)"
                />
              </div>
              <div
                v-if="!narrow && !isFocus && i < layout.panes.length - 1"
                class="wb-split"
                role="separator"
                aria-orientation="vertical"
                tabindex="0"
                title="拖动调宽；双击复位；方向键微调"
                @mousedown="onSplitDown(i, $event)"
                @dblclick="onSplitReset(i)"
                @keydown="onSplitKey(i, $event)"
              ></div>
            </template>
          </div>
        </div>

        <!-- 首页：桌面（壁纸 + 图标）。与工作区同时存在，切换仅改可见性 -->
        <WorkbenchDesktop v-if="onHome" @launch="launchKey" @settings="settingsOpen = true" />
      </div>
    </main>

    <WorkbenchSettings v-if="settingsOpen" @close="settingsOpen = false" />
  </div>
</template>

<style scoped>
/* ===== 页级骨架：严格镜像展示页（.bv-sc / .sc-side / .sc-frame） ===== */
.wb-root{position:relative;display:flex;align-items:stretch;width:100%;min-width:0}
.wb-side{flex-shrink:0;width:236px;min-height:0;background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);padding:12px 10px;display:flex;flex-direction:column;gap:10px;
  transition:transform var(--dur-page) var(--ease-soft),opacity var(--dur-page) ease}
.wb-side.is-rail{width:46px;padding:6px 4px;align-items:center;gap:5px}
.wb-side.is-drawer{position:absolute;left:0;top:0;bottom:0;width:min(300px,86%);padding:12px 10px;z-index:22;background:var(--surface-4);box-shadow:0 10px 30px rgba(0,0,0,.24)}
.wb-mask{position:absolute;inset:0;background:rgba(0,0,0,.34);z-index:21}

.wb-frame{flex:1;min-width:0;position:relative;background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);overflow:hidden;padding:8px;height:calc(100vh - var(--tb-h,58px) - 16px * var(--mgap,1) - 16px);min-height:420px;display:flex}
.wb-frame .mid-body{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column}

/* ===== 左栏顶部：首页 + 收起 ===== */
.wb-side-top{display:flex;align-items:center;gap:6px;padding-bottom:8px;border-bottom:1px solid var(--line);min-width:0}
.wb-home-btn{display:inline-flex;align-items:center;gap:7px;padding:5px 9px;border-radius:8px;border:1px solid transparent;background:transparent;color:var(--ink-2);font-size:12px;font-weight:700;cursor:pointer;min-width:0}
.wb-home-btn:hover{background:var(--surface-3);color:var(--ink)}
.wb-home-btn.is-on{background:var(--surface-4);border-color:var(--line);color:var(--ink)}
.wb-lib-toggle{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border:1px solid transparent;background:transparent;color:var(--ink-3);cursor:pointer;border-radius:7px}
.wb-lib-toggle:hover{background:var(--surface-3);color:var(--ink);border-color:var(--line)}

/* ===== 左栏中部：任务栏（固定应用 + 运行中面板） =====
   固定项与运行项共用条目外观；「运行中」用右侧小圆点表示，「当前」用底色与左细条表示。 */
.wb-rail-list{flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;gap:2px;padding-right:2px}
.wb-rail-item{position:relative;display:flex;align-items:center;gap:9px;text-align:left;padding:7px 8px;border-radius:9px;border:1px solid transparent;background:transparent;cursor:pointer;color:var(--ink);min-width:0;
  transition:background var(--dur-fast),border-color var(--dur-fast)}
.wb-rail-item:hover{background:var(--surface-3)}
.wb-rail-item.is-active{background:var(--surface-4);border-color:var(--line)}
.wb-rail-item.is-active::before{content:'';position:absolute;left:2px;top:50%;transform:translateY(-50%);width:2px;height:15px;border-radius:2px;background:var(--accent)}
.wb-rail-ico{flex:0 0 auto;width:24px;height:24px;border-radius:7px;display:grid;place-items:center;color:var(--ink-2);background:var(--surface-3);border:1px solid var(--line)}
.wb-rail-item.is-active .wb-rail-ico,.wb-rail-item:hover .wb-rail-ico{color:var(--ink)}
.wb-rail-name{flex:1;min-width:0;font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wb-rail-count{flex:0 0 auto;min-width:15px;height:15px;padding:0 4px;border-radius:999px;display:inline-flex;align-items:center;justify-content:center;
  font-size:10px;font-weight:700;color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,transparent);border:1px solid color-mix(in srgb,var(--accent) 22%,var(--line))}
.wb-rail-dot{flex:0 0 auto;width:5px;height:5px;border-radius:50%;background:var(--ink-3)}
.wb-rail-item.is-active .wb-rail-dot{background:var(--accent)}
.wb-rail-empty{font-size:11.5px;color:var(--ink-3);line-height:1.7;margin:8px 4px;text-align:center}

/* ===== 左栏底部：工作台设置 ===== */
.wb-side-foot{padding-top:8px;border-top:1px solid var(--line)}
.wb-foot-btn{width:100%;display:flex;align-items:center;gap:8px;padding:6px 8px;border-radius:8px;border:1px solid transparent;background:transparent;color:var(--ink-2);font-size:12px;cursor:pointer}
.wb-foot-btn:hover{background:var(--surface-3);color:var(--ink);border-color:var(--line)}
.wb-foot-badge{margin-left:auto;font-size:10px;color:var(--ink-3);border:1px solid var(--line);border-radius:99px;padding:0 6px;line-height:15px}

.wb-rail-btn{position:relative;width:34px;height:34px;border:1px solid transparent;background:transparent;border-radius:9px;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;color:var(--ink-2);transition:background var(--dur-fast),color var(--dur-fast)}
.wb-rail-btn:hover{background:var(--surface-3);color:var(--ink)}
.wb-rail-btn.is-open{color:var(--ink)}
.wb-rail-btn.is-open::after{content:'';position:absolute;right:4px;top:5px;width:5px;height:5px;border-radius:50%;background:var(--ink-3)}
.wb-rail-btn.is-active{background:var(--surface-4);border-color:var(--line);color:var(--accent)}
.wb-rail-btn.is-on{background:var(--surface-4);border-color:var(--line);color:var(--ink)}
.wb-spacer{flex:1;min-width:4px}

/* ===== 右区：细栏 + 槽位 ===== */
.wb-bar{display:flex;align-items:center;gap:4px;padding:0 2px 7px;border-bottom:1px solid var(--line);flex-wrap:nowrap;min-width:0}
.wb-bar-title{font-size:11px;font-weight:700;letter-spacing:.08em;color:var(--ink-3)}
.wb-icon-btn{border:1px solid transparent;background:transparent;color:var(--ink-2);border-radius:8px;width:28px;height:28px;font-size:14px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto}
.wb-icon-btn:hover{background:var(--surface-3);color:var(--ink)}
.wb-main{flex:1;min-height:0;min-width:0;display:flex;flex-direction:column;padding-top:6px}
.wb-switch{display:flex;gap:3px;background:var(--surface-3);border:1px solid var(--line);border-radius:9px;padding:2px;margin-bottom:6px}
.wb-switch button{flex:1;min-width:0;border:0;background:transparent;color:var(--ink-3);font-size:11.5px;padding:5px 8px;border-radius:7px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wb-switch button.is-active{background:var(--surface-4);color:var(--ink);box-shadow:0 1px 2px rgba(0,0,0,.12)}
.wb-panes{flex:1;min-height:0;min-width:0;display:flex;align-items:stretch}
.wb-slot{display:flex;min-width:0;min-height:0;overflow:hidden}
.wb-split{flex:0 0 9px;align-self:stretch;cursor:col-resize;position:relative;display:flex;align-items:center;justify-content:center;outline:none}
.wb-split::before{content:'';width:1px;height:100%;background:var(--line);transition:background .15s ease,width .15s ease}
.wb-split:hover::before,.wb-split:focus-visible::before{width:2px;background:var(--accent,#3B82F6)}
.wb-root.is-dragging .wb-split::before{width:2px;background:var(--accent,#3B82F6)}

/* ===== 与展示页严格镜像的进出动画（方向类挂在 BlogView 的 .bv-content 上） ===== */
.bv-dir-fwd .bv-swap-enter-from .wb-side{transform:translateX(calc(-100% - var(--split-w,11px) - var(--edge-x,0px)))}
.bv-dir-fwd .bv-swap-enter-active .wb-side{transition-delay:calc(var(--dur-page) * .18)}
.bv-dir-fwd .bv-swap-leave-to .wb-side,
.bv-dir-back .bv-swap-leave-to .wb-side{opacity:0;transform:translateX(calc(-100% - var(--split-w,11px) - var(--edge-x,0px)));
  transition:transform var(--dur-page) var(--ease-soft),opacity var(--dur-fast) ease calc(var(--dur-page) * .62)}
.bv-dir-fwd .bv-swap-leave-to .wb-frame,
.bv-dir-back .bv-swap-leave-to .wb-frame{opacity:0;
  transition:width var(--dur-page) var(--ease-soft),height var(--dur-page) var(--ease-soft),opacity 0s linear}
.bv-dir-fwd .bv-swap-leave-to .split,
.bv-dir-back .bv-swap-leave-to .split{opacity:0;transition:opacity 0s linear}

@media (max-width: 900px){
  .wb-main{padding-top:4px}
}
</style>
