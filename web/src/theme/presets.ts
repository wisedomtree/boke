// 预设风格中性色令牌（从 App.vue 抽出）：
// 只控制「黑白灰」这层（纸面/墨色/描边/阴影/底色），强调色由 ACCENTS 独立控制，
// 放在独立模块便于 appearance.ts 统一合并「预设 + 用户自定义文字色」。
import type { StylePreset } from '@/stores/ui'

export type PresetNeutral = {
  paper: string; paperSheen: string; ink: string; ink2: string; ink3: string; ink4: string;
  line: string; appBg: string; ctrl: string; ctrl2: string; hover: string; focusRing: string;
  codeBg: string; quoteLine: string; tagBg: string; shCard: string; paperShadow: string; tbShadow: string
}

export const PRESETS: Record<StylePreset, { light: PresetNeutral; dark: PresetNeutral }> = {
  // 苹果：纯白纸面、近黑墨色、克制灰线、极柔和深阴影，最凝练干净
  apple: {
    light: { paper: '#FFFFFF', paperSheen: 'rgba(255,255,255,.85)', ink: '#1D1D1F', ink2: '#5A5A5E', ink3: '#8A8A8E', ink4: '#C7C7CC', line: 'rgba(0,0,0,.08)', appBg: '#F2F2F7', ctrl: 'rgba(30,32,50,.05)', ctrl2: 'rgba(30,32,50,.09)', hover: 'rgba(30,32,50,.045)', focusRing: 'color-mix(in srgb,var(--brand) 20%,transparent)', codeBg: 'rgba(30,32,50,.07)', quoteLine: 'color-mix(in srgb,var(--brand) 20%,transparent)', tagBg: 'rgba(30,32,50,.05)', shCard: '0 1px 2px rgba(0,0,0,.04),0 14px 34px -18px rgba(0,0,0,.14)', paperShadow: '0 1px 2px rgba(0,0,0,.04),0 18px 44px -16px rgba(0,0,0,.12)', tbShadow: '0 1px 2px rgba(0,0,0,.05)' },
    dark: { paper: '#1C1C1E', paperSheen: 'rgba(29,32,46,.86)', ink: '#F2F2F7', ink2: '#AEAEB2', ink3: '#8E8E93', ink4: '#5A5A5E', line: 'rgba(200,206,255,.10)', appBg: '#0E0E10', ctrl: 'rgba(255,255,255,.06)', ctrl2: 'rgba(255,255,255,.10)', hover: 'rgba(255,255,255,.05)', focusRing: 'color-mix(in srgb,var(--brand) 20%,transparent)', codeBg: 'rgba(255,255,255,.08)', quoteLine: 'color-mix(in srgb,var(--brand) 20%,transparent)', tagBg: 'rgba(255,255,255,.06)', shCard: '0 1px 2px rgba(0,0,0,.4),0 16px 40px -18px rgba(0,0,0,.5)', paperShadow: '0 1px 2px rgba(0,0,0,.4),0 18px 44px -16px rgba(0,0,0,.52)', tbShadow: '0 1px 2px rgba(0,0,0,.22)' },
  },
  // 单色：纯灰度，去色偏（黑最黑、白最白），最接近「黑白灰」的本义
  mono: {
    light: { paper: '#FBFBFB', paperSheen: 'rgba(255,255,255,.9)', ink: '#171717', ink2: '#525252', ink3: '#8A8A8A', ink4: '#C4C4C4', line: 'rgba(0,0,0,.09)', appBg: '#EDEDED', ctrl: 'rgba(0,0,0,.045)', ctrl2: 'rgba(0,0,0,.08)', hover: 'rgba(0,0,0,.04)', focusRing: 'rgba(0,0,0,.10)', codeBg: 'rgba(0,0,0,.06)', quoteLine: 'rgba(0,0,0,.12)', tagBg: 'rgba(0,0,0,.045)', shCard: '0 1px 2px rgba(0,0,0,.05),0 14px 34px -18px rgba(0,0,0,.16)', paperShadow: '0 1px 2px rgba(0,0,0,.05),0 18px 44px -16px rgba(0,0,0,.15)', tbShadow: '0 1px 2px rgba(0,0,0,.06)' },
    dark: { paper: '#121212', paperSheen: 'rgba(18,18,18,.86)', ink: '#EDEDED', ink2: '#A3A3A3', ink3: '#787878', ink4: '#4A4A4A', line: 'rgba(255,255,255,.09)', appBg: '#0A0A0A', ctrl: 'rgba(255,255,255,.06)', ctrl2: 'rgba(255,255,255,.10)', hover: 'rgba(255,255,255,.04)', focusRing: 'rgba(255,255,255,.14)', codeBg: 'rgba(255,255,255,.08)', quoteLine: 'rgba(255,255,255,.16)', tagBg: 'rgba(255,255,255,.06)', shCard: '0 1px 2px rgba(0,0,0,.5),0 16px 40px -18px rgba(0,0,0,.55)', paperShadow: '0 1px 2px rgba(0,0,0,.5),0 18px 44px -16px rgba(0,0,0,.58)', tbShadow: '0 1px 2px rgba(0,0,0,.35)' },
  },
  // 石墨：暖调哑光灰纸面、更深的墨色，偏杂志/编辑质感
  graphite: {
    light: { paper: '#F4F4F6', paperSheen: 'rgba(255,255,255,.8)', ink: '#232326', ink2: '#5F5F6B', ink3: '#93939F', ink4: '#C6C6CE', line: 'rgba(40,40,50,.09)', appBg: '#E8E8EC', ctrl: 'rgba(40,40,50,.05)', ctrl2: 'rgba(40,40,50,.10)', hover: 'rgba(40,40,50,.05)', focusRing: 'color-mix(in srgb,var(--brand) 20%,transparent)', codeBg: 'rgba(40,40,50,.07)', quoteLine: 'color-mix(in srgb,var(--brand) 20%,transparent)', tagBg: 'rgba(40,40,50,.05)', shCard: '0 1px 2px rgba(35,35,45,.06),0 14px 34px -18px rgba(35,35,45,.20)', paperShadow: '0 1px 2px rgba(35,35,45,.06),0 18px 44px -16px rgba(35,35,45,.18)', tbShadow: '0 1px 2px rgba(35,35,45,.07)' },
    dark: { paper: '#1E1E22', paperSheen: 'rgba(30,30,34,.86)', ink: '#E8E8EE', ink2: '#A0A0AF', ink3: '#72727F', ink4: '#4A4A55', line: 'rgba(200,200,220,.09)', appBg: '#111114', ctrl: 'rgba(200,200,220,.06)', ctrl2: 'rgba(200,200,220,.11)', hover: 'rgba(200,200,220,.05)', focusRing: 'color-mix(in srgb,var(--brand) 20%,transparent)', codeBg: 'rgba(200,200,220,.08)', quoteLine: 'color-mix(in srgb,var(--brand) 20%,transparent)', tagBg: 'rgba(200,200,220,.06)', shCard: '0 1px 2px rgba(0,0,0,.38),0 16px 40px -18px rgba(0,0,0,.5)', paperShadow: '0 1px 2px rgba(0,0,0,.38),0 18px 44px -16px rgba(0,0,0,.52)', tbShadow: '0 1px 2px rgba(0,0,0,.3)' },
  },
  // 珍珠：暖调奶油白纸面、接近黑色的暖墨，柔和高级的暖白
  pearl: {
    light: { paper: '#FAFAF8', paperSheen: 'rgba(255,255,252,.82)', ink: '#262520', ink2: '#615E52', ink3: '#94907F', ink4: '#C9C5B8', line: 'rgba(50,45,30,.09)', appBg: '#F1F0EB', ctrl: 'rgba(60,52,35,.05)', ctrl2: 'rgba(60,52,35,.10)', hover: 'rgba(60,52,35,.045)', focusRing: 'color-mix(in srgb,var(--brand) 20%,transparent)', codeBg: 'rgba(60,52,35,.07)', quoteLine: 'color-mix(in srgb,var(--brand) 20%,transparent)', tagBg: 'rgba(60,52,35,.05)', shCard: '0 1px 2px rgba(60,52,35,.06),0 14px 34px -18px rgba(60,52,35,.18)', paperShadow: '0 1px 2px rgba(60,52,35,.06),0 18px 44px -16px rgba(60,52,35,.16)', tbShadow: '0 1px 2px rgba(60,52,35,.07)' },
    dark: { paper: '#1F1E1B', paperSheen: 'rgba(31,30,27,.86)', ink: '#F0EDE6', ink2: '#A6A29A', ink3: '#76736C', ink4: '#4A4841', line: 'rgba(230,225,210,.09)', appBg: '#131210', ctrl: 'rgba(230,225,210,.06)', ctrl2: 'rgba(230,225,210,.11)', hover: 'rgba(230,225,210,.05)', focusRing: 'color-mix(in srgb,var(--brand) 20%,transparent)', codeBg: 'rgba(230,225,210,.08)', quoteLine: 'color-mix(in srgb,var(--brand) 20%,transparent)', tagBg: 'rgba(230,225,210,.06)', shCard: '0 1px 2px rgba(0,0,0,.42),0 16px 40px -18px rgba(0,0,0,.5)', paperShadow: '0 1px 2px rgba(0,0,0,.42),0 18px 44px -16px rgba(0,0,0,.53)', tbShadow: '0 1px 2px rgba(0,0,0,.3)' },
  },
}
