<script setup lang="ts">
import { onMounted, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAccountStore } from '@/stores/account'
import { useAuthStore } from '@/stores/auth'
import { computeAppearance } from '@/theme/appearance'
import { fxLevel } from '@/composables/fx/quality'
import { useScrollbarAutoHide } from '@/composables/useScrollbarAutoHide'
import ReaderSettingsDialog from '@/components/Ui/ReaderSettingsDialog.vue'

const ui = useUiStore()
const account = useAccountStore()
const auth = useAuthStore()
const root = document.documentElement

// 滚动条：全站只留「位置条」，3s 无滚动自动淡出（见 composable 注释）
useScrollbarAutoHide()

// 外观变量全部由 theme/appearance.ts 计算（强调色/预设/文字色/四图层 alpha/玻璃参数/根属性），
// 这里只做「取结果 → 写根元素」。为什么不再在此处内联推导：同一份视觉语义曾分散在 App.vue、
// app.css、glass.ts 三处，任一处改了默认值或补偿逻辑，另一处就会与它冲突（如「开玻璃自动改文字色」）。
function applyCssVars() {
  const { vars, attrs } = computeAppearance(ui, fxLevel.value)
  for (const [k, v] of Object.entries(vars)) root.style.setProperty(k, v)
  for (const [k, v] of Object.entries(attrs)) root.setAttribute(k, v)
}

watch(() => [
  ui.accent, ui.accentCustom, ui.radius, ui.density, ui.stylePreset, ui.pad, ui.mainGap, ui.fs, ui.theme,
  ui.bgStrength, ui.bgEffect, ui.l2Opacity, ui.l2Tint, ui.l3Opacity, ui.l4Opacity,
  // 玻璃开关/模糊/边缘高光都会改变根变量（alpha 与内高光），必须与通透度一起重算
  ui.fx.l2GlassEnabled, ui.fx.l3GlassEnabled, ui.fx.l4GlassEnabled, ui.fx.l2GlassBlur, ui.fx.l2GlassSheen,
  ui.bgImage, ui.cols.bl, ui.cols.br, ui.cols.b_l, ui.cols.b_r, ui.blogCap,
] as const, applyCssVars)
// 文字颜色是嵌套对象：引用不变时上面的数组不会触发，故单独深监听（增删某个档位也要重算）
watch(() => ui.textColors, applyCssVars, { deep: true })
// 自动降级会在运行时改档，故单独监听（不并入上方大 watch，避免每次属性刷新都重算）
watch(fxLevel, (v) => root.setAttribute('data-fx', v))

// 主题归属守卫：data-theme 是应用自身的状态，必须由应用独占写入。
// 浏览器扩展 / IDE 内置预览环境（深色注入）会往 <html> 写 data-theme；而应用的中性色令牌是以
// 「内联样式」写在 <html> 上的（优先级高于样式表）——二者一旦不一致，就会同时生效
// 「内联浅色令牌 + [data-theme=dark] 深色规则」，渲染出既非亮也非暗的第三种外观
// （背景/卡片半深半浅），即用户反馈的「黑白主题之外的效果」。故监听该属性并立即复位。
let themeGuard: MutationObserver | null = null

onMounted(() => {
  ui.restore()
  applyCssVars()
  themeGuard = new MutationObserver(() => {
    if (root.getAttribute('data-theme') !== ui.theme) root.setAttribute('data-theme', ui.theme)
  })
  themeGuard.observe(root, { attributes: true, attributeFilter: ['data-theme'] })
  account.load()
  auth.init()
})
</script>

<template>
  <router-view />
  <ReaderSettingsDialog />
</template>
