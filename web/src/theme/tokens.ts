// 全局圆角/密度设计令牌：App.vue 写入 CSS 变量，SettingsPreview 等预览组件复用同一份取值，
// 保证「设置面板缩略预览」与「实际渲染」所见即所得（避免两处各自维护导致偏差）。
import type { Density, Radius } from '@/stores/ui'

// 圆角档位
export const RADII: Record<Radius, { r: string; rSm: string; rCard: string; rWid: string }> = {
  sm: { r: '8px', rSm: '6px', rCard: '10px', rWid: '12px' },
  md: { r: '12px', rSm: '9px', rCard: '14px', rWid: '16px' },
  lg: { r: '16px', rSm: '12px', rCard: '18px', rWid: '20px' },
}

// 密度档位（间距缩放）
export const DENSITIES: Record<Density, { gap: string; s1: string; s2: string; s3: string; s4: string; s5: string }> = {
  cozy: { gap: '10px', s1: '3px', s2: '6px', s3: '10px', s4: '14px', s5: '20px' },
  comfy: { gap: '12px', s1: '4px', s2: '8px', s3: '14px', s4: '20px', s5: '28px' },
  loose: { gap: '16px', s1: '6px', s2: '10px', s3: '18px', s4: '26px', s5: '36px' },
}
