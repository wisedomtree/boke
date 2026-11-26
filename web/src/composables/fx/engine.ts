// 前端特效「单 rAF 引擎」：所有特效模块共用唯一 requestAnimationFrame 驱动。
// 为什么：多特效各自 rAF 会争抢主线程（项目曾有「合成层超预算 → 顿挫」教训），
// 统一调度才能按模块 targetFps 做帧门控，并在 document.hidden 时立即停表省电。
// 使用方：模块 register 后由引擎在「首次 enable」时 mount、每帧（门控后）frame、可见性变化时停/起。
import { fxContext, reportFrame, type FxContext } from './quality'

export interface FxModule {
  name: string
  enabled(ctx: FxContext): boolean                              // 本帧是否参与（受质量档/用户开关约束）
  mount(el: HTMLElement | null, ctx: FxContext): void | Promise<void>
  frame(ctx: FxContext, dt: number, t: number): void             // dt：距上次执行秒数；t：时间戳秒
  unmount(): void
}

interface Entry {
  mod: FxModule
  el: HTMLElement | null
  mounted: boolean
  lastRun: number      // 上次执行时间戳（ms）：帧门控用
}

const entries = new Map<string, Entry>()
let rafId = 0
let lastTs = 0

function ensureLoop(): void {
  if (rafId || document.hidden || entries.size === 0) return
  lastTs = 0
  rafId = requestAnimationFrame(loop)
}
function stopLoop(): void {
  if (rafId) { cancelAnimationFrame(rafId); rafId = 0 }
  lastTs = 0
}

function loop(ts: number): void {
  rafId = 0
  const ctx = fxContext()
  const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0
  lastTs = ts
  const t0 = performance.now()
  const minGap = ctx.targetFps ? 1000 / ctx.targetFps : 0
  let active = false
  for (const e of entries.values()) {
    if (!e.mod.enabled(ctx)) continue
    active = true                       // 本帧有模块参与（含仅被帧门控跳过者）
    if (!e.mounted) {                   // 首次启用：懒挂载（可异步，如 three.js 动态 import）
      e.mounted = true
      void e.mod.mount(e.el, ctx)
    }
    if (minGap && ts - e.lastRun < minGap) continue
    e.lastRun = ts
    e.mod.frame(ctx, dt, ts / 1000)
  }
  reportFrame(performance.now() - t0)   // 回报耗时，供质量档自动降级
  // 空闲自停：本帧无任何模块参与（如播放暂停后音域衰减干净）→ 不排下一帧，彻底停表省电。
  // 状态恢复由模块侧显式 `wakeFx()` 唤起（引擎轮询不到「enabled 由假变真」这一边沿）。
  if (active) rafId = requestAnimationFrame(loop)
  else lastTs = 0
}

function onVisibility(): void {
  if (document.hidden) stopLoop()
  else ensureLoop()
}

export function registerFx(mod: FxModule, el: HTMLElement | null = null): void {
  bindFxEngine()
  entries.set(mod.name, { mod, el, mounted: false, lastRun: 0 })
  ensureLoop()
}
export function unregisterFx(name: string): void {
  const e = entries.get(name)
  if (!e) return
  if (e.mounted) e.mod.unmount()
  entries.delete(name)
  if (entries.size === 0) stopLoop()
}
// 显式唤起：模块的 enabled() 由「假」变「真」且该变化不经过 registerFx 时调用（如播放恢复）。
// 引擎空闲自停后必须由此恢复，否则该模块将永不再绘制。
export function wakeFx(): void {
  ensureLoop()
}
// 宿主元素变化（组件挂载/重挂）时更新：已挂载的模块需先卸载再于下一帧重挂
export function setFxElement(name: string, el: HTMLElement | null): void {
  const e = entries.get(name)
  if (!e) return
  if (e.mounted) { e.mod.unmount(); e.mounted = false }
  e.el = el
  ensureLoop()
}

let bound = false
export function bindFxEngine(): void {
  if (bound) return
  bound = true
  document.addEventListener('visibilitychange', onVisibility)
}