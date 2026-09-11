<script setup lang="ts">
// 组件统一弹窗容器（第29轮需求②）：所有组件共用同一弹出体验——玻璃遮罩 + 居中卡片 + 关闭。
// - 同一时刻仅一个弹窗（ui.widgetPopup），ESC / 遮罩 / 关闭键均可退出；
// - music 走专门的播放器面板（MusicStage），其余组件复用 registry.component 大幅渲染；
// - 挂载于 Desktop（Toast 旁），Teleport 到 body 与顶栏玻璃层同层级。
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import MusicStage from './MusicStage.vue'
import { widgetDef } from './registry'
import type { WidgetItem } from '@/stores/ui'

const ui = useUiStore()

// 弹窗内渲染的组件定义
const def = computed(() => (ui.widgetPopup ? widgetDef(ui.widgetPopup) : undefined))
// 弹窗内组件的 wid：优先复用当前页面方案里的真实配置（作者层自定义不丢失），缺省按 registry 默认值合成
const wid = computed<WidgetItem | null>(() => {
  const id = ui.widgetPopup
  if (!id) return null
  const found = ui.widgets.find((w) => w.id === id && w.page === ui.widgetPage)
  if (found) return found
  const d = def.value
  if (!d) return null
  return { id: d.id, type: d.type, title: d.title, slot: d.slot, page: ui.widgetPage, enabled: true, order: 0, config: d.defaultConfig ? { ...d.defaultConfig } : {} }
})

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && ui.widgetPopup) ui.closeWidgetPopup()
}
onMounted(() => { document.addEventListener('keydown', onKey) })
onBeforeUnmount(() => { document.removeEventListener('keydown', onKey) })
</script>

<template>
  <Teleport to="body">
    <Transition name="wst">
      <div v-if="ui.widgetPopup" class="wstage" @click.self="ui.closeWidgetPopup()">
        <div class="wstage-card wstage-body" role="dialog" aria-modal="true" :aria-label="def?.title || '组件面板'">
          <button class="wstage-x" type="button" title="关闭" aria-label="关闭面板"
            @click="ui.closeWidgetPopup()"><Icon name="close" :size="14" /></button>
          <!-- 播放器：专用面板（真正的播放器效果） -->
          <MusicStage v-if="ui.widgetPopup === 'music'" />
          <!-- 其余组件：复用 registry.component 大幅渲染（config 沿用当前页面方案） -->
          <component :is="def!.component" v-else-if="def?.component && wid" :wid="wid" />
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.wstage{position:fixed;inset:0;z-index:96;display:grid;place-items:center;padding:24px;
  background:rgba(20,20,32,.34);backdrop-filter:blur(7px);-webkit-backdrop-filter:blur(7px)}
.wstage-card{position:relative;width:min(500px,100%);max-height:min(78vh,720px);overflow-y:auto;
  background:var(--paper);border:1px solid var(--line);border-radius:20px;box-shadow:var(--sh-card,0 24px 60px -20px rgba(20,20,40,.45));
  padding:20px}
.wstage-x{position:absolute;top:12px;right:12px;width:26px;height:26px;display:grid;place-items:center;border:none;border-radius:8px;
  background:rgba(30,32,50,.06);color:var(--ink-3);cursor:pointer;transition:all var(--dur-fast);z-index:2}
.wstage-x:hover{background:rgba(30,32,50,.12);color:var(--ink)}

/* 进出场：遮罩淡入 + 卡片上浮缩放（与桌面玻璃层动效同语言） */
.wst-enter-active,.wst-leave-active{transition:opacity var(--dur-mid) ease}
.wst-enter-active .wstage-card,.wst-leave-active .wstage-card{transition:transform var(--dur-mid) var(--ease-out),opacity var(--dur-fast) ease}
.wst-enter-from,.wst-leave-to{opacity:0}
.wst-enter-from .wstage-card,.wst-leave-to .wstage-card{transform:translateY(14px) scale(.97);opacity:0}
</style>
