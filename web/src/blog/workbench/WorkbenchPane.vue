<script setup lang="ts">
// 单个槽位：只负责「外壳 + 注入上下文 + 加载态」，不感知面板内部业务。
import { computed, onBeforeUnmount, onErrorCaptured, provide, reactive, ref, watchEffect } from 'vue'
import Icon from '@/components/Ui/Icon'
import { panelDef } from './registry'
import { WORKBENCH_PANEL_KEY } from './usePanelContext'
import type { ContextHandler, PanelInjected, PaneState } from './types'
import type { WorkbenchWorkspace } from './useWorkspace'

const props = defineProps<{
  pane: PaneState
  active: boolean
  visible: boolean
  canClose: boolean
  /** 预置面板固定在右侧，不显示拖拽手柄、也不作为换位投放目标 */
  canDrag: boolean
  workspace: WorkbenchWorkspace
}>()
const emit = defineEmits<{ (e: 'focus'): void; (e: 'close'): void }>()

const descriptor = computed(() => panelDef(props.pane.panelId))

const failed = ref(false)
const retryKey = ref(0)
const dropActive = ref(false)
const registered = new Set<() => void>()

function onContext(handler: ContextHandler) {
  const off = props.workspace.registerContext(props.pane.paneId, handler)
  const wrapped = () => {
    registered.delete(wrapped)
    off()
  }
  registered.add(wrapped)
  return wrapped
}

// 注入对象保持稳定引用：面板内部直接读 panel.visible / panel.params 即可获得响应式更新
const injected = reactive({
  paneId: props.pane.paneId,
  params: props.pane.params,
  visible: props.visible,
  focused: props.active,
  workspace: props.workspace,
  onContext,
}) as PanelInjected
provide(WORKBENCH_PANEL_KEY, injected)

watchEffect(() => {
  injected.paneId = props.pane.paneId
  injected.params = props.pane.params
  injected.visible = props.visible
  injected.focused = props.active
})

onErrorCaptured((err) => {
  console.error('[workbench] 面板加载失败:', err)
  failed.value = true
  return false // 阻止错误继续上抛拖垮整个工作台
})

function retry() {
  failed.value = false
  retryKey.value += 1
}

// ---- 拖拽换位：只交换应用槽顺序，宽度比例随 PaneState 一起移动 ----
function onDragStart(e: DragEvent) {
  if (!props.canDrag || !e.dataTransfer) return
  e.dataTransfer.effectAllowed = 'move'
  e.dataTransfer.setData('text/plain', props.pane.paneId)
  // 用整个面板做拖拽影像，避免只拖起一个小图标
  const paneEl = (e.currentTarget as HTMLElement | null)?.closest('.wb-pane')
  if (paneEl) e.dataTransfer.setDragImage(paneEl, 24, 18)
  props.workspace.focusPanel(props.pane.paneId)
}

function onDragOver(e: DragEvent) {
  if (!props.canDrag) return
  e.preventDefault()
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
  dropActive.value = true
}

function onDragLeave(e: DragEvent) {
  // 指针在子元素之间移动也会触发 dragleave，只有真正离开整个面板才取消高亮
  const el = e.currentTarget as HTMLElement | null
  const related = e.relatedTarget as Node | null
  if (!el || !related || !el.contains(related)) dropActive.value = false
}

function onDrop(e: DragEvent) {
  dropActive.value = false
  const from = e.dataTransfer?.getData('text/plain') || ''
  if (from && from !== props.pane.paneId) props.workspace.movePane(from, props.pane.paneId)
}

onBeforeUnmount(() => {
  for (const off of [...registered]) off()
  registered.clear()
})
</script>

<template>
  <section
    class="wb-pane"
    :class="{ 'is-active': active, 'is-drop': dropActive }"
    :data-pane-id="pane.paneId"
    @mousedown="emit('focus')"
    @dragover="onDragOver"
    @dragleave="onDragLeave"
    @drop.prevent="onDrop"
  >
    <header class="wb-pane-head">
      <span
        v-if="canDrag"
        class="wb-drag"
        draggable="true"
        title="拖动换位"
        @mousedown.stop
        @dragstart="onDragStart"
        @dragend="dropActive = false"
      >
        <Icon name="dots" :size="13" />
      </span>
      <span class="wb-pane-ico" aria-hidden="true">
        <Icon :name="descriptor?.icon ?? 'file'" :size="13" />
      </span>
      <span class="wb-pane-title">{{ descriptor?.title ?? pane.panelId }}</span>
      <span class="wb-spacer" />
      <button
        class="wb-pane-btn"
        :disabled="!canClose"
        :title="canClose ? '关闭面板' : '至少保留一个面板'"
        @mousedown.stop
        @click.stop="emit('close')"
      >
        <Icon name="close" :size="13" />
      </button>
    </header>
    <div class="wb-pane-body">
      <div v-if="failed" class="wb-pane-fail">
        <Icon name="alert" :size="20" />
        <p>面板加载失败</p>
        <button class="wb-pane-retry" @click="retry">重试</button>
      </div>
      <Suspense v-else>
        <component :is="descriptor?.component" :key="retryKey" />
        <template #fallback>
          <div class="wb-pane-skeleton" aria-label="加载中">
            <span></span><span></span><span></span>
          </div>
        </template>
      </Suspense>
    </div>
  </section>
</template>

<style scoped>
.wb-pane{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column;background:var(--surface-3);border:1px solid var(--line-2,var(--line));border-radius:var(--r-sm);overflow:hidden}
.wb-pane.is-active{border-color:color-mix(in srgb,var(--accent) 42%,var(--line))}
.wb-pane.is-drop{border-color:var(--accent);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent) 22%,transparent) inset}
.wb-pane-head{display:flex;align-items:center;gap:7px;padding:5px 6px 5px 8px;min-height:34px;border-bottom:1px solid var(--line);flex-wrap:nowrap;min-width:0}
.wb-drag{flex:0 0 auto;color:var(--ink-4);cursor:grab;line-height:1;padding:3px 1px;user-select:none;display:inline-flex;border-radius:5px}
.wb-drag:hover{color:var(--ink-3);background:var(--surface-4)}
.wb-drag:active{cursor:grabbing}
/* 面板图标：与左侧面板库同一块「瓦片」，让标题行一眼可辨，而不是一行纯文字 */
.wb-pane-ico{flex:0 0 auto;width:20px;height:20px;border-radius:6px;display:inline-flex;align-items:center;justify-content:center;color:var(--accent);background:color-mix(in srgb,var(--accent) 8%,var(--surface-4));border:1px solid color-mix(in srgb,var(--accent) 18%,var(--line))}
.wb-pane-title{font-size:12px;font-weight:600;color:var(--ink);white-space:nowrap}
.wb-spacer{flex:1;min-width:4px}
.wb-pane-btn{border:1px solid transparent;background:transparent;color:var(--ink-3);border-radius:6px;width:22px;height:22px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center}
.wb-pane-btn:hover:not(:disabled){background:var(--surface-4);color:var(--ink);border-color:var(--line)}
.wb-pane-btn:disabled{opacity:.35;cursor:not-allowed}
.wb-pane-body{flex:1;min-height:0;min-width:0;display:flex;flex-direction:column;overflow:hidden}
.wb-pane-fail{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;font-size:11.5px;color:var(--ink-3);padding:20px;text-align:center}
.wb-pane-fail p{margin:0}
.wb-pane-retry{border:1px solid var(--line);background:var(--surface-4);color:var(--ink-2);border-radius:8px;padding:5px 12px;font-size:11px;cursor:pointer}
.wb-pane-retry:hover{border-color:var(--accent);color:var(--accent)}
/* 加载骨架：用与纸面同源的墨色块，比「加载中…」更有进度感，也避免文字抖动 */
.wb-pane-skeleton{flex:1;display:flex;flex-direction:column;gap:10px;padding:16px 14px}
.wb-pane-skeleton span{display:block;height:9px;border-radius:5px;background:linear-gradient(90deg,var(--surface-3) 25%,var(--surface-4) 37%,var(--surface-3) 63%);background-size:400% 100%;animation:wb-shimmer 1.4s ease infinite}
.wb-pane-skeleton span:nth-child(2){width:82%}
.wb-pane-skeleton span:nth-child(3){width:64%}
@keyframes wb-shimmer{0%{background-position:100% 0}100%{background-position:0 0}}
</style>
