<script setup lang="ts">
// 工作台容器：页级骨架与展示页一致——左侧面板库（可收起/可拖宽）+ 右侧中区 frame。
// 右区内部 = 若干应用槽 + 最右一列预置面板（对话/记录，由顶栏图标切换）。
// 检索不是独立面板：库内检索隐含在对话里（与知识库右侧 AI 对话同一套能力）。
// 面板业务全部下沉到 panels/*，这里只管理布局与槽位。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '@/components/Ui/Icon'
import Split from '@/components/Ui/Split.vue'
import { libraryPanels, panelDef, presetPanels, sortedPanels } from './registry'
import WorkbenchPane from './WorkbenchPane.vue'
import { MAX_LIBRARY_WIDTH, MIN_LIBRARY_WIDTH, useWorkspace } from './useWorkspace'
import type { PanelId, PaneState } from './types'

const ws = useWorkspace()
const layout = ws.layout
const library = libraryPanels()
const presets = presetPanels()
// 初始桌面：应用 + 预置都列出，用户先选要开的面板，而不是一进来就被塞满
const desk = sortedPanels()

const isFocus = computed(() => layout.mode === 'focus')

// 顶栏预置按钮的激活态：右区末尾的预置槽当前是谁
const activePreset = computed<PanelId | null>(() => {
  const pane = layout.panes.find((p) => panelDef(p.panelId)?.kind === 'preset')
  return pane?.panelId ?? null
})

function isApp(pane: PaneState) {
  return panelDef(pane.panelId)?.kind === 'app'
}

// ---- 窄视口（<900px）：面板库变抽屉，只显示激活槽 ----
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
  if (drawerOpen.value) {
    drawerOpen.value = false
    return
  }
  if (layout.mode === 'focus') ws.toggleFocus()
}

onMounted(() => {
  mq = window.matchMedia('(max-width: 900px)')
  syncNarrow()
  mq.addEventListener('change', syncNarrow)
  window.addEventListener('keydown', onKey)
})

onBeforeUnmount(() => {
  mq?.removeEventListener('change', syncNarrow)
  window.removeEventListener('keydown', onKey)
  ws.dispose()
})

// ---- 左栏：与展示页同位置、同材质；收起时切成 rail ----
const sideStyle = computed(() =>
  !narrow.value && layout.libraryOpen ? { width: `${layout.libraryWidth}px` } : undefined,
)

function toggleLibrary() {
  if (narrow.value) drawerOpen.value = !drawerOpen.value
  else ws.setLibraryOpen(!layout.libraryOpen)
}

function openFromLibrary(id: PanelId) {
  // 单击即「打开 / 再加一个」：是否能多开由注册表 maxInstances 决定（见 useWorkspace.openPanel），
  // 不依赖双击——双击与单击语义重叠会让用户以为左库只是单选切换。
  ws.openPanel(id)
  if (narrow.value) drawerOpen.value = false
}

function openCount(id: PanelId) {
  return layout.panes.filter((p) => p.panelId === id).length
}

function canAdd(id: PanelId) {
  const def = panelDef(id)
  return !!def && openCount(id) < def.maxInstances
}

function libHint(id: PanelId) {
  const def = panelDef(id)
  if (!def) return ''
  const n = openCount(id)
  if (!n) return `打开${def.title}`
  if (canAdd(id)) return `再开一个${def.title}（可同时打开 ${def.maxInstances} 个）`
  return def.maxInstances > 1 ? `聚焦${def.title}（已达上限）` : `聚焦${def.title}`
}

function isPanelOpen(id: PanelId) {
  return layout.panes.some((p) => p.panelId === id)
}

// ---- 槽位可见性：分栏模式下全部可见；聚焦/窄视口只显示激活槽 ----
function paneVisible(pane: PaneState) {
  if (narrow.value || isFocus.value) return pane.paneId === layout.activePaneId
  return true
}

// 槽位宽度一律按「归一化比例」分配：flex-grow 之和必须为 1。
// 为什么不能直接用 pane.flex：CSS 规定 flex-grow 之和 < 1 时只分配「总和比例」的剩余空间，
// 旧布局常见的 0.477 + 0.5 = 0.977 会在右区留下约 2.3% 空白（单槽时总和为 1 才恰好铺满）。
const totalFlex = computed(() => layout.panes.reduce((sum, p) => sum + p.flex, 0) || 1)

function slotStyle(pane: PaneState) {
  const minWidth = panelDef(pane.panelId)?.minWidth ?? 280
  // 30% 上限保证「面板库展开 + 3 槽」在中等宽度下也不横向溢出；
  // 宽屏时 30% 远大于 minWidth，仍按 280px 生效。
  return { flexGrow: pane.flex / totalFlex.value, flexBasis: 0, minWidth: `min(${minWidth}px, 30%)` }
}

function paneTitle(pane: PaneState) {
  return panelDef(pane.panelId)?.title ?? pane.paneId
}

// ---- 槽位分隔条：把像素位移换算成相邻两槽的 flex 比例，宽度始终按比例持久化 ----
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
  // 容器过窄时不足以容纳两个最小宽度：本次拖拽直接放弃，不回写坏数据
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
</script>

<template>
  <div class="wb-root" :class="{ 'is-dragging': dragging, 'is-narrow': narrow }">
    <!-- 窄视口抽屉遮罩：点击空白处收起，不改变已存布局 -->
    <div v-if="narrow && drawerOpen && !isFocus" class="wb-mask" @click="drawerOpen = false"></div>

    <aside
      v-if="!isFocus && (!narrow || drawerOpen)"
      class="wb-side"
      :class="{ 'is-rail': !narrow && !layout.libraryOpen, 'is-drawer': narrow }"
      :style="sideStyle"
    >
      <template v-if="narrow || layout.libraryOpen">
        <div class="wb-lib-head">
          <b>面板库</b>
          <span class="wb-spacer"></span>
          <button class="wb-lib-toggle" :title="narrow ? '关闭面板库' : '收起面板库'" @click="toggleLibrary">
            <Icon name="arrow-back" :size="14" />
          </button>
        </div>
        <div class="wb-lib-list">
          <button
            v-for="def in library"
            :key="def.id"
            class="wb-lib-item"
            :class="{ 'is-open': isPanelOpen(def.id) }"
            :title="libHint(def.id)"
            :aria-pressed="isPanelOpen(def.id)"
            @click="openFromLibrary(def.id)"
          >
            <span class="wb-lib-ico" aria-hidden="true"><Icon :name="def.icon" :size="14" /></span>
            <span class="wb-lib-name">{{ def.title }}</span>
            <span v-if="openCount(def.id) > 1" class="wb-lib-count" aria-hidden="true">{{ openCount(def.id) }}</span>
            <span class="wb-lib-add" aria-hidden="true">
              <Icon :name="canAdd(def.id) ? 'plus' : 'check'" :size="12" />
            </span>
          </button>
        </div>
      </template>

      <template v-else>
        <button
          v-for="def in library"
          :key="def.id"
          class="wb-rail-btn"
          :class="{ 'is-open': isPanelOpen(def.id) }"
          :title="libHint(def.id)"
          @click="openFromLibrary(def.id)"
        >
          <Icon :name="def.icon" :size="16" />
        </button>
        <span class="wb-spacer"></span>
        <button class="wb-rail-btn" title="展开面板库" @click="toggleLibrary">
          <Icon name="arrow-r" :size="14" />
        </button>
      </template>
    </aside>

    <!-- 与展示页一致：左栏可拖宽；窄屏/聚焦时让位 -->
    <Split
      v-if="!narrow && !isFocus"
      :model-value="layout.libraryWidth"
      :dir="1"
      :min="MIN_LIBRARY_WIDTH"
      :max="MAX_LIBRARY_WIDTH"
      @update:model-value="ws.setLibraryWidth($event)"
    />

    <!-- 右区就是展示页的「中区面」：参与整站矩形补间，进出动画与展示页完全一致 -->
    <main class="wb-frame mid-face" data-mid-face="workbench">
      <div class="mid-body">
        <header class="wb-bar">
          <button v-if="!isFocus" class="wb-icon-btn" title="面板库" @click="toggleLibrary">
            <Icon name="menu" :size="15" />
          </button>
          <span class="wb-bar-title">工作台</span>
          <span class="wb-spacer"></span>
          <button
            v-for="def in presets"
            :key="def.id"
            class="wb-icon-btn"
            :class="{ 'is-on': activePreset === def.id }"
            :title="def.title"
            :aria-label="def.title"
            :aria-pressed="activePreset === def.id"
            @click="ws.togglePreset(def.id)"
          >
            <Icon :name="def.icon" :size="15" />
          </button>
          <span class="wb-bar-sep"></span>
          <button
            v-if="layout.panes.length"
            class="wb-icon-btn"
            title="回到桌面（关闭全部面板）"
            aria-label="回到桌面"
            @click="ws.clearPanels()"
          >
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

        <div class="wb-main">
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
              <div
                v-show="paneVisible(pane)"
                class="wb-slot"
                :data-slot-id="pane.paneId"
                :style="slotStyle(pane)"
              >
                <WorkbenchPane
                  :pane="pane"
                  :active="pane.paneId === layout.activePaneId"
                  :visible="paneVisible(pane)"
                  :can-close="true"
                  :can-drag="isApp(pane)"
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

          <!-- 初始桌面：没有面板时展示可选面板卡片（应用 + 预置），单击即添加 -->
          <div v-else class="wb-desktop">
            <header class="wb-desk-head">
              <h3 class="wb-desk-title">从一块面板开始</h3>
              <p class="wb-desk-sub">单击卡片或左侧面板库即可添加；同一面板可开多份并排使用。</p>
            </header>
            <div class="wb-desk-grid">
              <button
                v-for="def in desk"
                :key="def.id"
                class="wb-desk-card"
                :title="`添加${def.title}`"
                @click="ws.openPanel(def.id)"
              >
                <span class="wb-desk-ico" aria-hidden="true"><Icon :name="def.icon" :size="16" /></span>
                <span class="wb-desk-name">{{ def.title }}</span>
                <span class="wb-desk-desc">{{ def.desc }}</span>
                <span class="wb-desk-add" aria-hidden="true"><Icon name="plus" :size="12" />添加</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>

<style scoped>
/* ===== 页级骨架：严格镜像展示页（.bv-sc / .sc-side / .sc-frame） ===== */
.wb-root{position:relative;display:flex;align-items:stretch;width:100%;min-width:0}
.wb-side{flex-shrink:0;width:236px;min-height:0;background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);padding:14px 12px;display:flex;flex-direction:column;gap:8px;
  transition:transform var(--dur-page) var(--ease-soft),opacity var(--dur-page) ease}
.wb-side.is-rail{width:46px;padding:6px 4px;align-items:center;gap:5px}
.wb-side.is-drawer{position:absolute;left:0;top:0;bottom:0;width:min(300px,86%);padding:14px 12px;z-index:22;background:var(--surface-4);box-shadow:0 10px 30px rgba(0,0,0,.24)}
.wb-mask{position:absolute;inset:0;background:rgba(0,0,0,.34);z-index:21}

.wb-frame{flex:1;min-width:0;position:relative;background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);overflow:hidden;padding:8px;height:calc(100vh - var(--tb-h,58px) - 16px * var(--mgap,1) - 16px);min-height:420px;display:flex}
.wb-frame .mid-body{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column}

/* ===== 左栏内部（面板库） =====
   两类元素必须在视觉上分开：区域标题 / 收起控件（工具）与面板条目（内容）。
   条目用「图标瓦片 + 名称 + 打开指示」，收起控件退为无底色的工具按钮。 */
.wb-lib-head{display:flex;align-items:center;gap:8px;font-size:11px;font-weight:700;letter-spacing:.4px;color:var(--ink-3);padding:2px 2px 8px;min-width:0;border-bottom:1px solid var(--line)}
.wb-lib-toggle{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border:1px solid transparent;background:transparent;color:var(--ink-3);cursor:pointer;border-radius:7px;transition:background var(--dur-fast),color var(--dur-fast)}
.wb-lib-toggle:hover{background:var(--surface-3);color:var(--ink);border-color:var(--line)}
.wb-lib-list{flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;gap:2px;padding:8px 0 0;padding-right:2px}
.wb-lib-item{position:relative;display:flex;align-items:center;gap:10px;text-align:left;padding:7px 8px;border-radius:10px;border:1px solid transparent;background:transparent;cursor:pointer;color:var(--ink);min-width:0;transition:background var(--dur-fast),border-color var(--dur-fast)}
.wb-lib-item:hover{background:var(--surface-3)}
.wb-lib-item.is-open{background:var(--surface-4);border-color:var(--line)}
/* 已打开的面板：左侧品牌色细条，和悬停态区分开 */
.wb-lib-item.is-open::before{content:'';position:absolute;left:2px;top:50%;transform:translateY(-50%);width:2px;height:15px;border-radius:2px;background:var(--accent)}
/* 图标瓦片：默认是纸面上的浅浮雕（描边 + 极浅底），打开后才染上品牌色 */
.wb-lib-ico{flex:0 0 auto;width:26px;height:26px;border-radius:8px;display:grid;place-items:center;color:var(--ink-2);background:var(--surface-3);border:1px solid var(--line);transition:color var(--dur-fast),background var(--dur-fast),border-color var(--dur-fast)}
.wb-lib-item:hover .wb-lib-ico{color:var(--ink)}
.wb-lib-item.is-open .wb-lib-ico{color:var(--accent);background:color-mix(in srgb,var(--accent) 8%,var(--surface-3));border-color:color-mix(in srgb,var(--accent) 26%,var(--line))}
.wb-lib-name{flex:1;min-width:0;font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* 多开计数：同一面板已开多份时显示份数，替代「单选」的暗示 */
.wb-lib-count{flex:0 0 auto;min-width:16px;height:16px;padding:0 4px;border-radius:999px;display:inline-flex;align-items:center;justify-content:center;
  font-size:10px;font-weight:700;color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,transparent);border:1px solid color-mix(in srgb,var(--accent) 22%,var(--line))}
/* 打开引导：未打开时 +，已打开时 ✓；默认低对比，悬停/激活才显现 */
.wb-lib-add{flex:0 0 auto;width:18px;height:18px;border-radius:6px;display:inline-flex;align-items:center;justify-content:center;color:var(--ink-3);opacity:.45;transition:opacity var(--dur-fast),background var(--dur-fast),color var(--dur-fast)}
.wb-lib-item:hover .wb-lib-add{opacity:1;background:var(--surface-3)}
.wb-lib-item.is-open .wb-lib-add{opacity:1;color:var(--accent)}
.wb-rail-btn{position:relative;width:34px;height:34px;border:1px solid transparent;background:transparent;border-radius:9px;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;color:var(--ink-2);transition:background var(--dur-fast),color var(--dur-fast)}
.wb-rail-btn:hover{background:var(--surface-3);color:var(--ink)}
.wb-rail-btn.is-open{background:var(--surface-4);border-color:var(--line);color:var(--accent)}
.wb-rail-btn.is-open::after{content:'';position:absolute;right:4px;top:5px;width:5px;height:5px;border-radius:50%;background:var(--accent)}
.wb-spacer{flex:1;min-width:4px}
.wb-bar-title{font-size:11px;font-weight:700;letter-spacing:.08em;color:var(--ink-3)}

/* ===== 右区：顶栏（面板库 / 预置 / 专注） + 槽位 ===== */
.wb-bar{display:flex;align-items:center;gap:4px;padding:0 2px 7px;border-bottom:1px solid var(--line);flex-wrap:nowrap;min-width:0}
.wb-icon-btn{border:1px solid transparent;background:transparent;color:var(--ink-2);border-radius:8px;width:28px;height:28px;font-size:14px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto}
.wb-icon-btn:hover{background:var(--surface-3);color:var(--ink)}
.wb-icon-btn.is-on{background:var(--surface-4);border-color:var(--line);color:var(--ink)}
.wb-bar-sep{width:1px;height:16px;background:var(--line);margin:0 3px;flex:0 0 auto}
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

/* ===== 初始桌面：没有面板时的卡片页 =====
   层级：frame（surface-2）→ 卡片（surface-3）→ 悬停（surface-4），与全站面料阶梯一致；
   不使用渐变/彩色光晕，强调只落在「+ 添加」和图标瓦片上。 */
.wb-desktop{flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;justify-content:center;padding:24px clamp(14px,4vw,48px)}
.wb-desk-head{max-width:640px;margin:0 auto 18px;text-align:center}
.wb-desk-title{font-size:clamp(18px,2.2vw,24px);letter-spacing:-.02em;color:var(--ink);margin:0 0 6px}
.wb-desk-sub{font-size:12.5px;color:var(--ink-3);margin:0;line-height:1.7}
.wb-desk-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:10px;width:100%;max-width:860px;margin:0 auto}
.wb-desk-card{display:flex;flex-direction:column;align-items:flex-start;gap:6px;text-align:left;padding:14px;min-height:132px;
  border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface-3);color:var(--ink);cursor:pointer;
  transition:border-color var(--dur-fast),background var(--dur-fast),transform var(--dur-fast)}
.wb-desk-card:hover{border-color:color-mix(in srgb,var(--accent) 38%,var(--line));background:var(--surface-4);transform:translateY(-1px)}
.wb-desk-ico{width:28px;height:28px;border-radius:8px;display:grid;place-items:center;color:var(--accent);margin-bottom:2px;
  background:color-mix(in srgb,var(--accent) 8%,var(--surface-3));border:1px solid color-mix(in srgb,var(--accent) 18%,var(--line))}
.wb-desk-name{font-size:13px;font-weight:700}
.wb-desk-desc{font-size:11.5px;color:var(--ink-3);line-height:1.6}
.wb-desk-add{display:inline-flex;align-items:center;gap:4px;margin-top:auto;padding-top:8px;font-size:11px;color:var(--accent);opacity:.85}
.wb-desk-card:hover .wb-desk-add{opacity:1}

/* ===== 与展示页严格镜像的进出动画（方向类挂在 BlogView 的 .bv-content 上） =====
   展示 ↔ 工作台共用同一方向（fwd）：旧左区向左滑出、新左区错半拍滑入；
   右区是同一块「中区面」，只做矩形补间 —— 旧 frame 必须瞬间隐去，否则会与新面重叠。 */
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
