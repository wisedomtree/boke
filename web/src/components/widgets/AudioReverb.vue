<script setup lang="ts">
// 音域回响（第41轮）：把当前音乐的低/中/高频能量映射为圆盘外圈的环形律动（Canvas 2D）。
// 参考 Mineradio `05-playback/08-audio-graph-controls.js` 的多频段能量分析；本项目**复用** player store 的
// spectrum 聚合（不新建 AudioContext、不重复 getByteFrequencyData），只做「信号 → 视觉」映射。
// 三种形态：ring(同心环) / bars(辐射柱) / wave(波形环)；off 时不注册（零开销）。
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { registerFx, unregisterFx, wakeFx, type FxModule } from '@/composables/fx/engine'
import { readSignals, approach } from '@/composables/fx/audioReactive'
import { useUiStore } from '@/stores/ui'
import { usePlayerStore } from '@/stores/player'

const props = withDefaults(defineProps<{ size?: number }>(), { size: 0 })

const canvasRef = ref<HTMLCanvasElement | null>(null)
const ui = useUiStore()
const ps = usePlayerStore()

// 模块内平滑状态（帧率无关指数逼近，避免暂停瞬间硬切）
let bass = 0, mid = 0, high = 0, level = 0
// 暂停后能量已衰减干净 → 停止参与（满足 §5.1 验收②：暂停后 rAF 停，画面清空无残影）
let settled = false

function draw(cv: HTMLCanvasElement, dt: number, t: number): void {
  const ctx = cv.getContext('2d')
  if (!ctx) return
  const dpr = Math.min(2, window.devicePixelRatio || 1)
  const w = cv.clientWidth, h = cv.clientHeight
  if (w < 2 || h < 2) return
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr)
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, w, h)

  const sig = readSignals()
  const gain = ui.fx.reverbGain || 1
  bass = approach(bass, Math.min(1, sig.bass * gain), dt, 0.18)
  mid = approach(mid, Math.min(1, sig.mid * gain), dt, 0.18)
  high = approach(high, Math.min(1, sig.high * gain), dt, 0.18)
  level = approach(level, Math.min(1, sig.level * gain), dt, 0.25)

  // 暂停且三频已衰减到阈值以下 → 清空画面并置 settled，下一帧 enabled() 返回 false，rAF 停表。
  // 必须先清空再退出：环形在零能量下仍有基础透明度，不清会留下静态残影。
  if (!ps.playing && Math.max(bass, mid, high, level) < 0.015) {
    bass = mid = high = level = 0
    ctx.clearRect(0, 0, w, h)
    settled = true
    return
  }

  const cx = w / 2, cy = h / 2
  const R = Math.min(w, h) / 2
  const brand = getComputedStyle(cv).getPropertyValue('--brand').trim() || '#5E5CE6'
  const style = ui.fx.reverbStyle

  ctx.lineCap = 'round'
  if (style === 'ring') {
    // 三圈：低音(大)/中音(中)/高音(小)，半径随能量外扩，透明度随能量上升
    const rings = [
      { e: bass, base: 0.66, amp: 0.20, lw: 2.2, a: 0.55 },
      { e: mid, base: 0.44, amp: 0.16, lw: 1.7, a: 0.45 },
      { e: high, base: 0.24, amp: 0.14, lw: 1.3, a: 0.38 },
    ]
    for (const r of rings) {
      const rad = R * (r.base + r.e * r.amp)
      ctx.beginPath()
      ctx.arc(cx, cy, rad, 0, Math.PI * 2)
      ctx.strokeStyle = brand
      ctx.globalAlpha = Math.max(0, Math.min(0.85, r.a * (0.35 + r.e * 0.65)))
      ctx.lineWidth = r.lw + r.e * 1.6
      ctx.stroke()
    }
  } else if (style === 'bars') {
    // 辐射柱：绕圆均分，长度按 (低/中/高) 混合能量
    const N = 56
    for (let i = 0; i < N; i++) {
      const a = (i / N) * Math.PI * 2 - Math.PI / 2
      const mix = 0.35 + level * 0.65
      const len = R * (0.10 + mix * 0.34) * (0.6 + 0.4 * Math.abs(Math.sin(i * 0.7 + t * 1.2)))
      ctx.beginPath()
      ctx.moveTo(cx + Math.cos(a) * R * 0.62, cy + Math.sin(a) * R * 0.62)
      ctx.lineTo(cx + Math.cos(a) * (R * 0.62 + len), cy + Math.sin(a) * (R * 0.62 + len))
      ctx.strokeStyle = brand
      ctx.globalAlpha = 0.30 + level * 0.5
      ctx.lineWidth = 1.6
      ctx.stroke()
    }
  } else if (style === 'wave') {
    // 波形环：把三频能量叠加为正弦扰动，绕圈绘制
    const N = 160
    const pulse = 0.5 + 0.5 * Math.sin(t * 1.92)
    ctx.beginPath()
    for (let i = 0; i <= N; i++) {
      const a = (i / N) * Math.PI * 2
      const mod = Math.sin(a * 5 + pulse * 6.28) * bass * 0.05 + Math.sin(a * 9) * high * 0.035 + mid * 0.02
      const rad = R * (0.66 + mod)
      const x = cx + Math.cos(a) * rad, y = cy + Math.sin(a) * rad
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
    }
    ctx.closePath()
    ctx.strokeStyle = brand
    ctx.globalAlpha = 0.35 + level * 0.5
    ctx.lineWidth = 1.8
    ctx.stroke()
  }
  ctx.globalAlpha = 1
}

const mod: FxModule = {
  name: 'audioReverb',
  // 播放中恒参与；暂停后先继续绘制直至能量衰减干净（settled），再退出 → rAF 随之停表（§5.1 验收②）
  enabled: () => ui.fx.reverbStyle !== 'off' && (ps.playing || !settled),
  // 挂载即按播放态定静止：暂停时直接 settled，避免零能量下画出一圈空环又退出的闪动
  mount() { settled = !ps.playing },
  frame(_ctx, dt, t) { if (canvasRef.value) draw(canvasRef.value, dt, t) },
  unmount() { bass = mid = high = level = 0; settled = false },
}

// `off` 时**不注册**（验收③：零开销）；切回其它风格时再注册
function syncRegister() {
  if (ui.fx.reverbStyle === 'off') { unregisterFx('audioReverb'); return }
  settled = !ps.playing
  registerFx(mod, canvasRef.value)
}
onMounted(syncRegister)
watch(() => ui.fx.reverbStyle, syncRegister)
// 播放恢复：引擎空闲自停后已无 rAF，需显式唤起（否则音域不再绘制）
watch(() => ps.playing, (v) => { if (v) { settled = false; wakeFx() } })
onBeforeUnmount(() => unregisterFx('audioReverb'))
</script>

<template>
  <canvas ref="canvasRef" class="arv" :style="props.size ? { width: `${props.size}px`, height: `${props.size}px` } : undefined"
    aria-hidden="true"></canvas>
</template>

<style scoped>
/* 覆盖在圆盘之上：绝对定位、不拦点击，尺寸默认撑满父容器（父容器需 position:relative） */
.arv{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:2}
</style>