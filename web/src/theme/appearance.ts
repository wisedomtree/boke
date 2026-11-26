// 外观令牌唯一计算入口（需求 7「统一、无遗漏、无冲突」的落点）。
// 为什么集中：此前强调色推导、预设中性色、四图层 alpha、玻璃参数散落在 App.vue / app.css / glass.ts /
// useL2Glass 四处，各自夹带默认值与补偿逻辑，改一处很容易漏另一处（例如「开玻璃就自动改次级文字色」）。
// 现在只在这里做计算，App.vue 退化为「取结果 → 写根变量」，组件 CSS 只消费变量。
import type { Accent, Density, Fs, Radius, StylePreset, TextColors, TextTier, Theme } from '@/stores/ui'
import { PRESETS, type PresetNeutral } from './presets'
import { RADII, DENSITIES } from './tokens'

// ---- 强调色板与自选色推导 ----
// 「相近色系」= 与主题色同族但不同色相的饱和色（沿色环相邻推移），而非向白/黑混合的淡色。
export const ACCENTS: Record<Exclude<Accent, 'custom'>, { brand: string; brandD: string; brand2: string; brand3: string }> = {
  violet: { brand: '#5E5CE6', brandD: '#4543d6', brand2: '#3D7BFF', brand3: '#2BD1B8' },
  sky: { brand: '#0A84FF', brandD: '#0068D6', brand2: '#14C6C9', brand3: '#25D6A0' },
  emerald: { brand: '#30D158', brandD: '#1FA94B', brand2: '#1DC9A8', brand3: '#17C4D8' },
  rose: { brand: '#FF375F', brandD: '#E0254C', brand2: '#FF5FB0', brand3: '#9A6BFF' },
  amber: { brand: '#FF9F0A', brandD: '#E08600', brand2: '#FFC035', brand3: '#FF6A3D' },
}

export function hexToRgb(hex: string): [number, number, number] {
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

export function resolveAccent(accent: Accent, custom: string) {
  if (accent !== 'custom') return ACCENTS[accent] || ACCENTS.violet
  return {
    brand: custom,
    brandD: shade(custom, -0.18),
    brand2: shiftHue(custom, -32),
    brand3: shiftHue(custom, -62),
  }
}

// ---- 文字颜色：预设 + 用户自定义（按主题分别保存，见 ui.textColors）----
const HEX_RE = /^#[0-9a-fA-F]{6}$/
export const TEXT_TIERS: TextTier[] = ['ink', 'ink2', 'ink3', 'ink4']

/** 用户自定义色优先，非法值（空串/简写/非 hex）回落到预设。文字色与透明度、玻璃开关完全无关。 */
export function resolveTextPalette(base: PresetNeutral, tc: TextColors, theme: Theme): Pick<PresetNeutral, TextTier> {
  const preset = { ink: base.ink, ink2: base.ink2, ink3: base.ink3, ink4: base.ink4 }
  if (!tc.enabled) return preset
  const custom = tc[theme] || {}
  const out = { ...preset }
  for (const tier of TEXT_TIERS) {
    const v = custom[tier]
    if (typeof v === 'string' && HEX_RE.test(v)) out[tier] = v
  }
  return out
}

// ---- 字号刻度 ----
export const FS_BASE: Record<Fs, number> = { xs: 12, sm: 13, md: 14, lg: 16, xl: 18 }
function fsTokens(fs: number) {
  const r = (v: number) => Math.round(v * 10) / 10
  return {
    '--fs': fs + 'px',
    '--fs-xs': r(fs * 0.78) + 'px',
    '--fs-sm': r(fs * 0.9) + 'px',
    '--fs-lg': r(fs * 1.28) + 'px',
    '--fs-title': r(fs * 1.78) + 'px',
    '--fs-xl': r(fs * 2.2) + 'px',
    '--fs-2xl': r(fs * 2.9) + 'px',
  } as Record<string, string>
}

// ---- 外观输入（结构类型：直接传 Pinia store 实例即可，无需在 App.vue 里再抄一份字段）----
export interface AppearanceInput {
  accent: Accent
  accentCustom: string
  stylePreset: StylePreset
  theme: Theme
  textColors: TextColors
  radius: Radius
  density: Density
  fs: Fs
  pad: number
  mainGap: number
  bgStrength: number
  bgEffect: string
  l2Opacity: number
  l3Opacity: number
  l4Opacity: number
  l2Tint: number
  cols: { bl: number; br: number; b_l: number; b_r: number; sc_l: number }
  blogCap: number
  fx: { l2GlassEnabled: boolean; l3GlassEnabled: boolean; l4GlassEnabled: boolean; l2GlassBlur: number; l2GlassSheen: number }
}

export interface AppearanceResult {
  vars: Record<string, string>
  attrs: Record<string, string>
}

/**
 * 计算全部外观变量。纯函数：同输入同输出，可被单测覆盖（appearance.spec.ts）。
 * 铁律：图层 alpha 只用于「背景/描边/阴影」，任何文字相关变量（--ink*）都不读 alpha。
 */
export function computeAppearance(ui: AppearanceInput, fxLevel: string): AppearanceResult {
  const vars: Record<string, string> = {}
  const attrs: Record<string, string> = {}

  // 1) 强调色
  const a = resolveAccent(ui.accent, ui.accentCustom)
  vars['--brand'] = a.brand
  vars['--brand-d'] = a.brandD
  vars['--brand-2'] = a.brand2
  vars['--brand-3'] = a.brand3

  // 2) 预设中性色 + 用户自定义文字色（不再有「开玻璃自动加深次级文字」的隐式补偿）
  const p = PRESETS[ui.stylePreset] || PRESETS.apple
  const base = ui.theme === 'dark' ? p.dark : p.light
  const text = resolveTextPalette(base, ui.textColors, ui.theme)
  vars['--paper'] = base.paper
  vars['--paper-sheen'] = base.paperSheen
  vars['--ink'] = text.ink
  vars['--ink-2'] = text.ink2
  vars['--ink-3'] = text.ink3
  vars['--ink-4'] = text.ink4
  vars['--line'] = base.line
  vars['--app-bg'] = base.appBg
  vars['--ctrl'] = base.ctrl
  vars['--ctrl-2'] = base.ctrl2
  vars['--hover'] = base.hover
  vars['--focus-ring'] = base.focusRing
  vars['--code-bg'] = base.codeBg
  vars['--quote-line'] = base.quoteLine
  vars['--tag-bg'] = base.tagBg
  vars['--sh-card'] = base.shCard
  vars['--paper-shadow'] = base.paperShadow
  vars['--tb-shadow'] = base.tbShadow

  // 3) 圆角 / 密度 / 字号 / 留白
  const r = RADII[ui.radius] || RADII.md
  vars['--r'] = r.r; vars['--r-sm'] = r.rSm; vars['--r-card'] = r.rCard; vars['--r-wid'] = r.rWid
  const d = DENSITIES[ui.density] || DENSITIES.comfy
  vars['--gap'] = d.gap
  vars['--sp-1'] = d.s1; vars['--sp-2'] = d.s2; vars['--sp-3'] = d.s3; vars['--sp-4'] = d.s4; vars['--sp-5'] = d.s5
  vars['--pad'] = ui.pad + 'px'
  vars['--mgap'] = String(ui.mainGap)
  Object.assign(vars, fsTokens(FS_BASE[ui.fs] ?? 14))
  vars['--bg-str'] = String(ui.bgStrength / 100)

  // 4) 四图层通透度：只产出 alpha，绝不产出 opacity
  const l2 = Math.max(0, Math.min(100, ui.l2Opacity)) / 100
  const l3 = Math.max(0, Math.min(100, ui.l3Opacity)) / 100
  const l4 = Math.max(0, Math.min(100, ui.l4Opacity)) / 100
  vars['--tb-a'] = String(l2)     // 顶栏归图层2
  vars['--surf-a'] = String(l2)   // 博客区域面（历史别名，保留以免大面积改 CSS）
  vars['--l2-a'] = String(l2)
  vars['--l3-a'] = String(l3)
  vars['--l4-a'] = String(l4)
  vars['--l2-tint'] = String(Math.max(0, Math.min(30, ui.l2Tint)) / 100)

  // 5) 玻璃：三层共用一套参数；深色主题降低内高光强度（白色内环在暗面上会「过曝」）
  const glassAny = ui.fx.l2GlassEnabled || ui.fx.l3GlassEnabled || ui.fx.l4GlassEnabled
  const dark = ui.theme === 'dark'
  const k = Math.max(0, Math.min(1, ui.fx.l2GlassSheen))
  const kk = k * (dark ? 0.55 : 1)
  vars['--g-blur'] = (ui.fx.l2GlassBlur || 0) + 'px'
  vars['--g-sat'] = '1.25'
  vars['--glass-sheen'] = 'none'
  vars['--glass-edge'] = glassAny
    ? (dark ? 'rgba(200,210,255,.20)' : 'rgba(255,255,255,.62)')
    : 'var(--line)'
  // 边缘内高光改为「根变量 + 各元素 box-shadow 末尾拼接」：避免内联 box-shadow 覆盖 .widget-c:hover 等类阴影
  vars['--glass-glow'] = glassAny
    ? `inset 0 1px 0 rgba(255,255,255,${(0.55 * kk).toFixed(3)}),` +
      `inset 0 0 2px rgba(255,255,255,${(0.34 * kk).toFixed(3)}),` +
      `inset 0 0 12px rgba(255,255,255,${(0.16 * kk).toFixed(3)})`
    : '0 0 0 0 transparent'

  // 第52轮：文字包边（第51轮引入的 body text-shadow）已移除。
  // 为什么撤：光晕在浅色纸面上会把字周「糊出一圈」，看着像描边而不是清晰；可读性改由
  // 「图层 alpha 不进文字 + 玻璃只压背景」保证（见 ADR-46）。

  // 6) 列宽 / 博客容量
  vars['--bl'] = ui.cols.bl + 'px'
  vars['--br'] = ui.cols.br + 'px'
  vars['--b-l'] = ui.cols.b_l + 'px'
  vars['--b-r'] = ui.cols.b_r + 'px'
  vars['--blog-cap'] = ui.blogCap + 'px'

  // 8) 根节点属性
  attrs['data-theme'] = ui.theme
  attrs['data-bg-effect'] = ui.bgEffect
  attrs['data-fx'] = fxLevel
  attrs['data-glass3'] = ui.fx.l3GlassEnabled ? 'on' : 'off'
  // 图层4（浮层）玻璃：弹窗/菜单/下拉在 CSS 侧统一走 backdrop-filter（与图层3 同款参数）。
  // 大卡片由 useLayerGlass(...,'l4') 写内联 backdrop-filter，两套并存不冲突（第51轮起都是纯模糊）。
  attrs['data-glass4'] = ui.fx.l4GlassEnabled ? 'on' : 'off'

  return { vars, attrs }
}
