// 音频 → 视觉信号桥：把 player store 的 spectrum 聚合为特效模块可直接消费的信号，
// 并提供两个常用加工（节拍脉冲 / 指数逼近），避免各特效各写一套平滑逻辑。
// 设计说明：读取刻意不走 Vue 响应式（rAF 中逐帧调用 readSignals），
// 否则每帧频率变化会触发响应式依赖重算，与「单 rAF + 合成器动效」的省流目标相悖。
import { usePlayerStore } from '@/stores/player'
import type { PlayerSignals } from '@/stores/player'

export type FxSignals = PlayerSignals

// 当前频谱信号（0..1）：bass 低音 / mid 中音 / high 高音 / level 综合响度 / beat 节拍包络
export function readSignals(): FxSignals {
  return usePlayerStore().spectrum
}

// 节拍脉冲：beat 上升沿触发一次满值（1），随后按 tau 指数衰减。
// 用于「一次性强调」类效果（发光爆发 / 脉冲环 / 歌词行切换脉冲）。
export function createBeatPulse(tau = 0.28): (beat: number, dt: number) => number {
  let pulse = 0
  let prev = 0
  return (beat, dt) => {
    if (beat > 0.55 && beat >= prev) pulse = 1
    prev = beat
    pulse *= Math.exp(-dt / Math.max(0.02, tau))
    return pulse
  }
}

// 指数逼近：把突变信号平滑到目标值（帧率无关），避免生硬跳变
export function approach(cur: number, target: number, dt: number, tau = 0.2): number {
  return cur + (target - cur) * (1 - Math.exp(-dt / Math.max(0.02, tau)))
}