// 第三方可视化预设（Mineradio sonic-topography）的类型声明。
// 该 JS 为 ES 模块化后的原样 vendor 文件，不做改动以保证算法一致；
// 这里只声明宿主实际调用的入口，避免 TS 因缺声明报 7016。
export const INDEX: number
export function isActive(fx: Record<string, unknown>): boolean
export interface SonicCtx {
  scene: import('three').Scene
  fx: Record<string, unknown>
  audio?: Record<string, number>
  time?: number
  // 第47轮：世界姿态（拖拽旋转）与是否正在拖拽；预设内部把 rotation 叠到 root 上。
  visualRotation?: { x: number; y: number }
  visualRotationActive?: boolean
}
export function update(dt: number, ctx: SonicCtx): void
export function clearLayer(): void
export function onPresetChange(prev: number, next: number, ctx?: SonicCtx): void
export function pointerRipple(worldX: number, worldZ: number, strength?: number): void
