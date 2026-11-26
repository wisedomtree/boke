// 初始页交互相机（单例工厂，非全局单例——由 BlogHero 持有）。
//
// 为什么独立成模块：同一份相机状态要被两处消费，且必须严格同步——
//   ① canvas 渲染器：binaryEarth 的 camYaw / camPitch / camDist；
//   ② 3D 文字层：CSS perspective + rotateY/rotateX/translateZ。
// 若两处各算一套，拖动时「星球转了、文字没转」会立刻露馅；统一来源才有一体感。
//
// 模型：偏航 yaw / 俯仰 pitch / 距离 dist 三自由度，目标值与当前值分离，
// 逐帧用「帧率无关的指数逼近」收敛（tau 阻尼），指针视差 px/py 也并入同一收敛器。
// 交互语义（与设计文档一致）：左键按住拖动 → 只转视角；ctrl + 滚轮 → 调远近（不推进进入进度）。

export interface HeroCamState {
  yaw: number      // 偏航角（度，±yawMax）
  pitch: number    // 俯仰偏移（度，±pitchMax）
  dist: number     // 距离倍率（distMin~distMax，1=基准）
  px: number       // 视差水平位移（px）
  py: number       // 视差垂直位移（px）
}

export interface HeroCameraOptions {
  yawMax?: number      // 偏航上限（度）
  pitchMax?: number    // 俯仰上限（度）
  distMin?: number     // 最近距离倍率
  distMax?: number     // 最远距离倍率
  tau?: number         // 收敛时间常数（秒），越大越「黏」
  parallax?: number    // 视差最大位移（px）
}

const clamp = (v: number, lo: number, hi: number) => (v < lo ? lo : v > hi ? hi : v)

export function createHeroCamera(opts: HeroCameraOptions = {}) {
  const yawMax = opts.yawMax ?? 25
  const pitchMax = opts.pitchMax ?? 25
  const distMin = opts.distMin ?? 0.72
  const distMax = opts.distMax ?? 1.55
  const tau = opts.tau ?? 0.16
  const parallax = opts.parallax ?? 20

  // 目标值（交互直接改）与当前值（逐帧阻尼逼近）分离
  let tYaw = 0, cYaw = 0
  let tPitch = 0, cPitch = 0
  let tDist = 1, cDist = 1
  let tPx = 0, cPx = 0
  let tPy = 0, cPy = 0

  let dragging = false
  let lastX = 0, lastY = 0
  let dragGain = 1

  return {
    /** 当前相机状态（已含视差换算为 px） */
    state(): HeroCamState {
      return { yaw: cYaw, pitch: cPitch, dist: cDist, px: cPx * parallax, py: cPy * parallax }
    },
    get dragging(): boolean {
      return dragging
    },
    /** 指针视差：入参为归一化偏移（-0.5 ~ 0.5） */
    setParallax(nx: number, ny: number): void {
      tPx = clamp(nx, -0.5, 0.5)
      tPy = clamp(ny, -0.5, 0.5)
    },
    /** 左键按下：开始拖动视角；gain 来自 ui.fx.heroDrag（0=禁用拖动） */
    beginDrag(x: number, y: number, gain = 1): void {
      dragging = true
      lastX = x
      lastY = y
      dragGain = gain
    },
    /** 拖动中：位移映射为偏航/俯仰目标（「抓住场景拖」的手感） */
    moveDrag(x: number, y: number): void {
      if (!dragging) return
      const dx = x - lastX
      const dy = y - lastY
      lastX = x
      lastY = y
      // 向右拖 → 场景向右转（yaw+）；向上拖 → 相机降低更仰视（pitch−），符合「抓住球面拖动」的直觉
      tYaw = clamp(tYaw + dx * 0.14 * dragGain, -yawMax, yawMax)
      tPitch = clamp(tPitch + dy * 0.14 * dragGain, -pitchMax, pitchMax)
    },
    endDrag(): void {
      dragging = false
    },
    /** ctrl + 滚轮：调远近（dy<0 滚上 → 拉近） */
    zoomBy(dy: number, gain = 1): void {
      tDist = clamp(tDist * (1 + dy * 0.0012 * gain), distMin, distMax)
    },
    /** 逐帧阻尼逼近（dt 秒） */
    update(dt: number): void {
      const k = 1 - Math.exp(-dt / tau)
      cYaw += (tYaw - cYaw) * k
      cPitch += (tPitch - cPitch) * k
      cDist += (tDist - cDist) * k
      cPx += (tPx - cPx) * k
      cPy += (tPy - cPy) * k
    },
    /** 复位到基准视角（初始页重新挂载 / 二次进入时调用，避免沿用上轮残留视角） */
    reset(): void {
      tYaw = tPitch = cYaw = cPitch = 0
      tDist = cDist = 1
      tPx = cPx = tPy = cPy = 0
      dragging = false
    },
  }
}

export type HeroCamera = ReturnType<typeof createHeroCamera>