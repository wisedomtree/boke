// 前端特效「质量档」裁决（单一来源）。
// 为什么单独成模块：星河 / 音域 / 玻璃 / 引力场等多个特效必须按同一档位决定粒子数、
// 刷新率与降级策略；若各自探测设备，会出现「同一台机器上某些特效开高、某些开低」的割裂观感。
// 裁决顺序：用户手动档位 > auto 设备探测；运行时自动降级只降不升（避免在临界点上反复抖动）。
import { ref } from 'vue'

export type FxQuality = 'auto' | 'high' | 'medium' | 'low'   // 用户可选档（含 auto）
export type FxLevel = 'high' | 'medium' | 'low'              // auto 解析后的实际档位

export interface FxContext {
  level: FxLevel      // 实际生效档位
  reduced: boolean    // 用户偏好「减少动效」
  dpr: number         // 有效设备像素比（≤2，防高分屏下像素量翻倍）
  targetFps: number   // 目标帧率（0 = 跟随 vsync）
}

const ORDER: FxLevel[] = ['low', 'medium', 'high']
export function levelRank(l: FxLevel): number { return ORDER.indexOf(l) }
export function clampLevel(l: unknown): FxLevel {
  return l === 'high' || l === 'medium' || l === 'low' ? l : 'medium'
}

function prefersReduced(): boolean {
  try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches } catch { return false }
}
function detectDpr(): number {
  return Math.min(2, Math.max(1, window.devicePixelRatio || 1))
}

// auto 设备探测：减少动效 / 省电模式 → low；核数与内存充足 → high；其余 → medium。
// 探测值仅作「起始档」，运行中引擎若持续掉帧会再降一档（见 reportFrame）。
function probeAuto(): FxLevel {
  if (prefersReduced()) return 'low'
  const cores = (navigator as Navigator).hardwareConcurrency || 4
  const mem = (navigator as Navigator & { deviceMemory?: number }).deviceMemory || 4   // GB（非标准，缺省按 4）
  let saveData = false
  try {
    const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection
    saveData = conn?.saveData === true
  } catch { saveData = false }
  if (saveData) return 'low'
  if (cores >= 8 && mem >= 8) return 'high'
  if (cores >= 4) return 'medium'
  return 'low'
}

// ---- 单例状态（模块级 ref，全局唯一）----
const quality = ref<FxQuality>('auto')
const autoBase = ref<FxLevel>(probeAuto())          // auto 探测基准（不随运行降级回写，供手动切回 auto 时复位）
const level = ref<FxLevel>(autoBase.value)          // 当前实际档位
const reduced = ref(prefersReduced())

export const fxQualityPref = quality
export const fxLevel = level
export const fxReduced = reduced

function resolveLevel(q: FxQuality): FxLevel {
  return q === 'auto' ? autoBase.value : clampLevel(q)
}

// 用户手动切档：重置到该档基准（手动档允许回升，故清空降级计数）
export function setQuality(q: FxQuality): void {
  quality.value = q
  level.value = resolveLevel(q)
  slowStreak = 0
}

// 设备环境变化（如外接显示器改 DPR）时刷新基准；auto 模式下同步当前档
export function refreshDevice(): void {
  autoBase.value = probeAuto()
  reduced.value = prefersReduced()
  if (quality.value === 'auto') level.value = autoBase.value
}

let slowStreak = 0
// 引擎每帧回报「本帧特效耗时」：连续 3 帧 > 16ms 判为掉帧 → 降一档。
// 只降不升：升档回到慢机器上会再次掉帧，形成抖动；用户手动档位优先，不自动降级。
export function reportFrame(frameMs: number): void {
  if (quality.value !== 'auto') return
  if (frameMs > 16) slowStreak++
  else slowStreak = Math.max(0, slowStreak - 1)
  if (slowStreak >= 3) {
    const i = levelRank(level.value)
    if (i > 0) level.value = ORDER[i - 1]
    slowStreak = 0
  }
}

export function fxContext(): FxContext {
  return {
    level: level.value,
    reduced: reduced.value,
    dpr: detectDpr(),
    targetFps: level.value === 'low' ? 30 : 0,
  }
}