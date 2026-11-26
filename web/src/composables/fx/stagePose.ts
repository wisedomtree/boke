// 舞台视角控制器（第47轮，复刻 Mineradio 的拖拽旋转 / 滚轮缩放 / 双击回正 / 单击涟漪）。
// 为什么独立成模块：
//  1) 3D 地形与星河是两个独立 FxModule，却必须共享同一份「世界姿态」——拖拽要同时带动两者；
//  2) 指针事件只能绑一次（否则同一次拖拽会被两个模块各积分一遍，转速翻倍）；
//  3) 视角是「舞台」的属性而不是某个可视化的属性，放在这里语义最准确。
// 数值取自参考项目 10-shell/00-gesture-control.js：每像素 0.0032/0.0034 rad、惯性阻尼 0.90、
// 速度上限 6.2、松手后按 v*dt 继续累计角度；这也是「甩出去还会继续转」的手感来源。

export interface StagePose {
  rotX: number        // 世界俯仰累计弧度（拖拽上下）
  rotY: number        // 世界偏航累计弧度（拖拽左右）
  spinX: number       // 俯仰角速度（惯性）
  spinY: number       // 偏航角速度（惯性）
  zoom: number        // 当前视距倍率（1 = 用户设定视距）
  zoomTarget: number  // 滚轮目标视距倍率（指数逼近，避免离散滚轮跳变）
  dragging: boolean
  recentering: boolean
}

export const stagePose: StagePose = {
  rotX: 0, rotY: 0, spinX: 0, spinY: 0, zoom: 1, zoomTarget: 1, dragging: false, recentering: false,
}

const DRAG_RAD_PER_PX_X = 0.0032
const DRAG_RAD_PER_PX_Y = 0.0034
const SPIN_DAMP = 0.90
const SPIN_MAX = 6.2
const CLICK_PX = 6
const ZOOM_MIN = 0.55
const ZOOM_MAX = 2.1

const clampN = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))

// 涟漪订阅：sonicStage 在（异步）挂载后注册，舞台点击时广播世界坐标。
type RippleFn = (worldX: number, worldZ: number, strength: number) => void
const rippleFns = new Set<RippleFn>()
export function registerStageRipple(fn: RippleFn): () => void {
  rippleFns.add(fn)
  return () => { rippleFns.delete(fn) }
}

// 每帧积分。t 为本帧时间戳（秒）：两个模块同一帧都会调用，用 t 去重保证只积分一次。
let lastTickT = -1
export function tickStagePose(dt: number, t: number): void {
  if (t === lastTickT) return
  lastTickT = t
  const p = stagePose
  if (p.spinX || p.spinY) {
    p.rotX += p.spinX * dt
    p.rotY += p.spinY * dt
  }
  const damp = Math.pow(SPIN_DAMP, Math.max(0, dt) * 60)
  p.spinX *= damp
  p.spinY *= damp
  if (Math.abs(p.spinX) < 0.01) p.spinX = 0
  if (Math.abs(p.spinY) < 0.01) p.spinY = 0
  // 滚轮是离散事件：目标值用指数逼近，观感才是「镜头顺着惯性滑过去」
  p.zoom += (p.zoomTarget - p.zoom) * (1 - Math.exp(-Math.max(0, dt) / 0.18))
  if (p.recentering) {
    const k = 1 - Math.exp(-Math.max(0, dt) / 0.22)
    p.rotX += (0 - p.rotX) * k
    p.rotY += (0 - p.rotY) * k
    p.zoomTarget = 1
    if (Math.abs(p.rotX) < 0.002 && Math.abs(p.rotY) < 0.002 && Math.abs(p.zoom - 1) < 0.004) {
      p.rotX = 0; p.rotY = 0
      p.recentering = false
    }
  }
}

// 舞台卸载时复位：视角是「本次打开」的状态，下次打开弹窗应回到初始机位，
// 否则用户上一次甩出去的旋转 + 放大滚轮会一直保留，像坏了。
export function resetStagePose(): void {
  const p = stagePose
  p.rotX = 0; p.rotY = 0; p.spinX = 0; p.spinY = 0
  p.zoom = 1; p.zoomTarget = 1
  p.dragging = false; p.recentering = false
  lastTickT = -1
}

// 绑定到舞台外壳（.mpl-stage）。返回解绑函数，组件卸载时必须调用。
export function bindStagePose(surface: HTMLElement): () => void {
  let down: { x: number; y: number; t: number; moved: boolean } | null = null
  let lastX = 0
  let lastY = 0
  let lastT = 0

  // UI 命中不参与视角交互：控制条/抽屉/状态条/歌词行（歌词行点击是 seek，不应同时转视角）。
  // 注意不排除整块 .mpl-lyr：歌词外的空白区域仍应可以拖拽转视角。
  const hitUi = (target: EventTarget | null): boolean => {
    const el = target instanceof Element ? target.closest('.mpl-bar,.mpl-queue,.mpl-diy,.mpl-err,.lys-row') : null
    return !!el
  }

  const onDown = (e: PointerEvent): void => {
    if (e.button !== 0 || hitUi(e.target)) return
    down = { x: e.clientX, y: e.clientY, t: performance.now(), moved: false }
    lastX = e.clientX
    lastY = e.clientY
    lastT = performance.now()
    stagePose.dragging = true
    stagePose.recentering = false
    stagePose.spinX = stagePose.spinY = 0
  }

  const onMove = (e: PointerEvent): void => {
    if (!down || !stagePose.dragging) return
    const dx = e.clientX - lastX
    const dy = e.clientY - lastY
    const now = performance.now()
    const dt = Math.max(1 / 120, Math.min(0.08, (now - lastT) / 1000 || 1 / 60))
    const rx = dy * DRAG_RAD_PER_PX_X
    const ry = dx * DRAG_RAD_PER_PX_Y
    stagePose.rotX += rx
    stagePose.rotY += ry
    // 惯性 = 本次位移的瞬时角速度 × 0.46（参考项目同系数）
    stagePose.spinX = clampN(rx / dt * 0.46, -SPIN_MAX, SPIN_MAX)
    stagePose.spinY = clampN(ry / dt * 0.46, -SPIN_MAX, SPIN_MAX)
    lastX = e.clientX; lastY = e.clientY; lastT = now
    if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > CLICK_PX) down.moved = true
  }

  const endDrag = (e: PointerEvent): void => {
    if (!down) return
    stagePose.dragging = false
    // 未移动 = 单击：在点击处投一圈涟漪（参考项目 mouseup 的 pointerRipple）
    if (!down.moved && !hitUi(e.target)) {
      const r = surface.getBoundingClientRect()
      const nx = (e.clientX / Math.max(1, r.width) - 0.5) * 34
      const nz = (0.5 - e.clientY / Math.max(1, r.height)) * 34
      const strength = Math.min(0.25 + (performance.now() - down.t) / 1000 * 2.6, 3)
      for (const fn of rippleFns) fn(nx, nz, strength)
    }
    down = null
  }

  const onWheel = (e: WheelEvent): void => {
    if (hitUi(e.target)) return
    e.preventDefault()
    stagePose.recentering = false
    stagePose.zoomTarget = clampN(stagePose.zoomTarget + e.deltaY * 0.0012, ZOOM_MIN, ZOOM_MAX)
  }

  const onDblClick = (e: MouseEvent): void => {
    if (hitUi(e.target)) return
    stagePose.recentering = true
  }

  surface.addEventListener('pointerdown', onDown, { passive: true })
  surface.addEventListener('pointermove', onMove, { passive: true })
  surface.addEventListener('pointerup', endDrag, { passive: true })
  surface.addEventListener('pointercancel', endDrag, { passive: true })
  surface.addEventListener('wheel', onWheel, { passive: false })
  surface.addEventListener('dblclick', onDblClick)

  return () => {
    surface.removeEventListener('pointerdown', onDown)
    surface.removeEventListener('pointermove', onMove)
    surface.removeEventListener('pointerup', endDrag)
    surface.removeEventListener('pointercancel', endDrag)
    surface.removeEventListener('wheel', onWheel)
    surface.removeEventListener('dblclick', onDblClick)
    stagePose.dragging = false
  }
}
