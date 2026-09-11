<script setup lang="ts">
import { onMounted, watch } from 'vue'
import { useUiStore, type Accent, type Fs, type StylePreset } from '@/stores/ui'
import { useAccountStore } from '@/stores/account'
import { useAuthStore } from '@/stores/auth'
import { RADII, DENSITIES } from '@/theme/tokens'
import ReaderSettingsDialog from '@/components/Ui/ReaderSettingsDialog.vue'

const ui = useUiStore()
const account = useAccountStore()
const auth = useAuthStore()
const root = document.documentElement

// 强调色板：key 与 ui.accent 对应（custom 自选色在 applyCssVars 中单独推导）
// 「相近色系」= 与主题色同族、但不同色相的饱和色（沿色环相邻推移），而非向白/黑混合的淡色/深色。
//   例：violet(紫) → brand-2=蓝 → brand-3=青绿。brand-d 仍是 brand 的同色相加深（用于 hover/active 变化）。
const ACCENTS: Record<Exclude<Accent, 'custom'>, { brand: string; brandD: string; brand2: string; brand3: string }> = {
  violet: { brand: '#5E5CE6', brandD: '#4543d6', brand2: '#3D7BFF', brand3: '#2BD1B8' },
  sky: { brand: '#0A84FF', brandD: '#0068D6', brand2: '#14C6C9', brand3: '#25D6A0' },
  emerald: { brand: '#30D158', brandD: '#1FA94B', brand2: '#1DC9A8', brand3: '#17C4D8' },
  rose: { brand: '#FF375F', brandD: '#E0254C', brand2: '#FF5FB0', brand3: '#9A6BFF' },
  amber: { brand: '#FF9F0A', brandD: '#E08600', brand2: '#FFC035', brand3: '#FF6A3D' },
}

// —— 自选强调色推导 ——
function hexToRgb(hex: string): [number, number, number] {
  const m = /^#?([0-9a-fA-F]{6})$/.exec(hex)
  if (!m) return [94, 92, 230]
  const v = m[1]
  return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16)]
}
function clamp255(v: number) { return Math.max(0, Math.min(255, Math.round(v))) }
// amt 为明度偏移：负=加深（向黑），正=提亮（向白）。仅用于同色相的深浅变体（brand-d / hover / active）。
function shade(hex: string, amt: number): string {
  const [r, g, b] = hexToRgb(hex)
  const t = amt < 0 ? [0, 0, 0] : [255, 255, 255]
  const k = Math.abs(amt)
  return `rgb(${clamp255(r + (t[0] - r) * k)},${clamp255(g + (t[1] - g) * k)},${clamp255(b + (t[2] - b) * k)})`
}
// 自选色的「相近色系」：沿色环推移色相（保持饱和度/明度），得到与主题色同族但明显不同的饱和色。
//   例：紫(H≈252) → -32°(蓝 ≈220) → -62°(青绿 ≈190)。不再用 shade() 混白产生「淡紫」。
function hexToHsl(hex: string): [number, number, number] {
  const [r0, g0, b0] = hexToRgb(hex).map((v) => v / 255)
  const max = Math.max(r0, g0, b0), min = Math.min(r0, g0, b0)
  const l = (max + min) / 2
  const d = max - min
  let h = 0
  if (d !== 0) {
    if (max === r0) h = ((g0 - b0) / d) % 6
    else if (max === g0) h = (b0 - r0) / d + 2
    else h = (r0 - g0) / d + 4
    h *= 60
    if (h < 0) h += 360
  }
  const s = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1))
  return [h, s, l]
}
function hslToHex(h: number, s: number, l: number): string {
  h = ((h % 360) + 360) % 360
  const c = (1 - Math.abs(2 * l - 1)) * s
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1))
  const m = l - c / 2
  let r = 0, g = 0, b = 0
  if (h < 60) [r, g, b] = [c, x, 0]
  else if (h < 120) [r, g, b] = [x, c, 0]
  else if (h < 180) [r, g, b] = [0, c, x]
  else if (h < 240) [r, g, b] = [0, x, c]
  else if (h < 300) [r, g, b] = [x, 0, c]
  else [r, g, b] = [c, 0, x]
  return `rgb(${clamp255((r + m) * 255)},${clamp255((g + m) * 255)},${clamp255((b + m) * 255)})`
}
function shiftHue(hex: string, deg: number): string {
  const [h, s, l] = hexToHsl(hex)
  return hslToHex(h + deg, s, l)
}
// 预设风格：控制中性色（纸面/墨色/描边/阴影/底色）与整体质感；
// 强调色仍由 ACCENTS 独立控制，预设只决定「黑白灰」这层主色调与气质。
type PresetNeutral = {
  paper: string; paperSheen: string; ink: string; ink2: string; ink3: string; ink4: string;
  line: string; appBg: string; ctrl: string; ctrl2: string; hover: string; focusRing: string;
  codeBg: string; quoteLine: string; tagBg: string; shCard: string; paperShadow: string; tbShadow: string
}
const PRESETS: Record<StylePreset, { light: PresetNeutral; dark: PresetNeutral }> = {
  // 苹果：纯白纸面、近黑墨色、克制灰线、极柔和深阴影，最凝练干净
  apple: {
    light: { paper: '#FFFFFF', paperSheen: 'rgba(255,255,255,.85)', ink: '#1D1D1F', ink2: '#5A5A5E', ink3: '#8A8A8E', ink4: '#C7C7CC', line: 'rgba(0,0,0,.08)', appBg: '#F2F2F7', ctrl: 'rgba(30,32,50,.05)', ctrl2: 'rgba(30,32,50,.09)', hover: 'rgba(30,32,50,.045)', focusRing: 'rgba(94,92,230,.12)', codeBg: 'rgba(30,32,50,.07)', quoteLine: 'rgba(94,92,230,.10)', tagBg: 'rgba(30,32,50,.05)', shCard: '0 1px 2px rgba(0,0,0,.04),0 14px 34px -18px rgba(0,0,0,.14)', paperShadow: '0 1px 2px rgba(0,0,0,.04),0 18px 44px -16px rgba(0,0,0,.12)', tbShadow: '0 1px 2px rgba(0,0,0,.05)' },
    dark: { paper: '#1C1C1E', paperSheen: 'rgba(29,32,46,.86)', ink: '#F2F2F7', ink2: '#AEAEB2', ink3: '#8E8E93', ink4: '#5A5A5E', line: 'rgba(200,206,255,.10)', appBg: '#0E0E10', ctrl: 'rgba(255,255,255,.06)', ctrl2: 'rgba(255,255,255,.10)', hover: 'rgba(255,255,255,.05)', focusRing: 'rgba(94,92,230,.25)', codeBg: 'rgba(255,255,255,.08)', quoteLine: 'rgba(94,92,230,.30)', tagBg: 'rgba(255,255,255,.06)', shCard: '0 1px 2px rgba(0,0,0,.4),0 16px 40px -18px rgba(0,0,0,.5)', paperShadow: '0 1px 2px rgba(0,0,0,.4),0 18px 44px -16px rgba(0,0,0,.52)', tbShadow: '0 1px 2px rgba(0,0,0,.22)' },
  },
  // 单色：纯灰度，去色偏（黑最黑、白最白），最接近「黑白灰」的本义
  mono: {
    light: { paper: '#FBFBFB', paperSheen: 'rgba(255,255,255,.9)', ink: '#171717', ink2: '#525252', ink3: '#8A8A8A', ink4: '#C4C4C4', line: 'rgba(0,0,0,.09)', appBg: '#EDEDED', ctrl: 'rgba(0,0,0,.045)', ctrl2: 'rgba(0,0,0,.08)', hover: 'rgba(0,0,0,.04)', focusRing: 'rgba(0,0,0,.10)', codeBg: 'rgba(0,0,0,.06)', quoteLine: 'rgba(0,0,0,.12)', tagBg: 'rgba(0,0,0,.045)', shCard: '0 1px 2px rgba(0,0,0,.05),0 14px 34px -18px rgba(0,0,0,.16)', paperShadow: '0 1px 2px rgba(0,0,0,.05),0 18px 44px -16px rgba(0,0,0,.15)', tbShadow: '0 1px 2px rgba(0,0,0,.06)' },
    dark: { paper: '#121212', paperSheen: 'rgba(18,18,18,.86)', ink: '#EDEDED', ink2: '#A3A3A3', ink3: '#787878', ink4: '#4A4A4A', line: 'rgba(255,255,255,.09)', appBg: '#0A0A0A', ctrl: 'rgba(255,255,255,.06)', ctrl2: 'rgba(255,255,255,.10)', hover: 'rgba(255,255,255,.04)', focusRing: 'rgba(255,255,255,.14)', codeBg: 'rgba(255,255,255,.08)', quoteLine: 'rgba(255,255,255,.16)', tagBg: 'rgba(255,255,255,.06)', shCard: '0 1px 2px rgba(0,0,0,.5),0 16px 40px -18px rgba(0,0,0,.55)', paperShadow: '0 1px 2px rgba(0,0,0,.5),0 18px 44px -16px rgba(0,0,0,.58)', tbShadow: '0 1px 2px rgba(0,0,0,.35)' },
  },
  // 石墨：暖调哑光灰纸面、更深的墨色，偏杂志/编辑质感
  graphite: {
    light: { paper: '#F4F4F6', paperSheen: 'rgba(255,255,255,.8)', ink: '#232326', ink2: '#5F5F6B', ink3: '#93939F', ink4: '#C6C6CE', line: 'rgba(40,40,50,.09)', appBg: '#E8E8EC', ctrl: 'rgba(40,40,50,.05)', ctrl2: 'rgba(40,40,50,.10)', hover: 'rgba(40,40,50,.05)', focusRing: 'rgba(94,92,230,.13)', codeBg: 'rgba(40,40,50,.07)', quoteLine: 'rgba(94,92,230,.12)', tagBg: 'rgba(40,40,50,.05)', shCard: '0 1px 2px rgba(35,35,45,.06),0 14px 34px -18px rgba(35,35,45,.20)', paperShadow: '0 1px 2px rgba(35,35,45,.06),0 18px 44px -16px rgba(35,35,45,.18)', tbShadow: '0 1px 2px rgba(35,35,45,.07)' },
    dark: { paper: '#1E1E22', paperSheen: 'rgba(30,30,34,.86)', ink: '#E8E8EE', ink2: '#A0A0AF', ink3: '#72727F', ink4: '#4A4A55', line: 'rgba(200,200,220,.09)', appBg: '#111114', ctrl: 'rgba(200,200,220,.06)', ctrl2: 'rgba(200,200,220,.11)', hover: 'rgba(200,200,220,.05)', focusRing: 'rgba(94,92,230,.26)', codeBg: 'rgba(200,200,220,.08)', quoteLine: 'rgba(94,92,230,.30)', tagBg: 'rgba(200,200,220,.06)', shCard: '0 1px 2px rgba(0,0,0,.38),0 16px 40px -18px rgba(0,0,0,.5)', paperShadow: '0 1px 2px rgba(0,0,0,.38),0 18px 44px -16px rgba(0,0,0,.52)', tbShadow: '0 1px 2px rgba(0,0,0,.3)' },
  },
  // 珍珠：暖调奶油白纸面、接近黑色的暖墨，柔和高级的暖白
  pearl: {
    light: { paper: '#FAFAF8', paperSheen: 'rgba(255,255,252,.82)', ink: '#262520', ink2: '#615E52', ink3: '#94907F', ink4: '#C9C5B8', line: 'rgba(50,45,30,.09)', appBg: '#F1F0EB', ctrl: 'rgba(60,52,35,.05)', ctrl2: 'rgba(60,52,35,.10)', hover: 'rgba(60,52,35,.045)', focusRing: 'rgba(94,92,230,.12)', codeBg: 'rgba(60,52,35,.07)', quoteLine: 'rgba(94,92,230,.10)', tagBg: 'rgba(60,52,35,.05)', shCard: '0 1px 2px rgba(60,52,35,.06),0 14px 34px -18px rgba(60,52,35,.18)', paperShadow: '0 1px 2px rgba(60,52,35,.06),0 18px 44px -16px rgba(60,52,35,.16)', tbShadow: '0 1px 2px rgba(60,52,35,.07)' },
    dark: { paper: '#1F1E1B', paperSheen: 'rgba(31,30,27,.86)', ink: '#F0EDE6', ink2: '#A6A29A', ink3: '#76736C', ink4: '#4A4841', line: 'rgba(230,225,210,.09)', appBg: '#131210', ctrl: 'rgba(230,225,210,.06)', ctrl2: 'rgba(230,225,210,.11)', hover: 'rgba(230,225,210,.05)', focusRing: 'rgba(94,92,230,.26)', codeBg: 'rgba(230,225,210,.08)', quoteLine: 'rgba(94,92,230,.30)', tagBg: 'rgba(230,225,210,.06)', shCard: '0 1px 2px rgba(0,0,0,.42),0 16px 40px -18px rgba(0,0,0,.5)', paperShadow: '0 1px 2px rgba(0,0,0,.42),0 18px 44px -16px rgba(0,0,0,.53)', tbShadow: '0 1px 2px rgba(0,0,0,.3)' },
  },
}

// 应用预设风格：把中性色令牌以「内联样式」写回根元素（优先级高于 :root 与 [data-theme=dark] 样式表定义）
function applyStyleVars() {
  const p = PRESETS[ui.stylePreset] || PRESETS.apple
  const v = ui.theme === 'dark' ? p.dark : p.light
  root.style.setProperty('--paper', v.paper)
  root.style.setProperty('--paper-sheen', v.paperSheen)
  root.style.setProperty('--ink', v.ink)
  root.style.setProperty('--ink-2', v.ink2)
  root.style.setProperty('--ink-3', v.ink3)
  root.style.setProperty('--ink-4', v.ink4)
  root.style.setProperty('--line', v.line)
  root.style.setProperty('--app-bg', v.appBg)
  root.style.setProperty('--ctrl', v.ctrl)
  root.style.setProperty('--ctrl-2', v.ctrl2)
  root.style.setProperty('--hover', v.hover)
  root.style.setProperty('--focus-ring', v.focusRing)
  root.style.setProperty('--code-bg', v.codeBg)
  root.style.setProperty('--quote-line', v.quoteLine)
  root.style.setProperty('--tag-bg', v.tagBg)
  root.style.setProperty('--sh-card', v.shCard)
  root.style.setProperty('--paper-shadow', v.paperShadow)
  root.style.setProperty('--tb-shadow', v.tbShadow)
}

// 字号基准（px）：档位与 ui.ts 的 Fs 枚举一一对应，其余层级按 fsTokens 比例派生
const FS_BASE: Record<Fs, number> = { xs: 12, sm: 13, md: 14, lg: 16, xl: 18 }
// 字号刻度：以 --fs 为基准，派生各层级文字大小（正文/小字/标题/大标题等）
function fsTokens(fs: number) {
  const clamp = (v: number) => Math.round(v * 10) / 10
  return {
    '--fs': fs + 'px',            // 正文
    '--fs-xs': clamp(fs * 0.78) + 'px',   // 辅助小字/元数据
    '--fs-sm': clamp(fs * 0.9) + 'px',    // 摘要/引言
    '--fs-lg': clamp(fs * 1.28) + 'px',   // 卡片标题/小节
    '--fs-title': clamp(fs * 1.78) + 'px',// 正文大标题 / 页面标题
    '--fs-xl': clamp(fs * 2.2) + 'px',    // 站名/hero
    '--fs-2xl': clamp(fs * 2.9) + 'px',   // 特大（空态/首屏）
  } as Record<string, string>
}

function applyCssVars() {
  const a = ui.accent === 'custom'
    ? {
        brand: ui.accentCustom,
        brandD: shade(ui.accentCustom, -0.18),
        brand2: shiftHue(ui.accentCustom, -32),
        brand3: shiftHue(ui.accentCustom, -62),
      }
    : (ACCENTS[ui.accent] || ACCENTS.violet)
  root.style.setProperty('--brand', a.brand)
  root.style.setProperty('--brand-d', a.brandD)
  root.style.setProperty('--brand-2', a.brand2)
  root.style.setProperty('--brand-3', a.brand3)
  const r = RADII[ui.radius] || RADII.md
  root.style.setProperty('--r', r.r)
  root.style.setProperty('--r-sm', r.rSm)
  root.style.setProperty('--r-card', r.rCard)
  root.style.setProperty('--r-wid', r.rWid)
  const d = DENSITIES[ui.density] || DENSITIES.comfy
  root.style.setProperty('--gap', d.gap)
  root.style.setProperty('--sp-1', d.s1)
  root.style.setProperty('--sp-2', d.s2)
  root.style.setProperty('--sp-3', d.s3)
  root.style.setProperty('--sp-4', d.s4)
  root.style.setProperty('--sp-5', d.s5)
  root.style.setProperty('--pad', ui.pad + 'px')
  // 主区间距倍率：派生「三栏间缝隙」--split-w 与舞台顶距 --st-top（见 app.css），
  // 值本身只改间距、不改卡片内部留白
  root.style.setProperty('--mgap', String(ui.mainGap))
  const fsBase = FS_BASE[ui.fs] ?? 14
  for (const [k, v] of Object.entries(fsTokens(fsBase))) root.style.setProperty(k, v)
  root.style.setProperty('--bg-str', String(ui.bgStrength / 100))
  // 图层：图层3（顶栏/重点容器）由 glass 驱动；图层2（内容面卡片）由 l2Opacity 独立驱动
  // 玻璃效果为「实底」时，各层透明度强制 1（去玻璃）
  const solid = ui.glassType === 'solid'
  const l3 = solid ? 1 : Math.max(0.5, 1 - ui.glass / 100 * 0.55)
  const l2 = solid ? 1 : Math.max(0.5, ui.l2Opacity / 100)
  // 有壁纸时：内容面适度通透（≤0.88 / 0.92），让壁纸透出，消除「实底矩形」的生硬边界
  const wall = !!ui.bgImage
  const l3v = wall ? Math.min(l3, 0.92) : l3
  const l2v = wall ? Math.min(l2, 0.88) : l2
  root.style.setProperty('--tb-a', String(l3v))
  root.style.setProperty('--surf-a', String(l2v))
  root.style.setProperty('--l2-a', String(l2v))
  // 图层2淡色相：内容面背景混入很淡的品牌色（0~0.3）
  root.style.setProperty('--l2-tint', String(ui.l2Tint / 100))
  // 列宽（供 --side-w 舞台宽度计算实时跟随）
  root.style.setProperty('--bl', ui.cols.bl + 'px')
  root.style.setProperty('--br', ui.cols.br + 'px')
  root.style.setProperty('--b-l', ui.cols.b_l + 'px')
  root.style.setProperty('--b-r', ui.cols.b_r + 'px')
  // 博客三栏宽度上限（settings 模式沿用博客舞台）
  root.style.setProperty('--blog-cap', ui.blogCap + 'px')
  applyStyleVars()
  root.setAttribute('data-theme', ui.theme)
  root.setAttribute('data-bg-effect', ui.bgEffect)
  root.setAttribute('data-glass', ui.glassType)
}
watch(() => [ui.accent, ui.accentCustom, ui.radius, ui.density, ui.stylePreset, ui.pad, ui.mainGap, ui.fs, ui.theme, ui.bgStrength, ui.bgEffect, ui.glass, ui.l2Opacity, ui.l2Tint, ui.glassType, ui.bgImage, ui.cols.bl, ui.cols.br, ui.cols.b_l, ui.cols.b_r, ui.blogCap] as const, applyCssVars)

onMounted(() => {
  ui.restore()
  applyCssVars()
  account.load()
  auth.init()
})
</script>

<template>
  <router-view />
  <ReaderSettingsDialog />
</template>