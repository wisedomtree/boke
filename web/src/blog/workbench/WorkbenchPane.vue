<script setup lang="ts">
// 单个槽位：只负责「外壳 + 注入上下文 + 加载态」，不感知面板内部业务。
// 第105轮去掉了面板标题栏：面板本身就是内容，关闭/切换由左栏任务栏与悬浮叉号承担。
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
  workspace: WorkbenchWorkspace
}>()
const emit = defineEmits<{ (e: 'focus'): void; (e: 'close'): void }>()

const descriptor = computed(() => panelDef(props.pane.panelId))

const failed = ref(false)
const retryKey = ref(0)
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

onBeforeUnmount(() => {
  for (const off of [...registered]) off()
  registered.clear()
})
</script>

<template>
  <section class="wb-pane" :class="{ 'is-active': active }" :data-pane-id="pane.paneId" @mousedown="emit('focus')">
    <button
      class="wb-pane-x"
      type="button"
      title="关闭面板"
      aria-label="关闭面板"
      @mousedown.stop
      @click.stop="emit('close')"
    >
      <Icon name="close" :size="12" />
    </button>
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
.wb-pane{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column;position:relative;
  background:var(--surface-2);border:1px solid var(--line);border-radius:10px;overflow:hidden;
  transition:border-color var(--dur-fast),box-shadow var(--dur-fast)}
.wb-pane.is-active{border-color:color-mix(in srgb,var(--brand) 32%,var(--line))}
.wb-pane-body{flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden}
/* 悬浮关闭：不占标题栏，指针进入/聚焦时才显形，避免一直压着内容 */
.wb-pane-x{position:absolute;top:6px;right:6px;z-index:3;width:20px;height:20px;border-radius:6px;border:1px solid var(--line);
  background:var(--surface-3);color:var(--ink-3);display:inline-flex;align-items:center;justify-content:center;cursor:pointer;
  opacity:0;transition:opacity var(--dur-fast),color var(--dur-fast),background var(--dur-fast)}
.wb-pane:hover .wb-pane-x,.wb-pane.is-active .wb-pane-x,.wb-pane-x:focus-visible{opacity:1}
.wb-pane-x:hover{color:var(--ink);background:var(--surface-4)}
.wb-pane-fail{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;color:var(--ink-3);font-size:12px}
.wb-pane-retry{border:1px solid var(--line);background:var(--surface-3);color:var(--ink);border-radius:7px;padding:3px 10px;font-size:11.5px;cursor:pointer}
.wb-pane-skeleton{flex:1;display:flex;flex-direction:column;gap:8px;padding:14px}
.wb-pane-skeleton span{height:10px;border-radius:6px;background:var(--surface-3);animation:wb-pulse 1.2s ease-in-out infinite}
.wb-pane-skeleton span:nth-child(2){width:72%}
.wb-pane-skeleton span:nth-child(3){width:48%}
@keyframes wb-pulse{0%,100%{opacity:.55}50%{opacity:1}}
</style>
