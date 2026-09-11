<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useKbStore } from '@/stores/kb'
import { setUnauthorizedHandler } from '@/api/client'
import TopBar from '@/components/TopBar.vue'
import BlogView from '@/blog/BlogView.vue'
import KbView from '@/kb/KbView.vue'
import BlogPanel from '@/components/Ui/BlogPanel.vue'
import AuthGate from '@/components/Ui/AuthGate.vue'
import Toast from '@/components/Ui/Toast.vue'
import WidgetStage from '@/components/widgets/WidgetStage.vue'

const ui = useUiStore()
const auth = useAuthStore()
const kb = useKbStore()

// N9/N12：全局快捷键 ⌘K/Ctrl+K 聚焦搜索；Ctrl+S（知识库编辑态）保存当前记录。
// N13：点击 boke://doc/<id> 内部链接 → 后台打开对应记录编辑。
// N18：任意接口 401 → 统一登出并提示会话过期（3s 防抖已在 client 侧完成）。
function onKeydown(e: KeyboardEvent) {
  const mod = e.metaKey || e.ctrlKey
  if (mod && (e.key === 'k' || e.key === 'K')) {
    if (isTypingTarget(e.target)) return   // 输入区保持原有 Ctrl+K（如编辑器快捷键）
    e.preventDefault()
    topbarRef.value?.focusSearch()
    return
  }
  if (mod && (e.key === 's' || e.key === 'S')) {
    if (isTypingTarget(e.target)) {
      e.preventDefault()                     // 抑制浏览器默认「保存网页」
      if (kb.editing && kb.dirty && kb.current) void kb.save()
    }
    return
  }
}
function isTypingTarget(t: EventTarget | null) {
  const el = t as HTMLElement | null
  return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)
}
function onDocClick(e: MouseEvent) {
  const a = (e.target as HTMLElement | null)?.closest?.('a[href^="boke://"]') as HTMLAnchorElement | null
  if (!a) return
  e.preventDefault()
  const m = /^boke:\/\/doc\/(.+)$/.exec(a.getAttribute('href') || '')
  if (!m) return
  const id = decodeURIComponent(m[1])
  if (!auth.isAuthor) { ui._pendingKb = true; auth.gateOpen = true; return }
  ui.goMode('kb')
  kb.setGroup('mine')
  void kb.openDoc(id)
}

const topbarRef = ref<InstanceType<typeof TopBar> | null>(null)
onMounted(() => {
  document.addEventListener('keydown', onKeydown, true)
  document.addEventListener('click', onDocClick)
  // 鉴权失效统一处理：作者写操作（上传/保存/改密码等）需登录。已登录则会话失效登出；随后引导登录
  setUnauthorizedHandler(() => {
    if (auth.loggedIn) {
      auth.logout()
      ui.toast('登录已过期，请重新登录')
    } else {
      ui.toast('上传/保存需要作者登录')
    }
    auth.gateOpen = true
  })
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown, true)
  document.removeEventListener('click', onDocClick)
  setUnauthorizedHandler(null)
})
</script>

<template>
  <div class="desktop" :data-mode="ui.mode" :class="{ 'has-wall': !!ui.bgImage }">
    <!-- 图层1：壁纸（可设图片/透明度/玻璃模糊） -->
    <div v-if="ui.bgImage" class="bg-wall"
      :style="{ backgroundImage: `url(${ui.bgImage})`, opacity: ui.bgImageOpacity / 100, filter: ui.bgBlur > 0 ? `blur(${ui.bgBlur}px)` : 'none' }"></div>
    <div class="bg-base"></div>
    <div class="grid-overlay"></div>
    <div class="orb o1"></div><div class="orb o2"></div><div class="orb o3"></div>

    <TopBar ref="topbarRef" />

    <div class="stage-wrap">
      <BlogView />
      <KbView v-if="auth.isAuthor" />
    </div>

    <BlogPanel />

    <AuthGate />
    <Toast />
    <!-- 组件统一弹窗（第29轮需求②）：各侧栏组件的放大面板 / 播放器面板，全局唯一实例 -->
    <WidgetStage />
  </div>
</template>