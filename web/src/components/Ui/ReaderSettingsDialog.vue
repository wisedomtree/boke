<script setup lang="ts">
// 读者设置弹窗（博客层）：读者无知识库权限，账号资料与初始页音乐等在博客层配置（T3.2/T5.5）。
// 内嵌 SettingsNav（角色过滤后仅「个性化/账号」两个 tab）+ SettingsPanel；
// 遮罩点击 / Esc / 右上角关闭按钮均可关闭。z-index 低于 AuthGate(z500)，高于顶栏(hero 时 z70)。
import { onBeforeUnmount, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import SettingsNav from '@/components/Ui/SettingsNav.vue'
import SettingsPanel from '@/components/Ui/SettingsPanel.vue'
import SettingsTopBar from '@/components/Ui/SettingsTopBar.vue'

const ui = useUiStore()

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') ui.closeReaderSettings()
}
// 打开时监听 Esc，关闭即移除；弹窗每次打开都重新挂载面板（资料回填由 Panel 的 immediate watch 完成）
watch(() => ui.readerSettings, (open) => {
  if (open) window.addEventListener('keydown', onKeydown)
  else window.removeEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <div v-if="ui.readerSettings" class="rsd-mask" @click.self="ui.closeReaderSettings()">
      <div class="rsd-card" role="dialog" aria-modal="true" aria-label="账号与个性化设置">
        <div class="rsd-head">
          <b>账号与个性化设置</b>
          <button class="icon-btn" title="关闭" @click="ui.closeReaderSettings()"><Icon name="close" :size="15" /></button>
        </div>
        <div class="rsd-body">
          <div class="rsd-nav"><SettingsNav /></div>
          <div class="rsd-main">
            <!-- 与知识库设置页一致：子页签上移到面板顶栏，内容区不再自建 tab 块（第57轮） -->
            <SettingsTopBar class="rsd-top" />
            <SettingsPanel />
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.rsd-mask{position:fixed;inset:0;z-index:480;display:grid;place-items:center;padding:20px;background:rgba(10,12,22,.4);backdrop-filter:blur(5px);animation:rsdFade var(--dur-mid) var(--ease-out) both}
@keyframes rsdFade{from{opacity:0}to{opacity:1}}
.rsd-card{width:min(560px,92vw);height:min(640px,86vh);display:flex;flex-direction:column;background:var(--surface-4);border:1px solid var(--line);border-radius:16px;box-shadow:0 22px 56px -16px rgba(0,0,0,.45);overflow:hidden;animation:rsdPop var(--dur-mid) var(--ease-out) both}
@keyframes rsdPop{from{opacity:0;transform:translateY(14px) scale(.98)}to{opacity:1;transform:none}}
.rsd-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:13px 14px 12px 20px;border-bottom:1px solid var(--line);flex-shrink:0}
.rsd-head b{font-size:14px;font-weight:800;color:var(--ink)}
.rsd-body{display:flex;min-height:0;flex:1}
/* 面板列：子页签条（图层2 面）+ 可滚动内容，与知识库设置页的 .kb-view 同构 */
.rsd-main{flex:1;min-width:0;display:flex;flex-direction:column;min-height:0}
.rsd-top{padding:6px 12px;min-height:42px}
.rsd-nav{width:150px;flex-shrink:0;display:flex;flex-direction:column;border-right:1px solid var(--line)}
@media (max-width:540px){
  .rsd-body{flex-direction:column}
  .rsd-nav{width:auto;flex-direction:row;border-right:none;border-bottom:1px solid var(--line)}
  .rsd-nav :deep(.sn-list){flex-direction:row;overflow-x:auto;padding:6px}
}
</style>
