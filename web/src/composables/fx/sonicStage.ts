// 音乐舞台「3D 声场地形」特效（第45轮）：接入 Mineradio 的 sonic-topography 预设。
// 为什么 vendor 而不是重写：用户明确要求「不要自己写，查看参考项目的实现」——
// 该预设（约 1100 行）包含地形 shader、涟漪、流星、悬浮块等完整算法，自研无法对齐观感。
// 本地只做「宿主适配」：提供 scene/camera/renderer、把 player 频谱映射为 8 段频带、
// 把本项目的四项滑杆映射为预设参数；three 与预设都走动态 import，不进首屏 chunk。
//
// 第47轮：视角交互改为复刻参考项目（见 fx/stagePose）——
// 拖拽旋转世界（带惯性）、滚轮缩放视距、双击回正、单击涟漪；相机只保留「电影级慢漂移 + 节拍冲量」。
// 旧实现的「鼠标视差」与参考项目不同：它让机位随指针硬移，观感像在拖动一张纸，而不是在轨摄像。
import type { FxModule } from './engine'
import type { FxContext } from './quality'
import { readSignals } from './audioReactive'
import { useUiStore } from '@/stores/ui'
import { stagePose, tickStagePose, registerStageRipple } from './stagePose'
import { paletteNow } from './coverPalette'

// 相机基线取自参考项目 SONIC_ORBIT_BASELINE（theta 0 / phi .18 / radius 8.4）；
// 本项目舞台比全屏矮，phi 默认略抬高（sonicTilt=28 → phi≈0.22）让地形带更靠近视觉中心。
const BASE_RADIUS = 8.4
const FOV = 45

function clampN(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v))
}

// CSS 变量取色并校验为 #rrggbb（预设只接受十六进制），失败回退品牌默认值
function cssHex(el: HTMLElement | null, name: string, fallback: string): string {
  if (!el) return fallback
  try {
    const v = getComputedStyle(el).getPropertyValue(name).trim()
    return /^#[0-9a-fA-F]{6}$/.test(v) ? v : fallback
  } catch { return fallback }
}

export function createSonicStage(): FxModule {
  let renderer: import('three').WebGLRenderer | null = null
  let scene: import('three').Scene | null = null
  let camera: import('three').PerspectiveCamera | null = null
  let api: typeof import('@/vendor/sonic-topography-preset') | null = null
  let ro: ResizeObserver | null = null
  let host: HTMLElement | null = null
  let disposed = false
  let colors = { base: '#05070c', cool: '#5E5CE6', warm: '#2BD1B8', accent: '#3D7BFF' }
  let colorRefreshAt = 0
  let offRipple: (() => void) | null = null
  // 预设/驱动一旦抛错就停画：rAF 回调里未捕获异常会打断整个特效引擎，连累星河/回响
  let failed = false

  function refreshColors(): void {
    // 第48轮用户第5点：优先用当前专辑封面的采样色（coverPalette 在切歌时异步写入），
    // 采样失败/未完成时回落到主题品牌色——地形永远有颜色，不会因为封面读不到像素而变灰。
    const fx = useUiStore().fx
    const pal = fx.coverColor === 'on' ? paletteNow() : null
    colors = {
      base: '#05070c',
      cool: pal?.cool || cssHex(host, '--brand', '#5E5CE6'),
      warm: pal?.warm || cssHex(host, '--brand-3', '#2BD1B8'),
      accent: pal?.accent || cssHex(host, '--brand-2', '#3D7BFF'),
    }
  }

  function fit(): void {
    if (!renderer || !camera || !host) return
    const w = Math.max(2, host.clientWidth)
    const h = Math.max(2, host.clientHeight)
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
  }

  // 相机 = 电影级慢漂移（参考 01-scene/03-focus-cinema-camera.js）+ 节拍冲量。
  // 为什么不再做指针视差：参考项目的机位不随指针移动，拖拽改变的是「世界姿态」
  // （stagePose 交给预设的 visualRotation 去旋转 root）。机位若还跟着指针走，
  // 就变成同时拖两个东西，观感互相打架。
  // 幅度：theta ±0.012rad / phi ±0.010rad / radius ±0.8%——只有「呼吸感」，不抢地形主体。
  function placeCamera(t: number, beat: number): void {
    if (!camera) return
    const fx = useUiStore().fx
    const phi = clampN(
      0.08 + (fx.sonicTilt / 100) * 0.5 + Math.sin(t * 0.06 + 1) * 0.010 + beat * 0.004,
      0.02, 1.4,
    )
    const theta = Math.sin(t * 0.08) * 0.012
    // 滚轮缩放叠加在用户设定视距上（stagePose.zoom 由 tickStagePose 指数逼近目标）
    const radius = BASE_RADIUS * (fx.sonicDist / 100) * stagePose.zoom
      * (1 + Math.sin(t * 0.04 + 2) * 0.010 - beat * 0.02)
    const cy = Math.cos(phi), yy = Math.sin(phi)
    camera.position.set(radius * cy * Math.sin(theta), radius * yy, radius * cy * Math.cos(theta))
    camera.lookAt(0, 0, 0)
  }

  // 预设参数：本项目只暴露四个滑杆（密度/振幅/自转/辉光），其余取参考项目默认值。
  // performanceQuality 决定地形网格上限（预设内部按 eco/balanced/high/ultra 分档）。
  function readFx(level: FxContext['level']): Record<string, unknown> {
    const fx = useUiStore().fx
    return {
      preset: 7,
      performanceQuality: level === 'low' ? 'eco' : level === 'high' ? 'high' : 'balanced',
      sonicGroundDensity: clampN(46 * fx.sonicDensity, 18, 100),
      sonicGroundAmplitude: clampN(50 * fx.sonicAmplitude, 0, 100),
      sonicGroundAutoRotate: clampN(50 * fx.sonicRotate, 0, 100),
      sonicGroundGlow: clampN(68 * fx.sonicGlow, 0, 100),
      sonicGroundMotionSpeed: 50,
      sonicGroundColorMode: 'custom',
      sonicGroundBaseColor: colors.base,
      sonicGroundCoolColor: colors.cool,
      sonicGroundWarmColor: colors.warm,
      sonicGroundAccentColor: colors.accent,
    }
  }

  function draw(ctx: FxContext, dt: number, t: number): void {
    if (!renderer || !scene || !camera || !api || failed) return
    try {
      // 主题/强调色可能随时切换：每 1s 刷新一次取色，避免每帧 getComputedStyle
      if (t > colorRefreshAt) { refreshColors(); colorRefreshAt = t + 1 }
      // 世界姿态由 stagePose 独占积分（星河也调同一个 tick，t 去重保证一帧只算一次）
      tickStagePose(dt, t)
      const sig = readSignals()
      placeCamera(t, sig.beat)
      api.update(dt, {
        scene,
        fx: readFx(ctx.level),
        audio: { bass: sig.bass, mid: sig.mid, treble: sig.high, beat: sig.beat, energy: sig.level },
        // 预设内部把 visualRotation 直接乘到 root.rotation 上（拖拽 = 旋转世界，不是转相机）
        visualRotation: { x: stagePose.rotX, y: stagePose.rotY },
        visualRotationActive: stagePose.dragging,
        time: t,
      })
      renderer.render(scene, camera)
    } catch (err) {
      failed = true
      console.warn('[sonicStage] 3D 舞台渲染失败，已停画', err)
    }
  }

  return {
    name: 'sonicStage',

    enabled(): boolean {
      return useUiStore().fx.musicVisual === 'sonic'
    },

    async mount(el, ctx): Promise<void> {
      if (disposed || !el) return
      host = el
      refreshColors()
      const THREE = await import('three')
      const mod = await import('@/vendor/sonic-topography-preset')
      if (disposed || !host) return
      api = mod

      scene = new THREE.Scene()
      camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 200)
      placeCamera(0, 0)

      // WebGL 不可用（极老设备/驱动黑名单）时静默失败：歌词与药丸仍可用，不弹错误打断播放
      try {
        renderer = new THREE.WebGLRenderer({ alpha: true, antialias: false, powerPreference: 'low-power' })
      } catch {
        renderer = null
        return
      }
      renderer.setPixelRatio(ctx.dpr)
      renderer.domElement.style.cssText = 'width:100%;height:100%;display:block'
      host.appendChild(renderer.domElement)
      fit()

      if (typeof ResizeObserver !== 'undefined') {
        ro = new ResizeObserver(() => fit())
        ro.observe(host)
      }
      // 指针交互统一由 stagePose 绑定在舞台外壳（.mpl-stage）上：
      // 拖拽旋转世界 / 滚轮缩放 / 双击回正 / 单击涟漪。画布 pointer-events:none，不抢事件。
      offRipple = registerStageRipple((nx, nz, strength) => api?.pointerRipple(nx, nz, strength))
      // reduced-motion：只画一帧静态地形（预设不带自身时间推进）
      if (ctx.reduced) draw(ctx, 0, 0)
    },

    frame(ctx, dt, t): void {
      draw(ctx, dt, t)
    },

    unmount(): void {
      disposed = true
      ro?.disconnect(); ro = null
      offRipple?.(); offRipple = null
      api?.clearLayer()
      api = null
      if (renderer) {
        renderer.dispose()
        if (renderer.domElement.parentNode) renderer.domElement.parentNode.removeChild(renderer.domElement)
      }
      scene?.clear()
      renderer = null; scene = null; camera = null; host = null
    },
  }
}
