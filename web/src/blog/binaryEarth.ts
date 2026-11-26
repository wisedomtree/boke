// 01 二进制·数字星球渲染器
// 供浅色初始页（BlogHero）与个性化「初始页静态缩略卡」共用：
//   hero≈0 → 缓慢自转的 01 星球（带大陆轮廓 + 明暗景深 + 大气辉光）
//   hero→1 → 解体抛洒 → 聚拢成螺旋银河（中心亮核 + 旋臂），体现「从小到大的宇宙感」

export type Palette = 'light' | 'dark'

export interface BinaryEarthPart {
  lon: number            // 星球方位角（弧度）
  lat: number            // 星球纬度（弧度）
  land: boolean          // 是否大陆
  keep: boolean          // 星球阶段是否保留该粒子（洋面稀疏化，凸显大陆轮廓；银河阶段全员保留）
  gx: number             // 银河旋臂基准方向单位分量
  gy: number
  gr: number             // 银河半径占比 0..1（0=中心亮核）
  arm: number            // 旋臂编号
  gz: number             // 相对银河盘面的上下偏移 -1..1（体现星系体积/厚度，0=盘面）
  d: string              // '0' | '1'
  s: number              // 基础字号
  ph: number             // 相位（预留，不再用于闪烁）
  mag: number            // 亮度方差
}

const ARMS = 3
const TWIST = 5.0
const FIELD = 0.10   // T24b 银河臂间散星占比：非核粒子中 10% 不归属旋臂，随机散布于盘面（第19轮：占比下调，让摆臂粒子更多）
const GALAXY_SPIN = 0.04   // 银河整体自转基准角速度（rad/s）≈ 157s/圈；由 DrawOpts.galaxyRot 按倍率放大

// 相机俯仰角：T24 起改为低角度斜视（仰角约 22°，参考经典「时空弯曲膜」构图）——
// 引力场膜向地平线收敛、星球悬浮于膜面上方、漏斗井位于星球正下方。
// 相机定义在 drawBinaryEarth 内部（st/ct = sin/cos 仰角），星球/月球/引力场膜统一经同一真实透视投影管线。

// 近似大陆轮廓（经纬椭圆块，equirectangular）：[中心lon, 中心lat, 半径lon, 半径lat]
const CONTINENTS: [number, number, number, number][] = [
  [-100, 45, 52, 20],   // 北美
  [-42, 70, 16, 8],     // 格陵兰
  [-60, -14, 15, 26],   // 南美
  [16, 50, 20, 11],     // 欧洲
  [20, 4, 28, 30],      // 非洲
  [88, 46, 58, 28],     // 亚洲
  [80, 16, 30, 22],     // 东南亚
  [135, -24, 20, 11],   // 澳大利亚
  [10, 60, 6, 4],       // 冰岛
]

function isLand(lonDeg: number, latDeg: number): boolean {
  for (const [cx, cy, rx, ry] of CONTINENTS) {
    let dl = lonDeg - cx
    if (dl > 180) dl -= 360
    if (dl < -180) dl += 360
    const a = (dl / rx) * (dl / rx) + ((latDeg - cy) / ry) * ((latDeg - cy) / ry)
    if (a <= 1) return true
  }
  return false
}

function smoothstep(a: number, b: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - a) / (b - a)))
  return t * t * (3 - 2 * t)
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t
}

function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '')
  const v = h.length === 3 ? h.split('').map((c) => c + c).join('') : h
  return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16)]
}
function rgbToHex(r: number, g: number, b: number): string {
  const p = (n: number) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, '0')
  return '#' + p(r) + p(g) + p(b)
}
function mixColor(a: string, b: string, t = 0.5): string {
  const ra = hexToRgb(a), rb = hexToRgb(b)
  return rgbToHex(ra[0] + (rb[0] - ra[0]) * t, ra[1] + (rb[1] - ra[1]) * t, ra[2] + (rb[2] - ra[2]) * t)
}
function rgba(hex: string, a: number): string {
  const [r, g, b] = hexToRgb(hex)
  return `rgba(${r},${g},${b},${a.toFixed(3)})`
}

// 构建粒子集合：记录每个粒子在星球（经纬球面 + 大陆标记）与银河（旋臂坐标）两套形态下的位置
export function buildBinaryEarth(width: number, height: number, count: number): BinaryEarthPart[] {
  const golden = Math.PI * (3 - Math.sqrt(5))
  const bulgeCount = Math.round(count * 0.10)   // 第19轮需求①：亮核占比 15%→10%——中心不再密集成团
  const parts: BinaryEarthPart[] = []
  const bulgePts: number[] = []                 // 亮核已放置粒子的单位坐标（扁平 x,y），用于最小间距互检
  for (let i = 0; i < count; i++) {
    // 斐波那契球：在球面上均匀分布
    const y = 1 - (i / (count - 1)) * 2
    const rad = Math.sqrt(Math.max(0, 1 - y * y))
    const theta = golden * i
    const x = Math.cos(theta) * rad
    const z = Math.sin(theta) * rad
    const lon = Math.atan2(z, x)
    const lat = Math.asin(y)
    const lonDeg = (lon * 180) / Math.PI
    const latDeg = (lat * 180) / Math.PI

    // 银河分布：中心亮核 + 螺旋旋臂。
    // 亮核粒子按「最小间距」拒绝采样：在计入旋臂扭转与盘面压扁的最终单位坐标上互检距离，
    // 每轮保留离已放置粒子最远的候选，保证中心区域每个 01 之间至少相距 minD，不再成团重叠；
    // 亮核径向铺展至 0.23，旋臂自 0.27 起，臂间保留空隙与角向抖动
    const isBulge = i < bulgeCount
    const arm = i % ARMS
    let gr: number
    let baseAngle: number
    if (isBulge) {
      const minD = 0.032             // 最小间距加大（0.025→0.032）：亮核更疏朗、蓬松不成团
      let bestR = 0, bestA = 0, bestD = -1
      for (let tries = 0; tries < 40; tries++) {
        // 第19轮需求①：亮核铺展 0.23→0.30、径向分布指数 1.5→1.15——
        // 质量从「中心堆积」改为「松散核球」，与旋臂衔接更柔和
        const r = Math.pow(Math.random(), 1.15) * 0.30
        const a = Math.random() * Math.PI * 2
        const ux = Math.cos(a + r * TWIST) * r
        const uy = Math.sin(a + r * TWIST) * r * 0.72   // 与绘制一致：盘面纵向压扁（T28 0.78→0.72 更扁）
        let near = Infinity
        for (let k = 0; k < bulgePts.length; k += 2) {
          const dx = ux - bulgePts[k]
          const dy = uy - bulgePts[k + 1]
          const d2 = dx * dx + dy * dy
          if (d2 < near) near = d2
        }
        if (near >= minD * minD) { bestR = r; bestA = a; break }
        if (near > bestD) { bestD = near; bestR = r; bestA = a }
      }
      gr = bestR
      baseAngle = bestA
      bulgePts.push(Math.cos(baseAngle + gr * TWIST) * gr, Math.sin(baseAngle + gr * TWIST) * gr * 0.72)
    } else if (Math.random() < FIELD) {
      // T24b 臂间散星：随机散布于整个盘面的零散 01 —— 真实星系并非只有旋臂发光，
      // 臂间散布更暗更稀疏的恒星，可让旋臂结构更真实可辨
      gr = 0.16 + Math.random() * 0.84
      baseAngle = Math.random() * Math.PI * 2
    } else {
      // T24b/第19轮需求①：摆臂更散更蓬松——角向抖动加大（0.52→0.62）+ 径向抖动 ±0.06，
      // 且径向分布略微外扩（pow 0.85），越靠外缘越弥散（真实旋臂外端发散、边界模糊）
      const armSpread = 0.62
      gr = 0.27 + Math.pow(Math.random(), 0.85) * 0.73 + (Math.random() - 0.5) * 0.12
      if (gr < 0.24) gr = 0.24 + Math.random() * 0.06
      if (gr > 1) gr = 1
      baseAngle = arm * ((2 * Math.PI) / ARMS) + (Math.random() * 2 - 1) * armSpread * (0.45 + gr * 0.75)
    }

    // 洋面粒子按概率稀疏化（约保留 38%），大陆粒子全保留 → 大陆轮廓在星球阶段更清晰
    const keep = isLand(lonDeg, latDeg) ? true : Math.random() < 0.38

    parts.push({
      lon,
      lat,
      land: isLand(lonDeg, latDeg),
      keep,
      gx: Math.cos(baseAngle),
      gy: Math.sin(baseAngle),
      gr,
      arm,
      gz: Math.random() * 2 - 1,
      d: Math.random() < 0.5 ? '0' : '1',
      s: 7 + Math.random() * 9,
      ph: Math.random() * Math.PI * 2,
      mag: 0.6 + Math.random() * 0.9,
    })
  }
  return parts
}

// 构建月球粒子集合：小一号的 01 球面，也由 0/1 组成，随地球共同呈现。
// 第9轮需求：非均匀布局 —— 0/1 随机分布、字号大方差（12~24px），疏密错落而非均匀棋盘；
// ph 记录每个粒子的闪烁相位 → 绘制时部分粒子呈白色闪动（与地球的白色高光同语言）。
export function buildMoon(count: number): BinaryEarthPart[] {
  const golden = Math.PI * (3 - Math.sqrt(5))
  const parts: BinaryEarthPart[] = []
  for (let i = 0; i < count; i++) {
    const y = 1 - (i / (count - 1)) * 2
    const rad = Math.sqrt(Math.max(0, 1 - y * y))
    const theta = golden * i
    const x = Math.cos(theta) * rad
    const z = Math.sin(theta) * rad
    parts.push({
      lon: Math.atan2(z, x),
      lat: Math.asin(y),
      land: false,
      keep: true,
      gx: 0, gy: 0, gr: 0, arm: 0, gz: 0,
      d: Math.random() < 0.5 ? '1' : '0',
      s: 12 + Math.random() * 12,   // 大方差字号 → 月面疏密错落、更紧凑饱满
      ph: Math.random(),            // 闪动相位 0..1（绘制时换算弧度）
      mag: 0.7 + Math.random() * 0.9, // 亮度方差加大 → 月面明暗错落有致
    })
  }
  return parts
}

// 主题色板：星球洋面/大陆与银河亮核/旋臂的主次色
function paletteColors(palette: Palette, accent: string, accent2: string) {
  if (palette === 'dark') {
    return {
      ocean: '#3A4A76',
      land: mixColor(accent, '#ffffff', 0.36),
      landDeep: accent,
      core: accent2,
      arm: mixColor(accent, '#ffffff', 0.55),
      glow: accent,
    }
  }
  return {
    ocean: '#A9C4E6',
    land: mixColor(accent, '#ffffff', 0.44),
    landDeep: accent,
    core: accent,
    arm: accent2,
    glow: accent,
  }
}

export interface DrawOpts {
  time?: number        // 秒；用于旋转与闪烁
  centerX?: number     // 默认 w*0.54
  centerY?: number     // 默认 h*0.48
  radius?: number      // 星球基础半径；默认 min(w,h)*0.30
  moon?: boolean       // 是否绘制绕地球旋转的月球（仅星球阶段）
  moonParts?: BinaryEarthPart[]   // 月球粒子（由 0/1 组成的小星球）；缺省则绘制传统色块月球
  debug?: boolean      // 建模调试：显示世界坐标轴 + 引力场膜线框 + 透视辅助线（默认 false，最终效果隐藏）
  zoom?: number        // 整体等比缩放（等效相机拉远/拉近）；地球、月球、引力场、01 文字与坐标系同步缩放，默认 1
  beat?: number        // 【已弃用，保留兼容】历史音乐律动入参；初始页自 T39 起不再消费音乐，调用方恒传 0
  gridFade?: number    // 引力场淡出系数 1=完整（默认）→0=完全隐藏；供 Hero 退场编排「引力场先消失」使用
  galaxyBurst?: number // 银河炸开系数 0=聚拢成型 →1=粒子沿半径向外炸开并消隐；退场二阶段「短暂炸开」用
  galaxyRot?: number   // 银河整体自转倍率（1=基准 ≈157s/圈）；初始页退场取 ~20 → 约 8s/圈，让旋臂旋转肉眼可辨

  // ===== T39 初始页 3D 交互（默认全部保持旧行为：yaw/pitch=0、dist=1 与旧实现逐位等价）=====
  camYaw?: number      // 相机偏航角（度，建议 ±25）：绕 Y 轴旋转世界（星球/月球/引力场同步），银河为屏幕空间绘制不受影响
  camPitch?: number    // 相机俯仰偏移（度，建议 ±25）：叠加在基准仰角 22° 之上（正=相机升高更俯视）
  camDist?: number     // 相机距离倍率（0.7~1.6）：>1 拉远、<1 拉近（等效 dolly，内部映射为整体等比缩放）
  fieldShape?: 'circle' | 'square'  // 引力场形状：'square'=旧方形网格（默认）、'circle'=同心环 + 辐射线
  fieldEdgeFade?: boolean           // 引力场边缘渐隐：半径 0.75Rg 起 alpha 递减到 0（默认 false=旧行为）
  // ===== T39 01 自生律动（与音乐无关；0=完全静止，默认 0 保持旧观感）=====
  heroPulse?: number   // 律动强度 0~2：整体呼吸 + 沿经度流光 + 高亮粒子快闪 三重叠加
  pulseSimple?: boolean // 低质量档：只保留整体呼吸，省去逐粒子三角函数（流光/闪烁）开销
}

// 在逻辑坐标系绘制（调用方需已 setTransform(dpr...) 并 clearRect）。hero∈[0,1]：
//   0.00~0.30 缓慢自转的 01 星球（带大陆轮廓、近大远小景深、大气辉光）
//   0.30~0.72 解体抛洒（粒子向外散开再回旋）
//   0.72~1.00 聚拢成螺旋银河（中心亮核 + 旋臂，整体放大体现从小到大）
export function drawBinaryEarth(
  ctx: CanvasRenderingContext2D,
  parts: BinaryEarthPart[],
  w: number,
  h: number,
  hero: number,
  accent: string,
  accent2: string,
  palette: Palette,
  opts: DrawOpts = {},
): void {
  if (!parts.length || !w || !h) return
  const t = opts.time ?? Date.now() * 0.001
  const cx = opts.centerX ?? w * 0.54
  const cy = opts.centerY ?? h * 0.48
  const baseR = opts.radius ?? Math.min(w, h) * 0.30
  const p = Math.max(0, Math.min(1, hero))
  const col = paletteColors(palette, accent, accent2)
  const drawMoon = !!opts.moon
  const debug = !!opts.debug
  const pulse = Math.max(0, Math.min(2, opts.heroPulse ?? 0))   // T39 01 自生律动强度
  const pulseSimple = opts.pulseSimple === true                 // 低质量档：仅整体呼吸

  // 第22轮·需求②：整体「拉远」等比缩放（等效相机后移）——
  // 地球、月球、引力场膜、01 文字与坐标系统一缩放至 zoom，维持比例一致；
  // 仅作用于绘制（交互/命中不变）。默认 1（缩略卡等不传时保持原尺寸）。
  // T39：camDist 复用同一路径实现 dolly —— 距离越远整体越小（zoom 与 camDist 互为倒数），
  // 避免另建一套投影缩放导致「星球缩了、引力场没缩」的比例错位。
  const camDist = Math.max(0.5, Math.min(2, opts.camDist ?? 1))
  const zoom = (opts.zoom ?? 1) / camDist
  ctx.save()
  ctx.translate(cx, cy)
  ctx.scale(zoom, zoom)
  ctx.translate(-cx, -cy)

  // ============ 统一三维场景模型（第22轮建模） ============
  // 世界坐标系（右手）：X 右、Y 上、Z 向观察者。地球中心在原点。
  // 相机：位于北纬 45° 方向俯视（Y 上、Z 前），即 C=(0, sin45·d, cos45·d)，注视原点。
  //   视线 F=(0,−sin45,−cos45)，右 R=(1,0,0)，上 U=(0,cos45,−sin45)。
  // 真实透视投影：相机坐标 (xc, yc, zc)，屏幕 = (xc/zc, yc/zc)·d（近大远小随深度）。
  // 星球、月球、引力场膜全部经同一管线投影 → 三者坐标系统一、透视一致。
  // 深度 zc = d − sin45·y − cos45·z；zc 越小越近观察者（排序远→近）。
  // 渐进：0=星球 1=银河
  // T27 需求③：过渡放慢——窗口 0.30~0.74 → 0.34~0.94（行程占比 44%→60%，末段收尾更缓），
  // 0/1 粒子的位置插值/字号/抛洒全部随 progress 驱动，整体跳动感随之降低
  const progress = smoothstep(0.34, 0.94, p)
  // 星球自转速度随进度略放缓
  const rot = t * (0.16 - progress * 0.06)
  // 整体从小到大：越接近银河，整体越大（T27 需求③：0.28→0.16，尺寸/字号增速放缓）
  const grow = 1 + progress * 0.16
  const R = baseR * (0.9 + p * 0.18) * grow
  const galR = Math.min(w, h) * 0.58 * grow
  // 解体抛洒强度：在过渡中点达到最大（T27 需求③：0.30→0.16，粒子乱窜幅度近半）
  const burst = Math.sin(progress * Math.PI)
  const burstMag = R * 0.16

  // T24 低角度斜视相机（仰角 22°，参考「时空弯曲膜」经典构图）：
  // 膜面大幅向地平线收敛、星球悬浮于膜面上方、漏斗井清晰可见。
  // T39：叠加用户可控的俯仰偏移（camPitch，向上拖 → 更俯视）与偏航（camYaw，绕 Y 轴旋转世界）；
  // yaw=pitch=0 时 st/ct/cyaw/syaw 退化为旧值 → 投影结果与旧实现逐位一致（缩略卡/旧调用方零变化）。
  // 距离倍率 camDist 已在上方经 zoom 生效，故此处 camD 不再乘 camDist（否则双重缩放）。
  const camYaw = ((opts.camYaw ?? 0) * Math.PI) / 180
  const camPitch = ((opts.camPitch ?? 0) * Math.PI) / 180
  const el = (22 * Math.PI) / 180 + camPitch
  const st = Math.sin(el)            // sin 仰角
  const ct = Math.cos(el)            // cos 仰角
  const cyaw = Math.cos(camYaw)      // 偏航余弦
  const syaw = Math.sin(camYaw)      // 偏航正弦
  const camD = 6.2 * R               // 相机到球心距离（单位 R）；低角度需更远以免膜近缘越过相机
  const depthFar = camD + 3.4 * R
  const depthNear = camD - 3.4 * R
  const toScreen = (x: number, y: number, z: number) => {
    const x1 = x * cyaw + z * syaw                // 世界绕 Y 轴反向旋转（等效相机绕场景转）
    const z1 = -x * syaw + z * cyaw
    const xc = x1                                 // 右向分量
    const yc = ct * y - st * z1                   // 屏幕向上分量（相机上方向）
    const zc = camD - st * y - ct * z1            // 深度（正=前方，越小越近）
    const s = camD / zc                           // 透视放大比（近大远小）
    return { x: cx + xc * s, y: cy - yc * s, z: zc, s }
  }
  // 深度雾 front：0=远 1=近（用于颜色/亮度/排序判断）
  const depthFront = (zc: number) => 1 - (zc - depthNear) / (depthFar - depthNear)

  // —— 大气辉光（星球阶段）——（第19轮需求②：银河核心光晕已删除，星系本体即发光）
  ctx.save()
  ctx.globalCompositeOperation = 'lighter'
  const atmosphere = 1 - progress
  if (atmosphere > 0.001) {
    const ag = ctx.createRadialGradient(cx, cy, R * 0.5, cx, cy, R * 1.55)
    ag.addColorStop(0, rgba(col.glow, 0.22 * atmosphere))
    ag.addColorStop(0.62, rgba(col.glow, 0.06 * atmosphere))
    ag.addColorStop(1, rgba(col.glow, 0))
    ctx.fillStyle = ag
    ctx.beginPath()
    ctx.arc(cx, cy, R * 1.55, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.restore()

  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'

  // 先按景深排序（背面先画、正面后画），过渡/银河阶段沿用同一顺序保证连贯。
  // 世界坐标 = 绕 Y 轴自转后的球面点 ×R；深度 = 统一透视投影的 zc（越小越近）。
  const order = parts
    .map((part, i) => {
      const c = Math.cos(part.lat)
      const y0 = Math.sin(part.lat)
      const xr = c * Math.cos(part.lon + rot)         // 绕 Y 自转：经度累加 rot
      const zr = c * Math.sin(part.lon + rot)
      const pr = toScreen(xr * R, y0 * R, zr * R)
      return { part, i, xr, y0, zr, z: pr.z, sx: pr.x, sy: pr.y, s: pr.s }
    })
    .sort((a, b) => b.z - a.z)                        // 远(zc 大)先画

  // 预计算每个粒子的绘制参数，便于按「背面 → 月球 → 正面」三段绘制实现月球遮挡
  const glyphs: { z: number; px: number; py: number; color: string; alpha: number; font: string; ch: string }[] = []
  for (const o of order) {
    const part = o.part
    // 星球阶段：洋面粒子稀疏化（保留 ~38%），大陆粒子全保留 → 大陆轮廓更清晰；银河阶段全员保留
    // （第19轮需求②：银河阶段不再减密——疏朗感由分布本身保证，摆臂粒子不再被丢弃）
    if (progress < 0.5 && !part.keep) continue
    const front = Math.max(0, Math.min(1, depthFront(o.z)))   // 0(远)..1(近)，透视深度雾
    const scale = o.s                                          // T24 修复：pr.s 已是透视放大比 camD/zc（球心≈1），
                                                               // 旧式再除 camD 使字号坍缩到 3px → 球体退化成「点」而非 0/1
    // 星球屏面坐标：由统一透视投影得出（含真实近大远小）
    const psx = o.sx
    const psy = o.sy
    // 银河屏面坐标（轻微扁平化 + 缓慢整体旋转 + 盘面厚度偏移，体现星系体积）
    const baseAngle = Math.atan2(part.gy, part.gx)
    const gtheta = baseAngle + part.gr * TWIST + t * GALAXY_SPIN * (opts.galaxyRot ?? 1)
    const grr = part.gr * galR
    const gDepth = 0.5 + 0.5 * part.gz             // 0(盘面下/远)..1(盘面上/近)
    const gsx = cx + Math.cos(gtheta) * grr
    const gsy = cy + Math.sin(gtheta) * grr * 0.78 + (gDepth - 0.5) * galR * 0.10
    const coreMix = 1 - part.gr                    // 越靠中心越亮

    // 解体抛洒：以星球中心径向散开
    let px = psx
    let py = psy
    if (burst > 0.001) {
      const bxr = R ? (psx - cx) / R : 0
      const byr = R ? (psy - cy) / R : 0
      px += bxr * burst * burstMag
      py += byr * burst * burstMag
    }
    // 过渡到银河位置
    px = lerp(px, gsx, progress)
    py = lerp(py, gsy, progress)

    // 银河炸开（退场二阶段「短暂炸开」）：粒子沿「中心→粒子」方向向外抛射并同步消隐
    const gb = Math.max(0, Math.min(1, opts.galaxyBurst ?? 0))
    if (gb > 0) {
      const dx = px - cx, dy = py - cy
      const d = Math.hypot(dx, dy) || 1
      const thrust = gb * galR * (0.35 + 0.4 * part.gr)   // 外圈粒子抛得更远
      px += (dx / d) * thrust
      py += (dy / d) * thrust
    }

    // —— 星球用色（大陆强调色 / 洋面柔和蓝），银河用色（亮核/旋臂）——
    // 需求：银河中要有白色的 0/1——按粒子相位抽样约 28% 的「亮星」在银河阶段呈现纯白，
    // 与旋臂品牌色交织，避免银河整片同色的单调感
    const whiteStar = Math.sin(part.ph * Math.PI * 2) > 0.56
    const planetCol = part.land ? mixColor(col.landDeep, '#ffffff', 0.08) : col.ocean
    const galaxyCol = whiteStar ? '#FFFFFF' : (coreMix > 0.5 ? col.core : col.arm)

    // 两态取色随进度混合
    const r1 = hexToRgb(planetCol), g1 = hexToRgb(galaxyCol)
    const color = rgbToHex(
      r1[0] + (g1[0] - r1[0]) * progress,
      r1[1] + (g1[1] - r1[1]) * progress,
      r1[2] + (g1[2] - r1[2]) * progress,
    )

    // —— 亮度：星球景深 alpha + 银河中心 alpha，随进度融合；无时间闪烁，静态 mag 方差 ——
    const a1 = (0.30 + 0.70 * front) * (1 - progress * 0.62) * (part.land ? 1.06 : 0.84)
    // 银河：中心越亮 + 盘面上层（gDepth 大）越亮，形成星系体积/厚度
    const a2 = (0.26 + coreMix * 0.52) * progress * (0.62 + 0.38 * gDepth)
    // 银河亮度分层（第18轮需求②）：按 mag 拉开三档亮度差（约 1.25 / 0.85 / 0.55），
    // 与字号/粗细同源 → 亮星大而粗、暗星小而细，0/1 呈现明显层次
    const tier = part.mag > 0.92 ? 1.25 : part.mag > 0.78 ? 0.85 : 0.55
    // —— T39 01 自生律动（与音乐无关，heroPulse 控制）——
    // 三重叠加：① 整体呼吸（慢速、每粒子微差相位）② 沿经度传播的流光带 ③ 高亮粒子快闪。
    // pulseSimple（低质量档）只保留①，省去逐粒子三角函数；heroPulse=0 时全部退化为 1（旧观感）。
    let pulseA = 1
    let pulseS = 1
    if (pulse > 0.001) {
      const breath = Math.sin(t * 1.5 + part.ph * 0.4)
      pulseA = 1 + 0.07 * pulse * breath
      pulseS = 1 + 0.05 * pulse * breath
      if (!pulseSimple) {
        pulseA *= 1 + 0.05 * pulse * Math.sin(t * 0.85 - part.lon * 2.2)
        if (part.mag > 0.92) pulseA *= 1 + 0.12 * pulse * Math.max(0, Math.sin(t * 3.0 + part.ph * 6.28))
      }
    }
    const alpha = Math.min(1, (a1 + a2) * part.mag * lerp(1, tier, progress) * pulseA)
    // 第18轮需求②a：炸开阶段粒子保持可见（仅向外抛射位移），不再按 gb 淡到 0——
    // 否则画布虽在、粒子已空，叠加近白底仍表现为「白屏」

    // —— 字号：星球近大远小 + 大陆略密略大；银河核心更大 + 盘面上层略大（体积感） ——
    // T28 需求③：银河阶段基础 0.72→0.76、远端衰减 0.40→0.30（缩小更少，01 更清楚）
    // 第5轮需求：整体字号 ×1.2 加大（配合加粗，星球表面 01 更醒目）
    const sz = Math.max(
      4,
      part.s * scale * (part.land ? 1.3 : 1)
        * (0.76 + coreMix * 0.9 * progress + front * 0.28)
        * (1 + (gDepth - 0.5) * 0.22 * progress)
        * (1 - progress * (0.30 - coreMix * 0.10))
        // 银河字号分层（第18轮需求②）：亮星放大、暗星收小（×0.82~1.14 随 mag）
        * lerp(1, 0.82 + 0.36 * part.mag, progress)
        // 第19轮需求①：银河阶段 0/1 整体缩小（星球 → 0.70），更精致
        * lerp(1, 0.70, progress)
        * 1.2
        * pulseS,   // T39：字号随律动 ±5% 呼吸
    )

    glyphs.push({
      z: o.z,
      px, py, color, alpha,
      // 粗细分层（第18轮需求②）：800/600/400 三档笔画，与亮度/字号同档 → 层次感
      font: `${part.mag > 0.92 ? 800 : part.mag > 0.78 ? 600 : 400} ${sz | 0}px ui-monospace, "SF Mono", Menlo, Consolas, monospace`,
      ch: part.d,
    })
  }

  // —— 月球：由 0/1 组成的小星球，沿贴住引力场膜的水平轨道面（y=−Yg+mr，月底触膜）绕行；
  //     轨道经统一透视投影 → 低角度下呈纵深椭圆，月球绕行时真实近大远小；
  //     绕到地球前方时被地球正面粒子遮挡的关系由 frontMix 决定 ——
  const moonParts = opts.moonParts || []
  let moon = null as null | { wm: number; wy: number; wx: number; wz: number; front: boolean; frontMix: number; alpha: number }
  if (drawMoon && moonParts.length) {
    const moonA = 1 - smoothstep(0.20, 0.36, p)   // 1=完整可见 → 0=消失
    if (moonA > 0.01) {
      const mr = R * 0.35                          // 月半径 = 地球半径 × 35%（用户反馈月球 01 曾偏小）
      const dist = R * 1.9 + mr                   // 轨道半径（球心距）
      const mAngle = t * 0.30 + rot * 0.5         // 公转：慢速（约 20s/圈）
      // T24 参考「时空弯曲膜」构图：月球轨道面贴住膜平面（球底恰触膜），
      // 两星球都「坐」在网格膜上、各自压出漏斗井 → 引力场与星球配合符合现实观感
      const Yg = 1.05 * R                         // 膜平面高度（球心下方，恰与地球底相切）
      const wy = -Yg + mr                         // 月球球心高度（月底触膜）
      // 月球球心世界坐标（水平轨道面）→ 统一透视投影
      const Mx = Math.cos(mAngle) * dist
      const Mz = Math.sin(mAngle) * dist
      const frontMix = smoothstep(-0.18, 0.18, Math.sin(mAngle))
      moon = { wm: mr, wy, wx: Mx, wz: Mz, front: frontMix >= 0.5, frontMix,
               alpha: moonA * lerp(0.62, 1, frontMix) }

      // 引力场时空网格膜（双漏斗井建模：竖直下陷 + 水平收腰）：
      // 网格加密 rows×cols + 每格细分 sub 采样 → 线条平滑。
      // 第5轮需求：去掉一切动态渐变（原逐段色桶、透明度呼吸、曲率二次描边全部移除），
      // 改为「单一颜色 + 恒定透明度 + 统一加粗线宽」的静态网格，观感更硬朗、更像物理网格。
      {
        const Rg = 4.6 * R                      // T24b 膜覆盖半径收窄（原 6.5R 的远缘全部压进地平线，透视上叠成一片密线）
        const fieldShape = opts.fieldShape ?? 'square'   // T39：默认方形（旧行为）；'circle' 用同心环 + 辐射线
        const edgeFade = opts.fieldEdgeFade === true     // T39：边缘渐隐（半径 0.75Rg 起 alpha 递减到 0）
        // 井形变（洛伦兹平滑核 1/(1+(d/σ)²)）：k=井深，s=井宽，p=收拢强度
        // T24：低角度下井深即「膜面隆起/下陷」的纵向视觉落差，加深漏斗使井壁清晰可见
        const kE = 1.6 * R, sE = 0.95 * R, pE = 0.38
        const kM = 1.4 * mr, sM = 1.9 * mr, pM = 0.30
        // T24b 径向形变由「固定距离平移」改为「按比例收拢半径」（de → de·(1−pull)）：
        // 固定平移会把井心两侧的网格点拉越井心、相邻网格线互相交叉造成「线重叠」；
        // 比例收拢保持方向与次序不变（pull≤0.85 恒不越过井心），从根源消除交叉，井口呈自然收腰。
        const warpW = (x: number, z: number) => {
          const de = Math.hypot(x, z)
          const fe = de > 1e-6 ? 1 / (1 + (de / sE) * (de / sE)) : 1
          const dm = Math.hypot(x - Mx, z - Mz)
          const fm = dm > 1e-6 ? 1 / (1 + (dm / sM) * (dm / sM)) : 1
          const pullE = Math.min(0.85, pE * fe)
          const pullM = Math.min(0.85, pM * fm)
          const wx = x * (1 - pullE) - (x - Mx) * pullM
          const wz = z * (1 - pullE) - (z - Mz) * pullM
          const wy = -Yg - (kE * fe + kM * fm)
          // 第9轮需求③：输出该点「弯曲强度」= 两井核的形变量（0=平坦 .. 1=井心），
          // 供描边分级亮度使用：弯曲处高亮，平坦处压暗
          return { x: wx, y: wy, z: wz, w: Math.min(1, fe + fm) }
        }
        // 采样：世界坐标 (x,−Yg,z) + 井形变 → 统一透视投影。
        // T39 额外输出「径向占比 d」（circle = r/Rg；square = max(|x|,|z|)/Rg），供边缘渐隐分档；
        // df = 透视深度（远缘剔除用）。两形状共用同一采样口径 → 井形变/渐隐表现一致。
        const sample = (x: number, z: number) => {
          const w = warpW(x, z)
          const pr = toScreen(w.x, w.y, w.z)
          const df = Math.max(0, Math.min(1, depthFront(pr.z)))
          const d = fieldShape === 'circle'
            ? Math.min(1, Math.hypot(x, z) / Rg)
            : Math.min(1, Math.max(Math.abs(x), Math.abs(z)) / Rg)
          return { x: pr.x, y: pr.y, df, w: w.w, d }
        }
        // 第13轮需求：亮度分级回归——平坦处 0.75，弯曲处最高 1.0，按 w 线性插值
        // （与线宽分级并行：弯曲处「更粗 + 更亮」，双 cue 叠加更直观）
        const deep = palette === 'dark' ? '#CFE4FF' : '#22345C'
        const gridColor = mixColor(col.glow, deep, 0.55)
        const BUCKETS = 5
        // 边缘渐隐分档：档数越多过渡越连续。3 档时方形场的等 d 线是直线，档与档之间会出现肉眼可见的硬台阶，
        // 且末档仍保留 alpha≈0.16 → 场在 Rg 边界「戛然而止」，故提为 8 档并让末档真正归零。
        const FADE_BANDS = 8
        // 档位亮度：0 档 = 1（满亮；「关闭渐隐」时 fade 恒为 1 → 全部落 0 档，与旧行为逐位一致），末档 = 0（完全隐没）
        const bandFade = Array.from({ length: FADE_BANDS }, (_, i) => 1 - i / (FADE_BANDS - 1))
        const paths = Array.from({ length: BUCKETS * FADE_BANDS }, () => new Path2D())
        const bucketWidth = (w: number) => 1.8 + w * 2.4            // 1.8px → 4.2px（弯曲落差 2.4）
        const bucketAlpha = (w: number) => 0.75 + w * 0.25          // 0.75 → 1.0 线性插值
        // 把段渐隐系数 fade(0..1) 归入 8 档之一（关闭径向渐隐时 fade 恒为 1 → 恒落 0 档 → 该段行为与旧版一致）
        const fadeOf = (d: number) => (edgeFade ? 1 - smoothstep(0.75, 1, d) : 1)
        const bandOf = (f: number) => Math.min(FADE_BANDS - 1, Math.max(0, Math.floor((1 - f) * FADE_BANDS)))
        // 地平线（远缘）渐隐：按透视深度 df 平滑淡出。
        // 旧实现用 `df < 0.05` 直接剔除远缘段，而该处的径向渐隐尚未开始（d≈0.63 → fade=1），
        // 于是网格上边界「突然断掉」，观感即「显示不全 / 有部分没有显示」。
        // 现把深度渐隐折进同一套 8 档 alpha（与径向渐隐相乘），远缘自然没入地平线；
        // 仅保留 df≈0（必然完全透明）的极远段硬剔除，省掉无意义的描边开销。
        const farFade = (df: number) => smoothstep(0, 0.22, df)
        const FAR_CULL = 0.004
        type SP = ReturnType<typeof sample>
        const addEdge = (a: SP, b: SP) => {
          // T43 远缘剔除（放宽阈值）：地平线附近的行/列在透视上压成同一片，行行相叠造成「线重叠」，
          // 过远的段需丢弃。旧阈值 0.05 会在径向渐隐尚未生效处形成硬切边；改为只在必然完全透明处丢弃，
          // 中间地带交给 farFade 平滑淡出 —— 既避免密线堆叠，又不出现「硬边断口」。
          const dfm = (a.df + b.df) / 2
          if (dfm < FAR_CULL) return
          // 段中点弯曲强度 → 桶序号（clamp 防浮点越界）
          const w = Math.max(0, Math.min(1, (a.w + b.w) / 2))
          const bi = Math.min(BUCKETS - 1, Math.floor(w * BUCKETS))
          const fb = bandOf(fadeOf((a.d + b.d) / 2) * farFade(dfm))
          const target = paths[bi * FADE_BANDS + fb]
          target.moveTo(a.x, a.y)
          target.lineTo(b.x, b.y)
        }
        if (fieldShape === 'circle') {
          // 圆形场：同心环（半径按 1.35 次幂外扩，近核密、外缘疏）+ 辐射线（等角分布）
          const RINGS = 14, SPOKES = 28, SEG = 96
          for (let k = 0; k <= RINGS; k++) {
            const r = Rg * Math.pow(k / RINGS, 1.35)
            let prev: SP | null = null
            for (let j = 0; j <= SEG; j++) {
              const a = (j / SEG) * Math.PI * 2
              const cur = sample(Math.cos(a) * r, Math.sin(a) * r)
              if (prev) addEdge(prev, cur)
              prev = cur
            }
          }
          for (let s = 0; s < SPOKES; s++) {
            const a = (s / SPOKES) * Math.PI * 2
            const ca = Math.cos(a), sa = Math.sin(a)
            let prev: SP | null = null
            const steps = RINGS * 4
            for (let j = 0; j <= steps; j++) {
              const r = Rg * (j / steps)
              const cur = sample(ca * r, sa * r)
              if (prev) addEdge(prev, cur)
              prev = cur
            }
          }
        } else {
          // 方形场（旧行为）：横线 + 纵线，每格细分 sub 采样 → 平滑（有效 60×120 采样点）
          const rows = 30, cols = 56
          const sub = 2
          const Ni = rows * sub, Nj = cols * sub
          const P = (i: number, j: number) => sample(-Rg + (2 * Rg) * (j / Nj), -Rg + (2 * Rg) * (i / Ni))
          const line = (n1: number, n2: number, dir: 'h' | 'v') => {
            let prev: SP | null = null
            for (let s = 0; s <= n2; s++) {
              const cur = dir === 'h' ? P(n1, s) : P(s, n1)
              if (prev) addEdge(prev, cur)
              prev = cur
            }
          }
          for (let i = 0; i <= Ni; i++) line(i, Nj, 'h')   // 横线（z 固定，x 变化）
          for (let j = 0; j <= Nj; j++) line(j, Ni, 'v')   // 纵线（x 固定，z 变化）
        }
        ctx.save()
        // 分档描边：亮度 0.75→1.0、线宽 1.8→4.2 随弯曲强度插值；再乘边缘渐隐档
        ctx.strokeStyle = gridColor
        for (let bi = 0; bi < BUCKETS; bi++) {
          const w = (bi + 0.5) / BUCKETS
          ctx.lineWidth = bucketWidth(w)
          const ba = bucketAlpha(w)
          for (let fb = 0; fb < FADE_BANDS; fb++) {
            // gridFade：退场编排传入的引力场整体淡出系数（1=正常，0=全隐）
            ctx.globalAlpha = moonA * ba * bandFade[fb] * Math.max(0, Math.min(1, opts.gridFade ?? 1))
            ctx.stroke(paths[bi * FADE_BANDS + fb])
          }
        }
        // 建模调试（debug=true，默认隐藏）：世界坐标轴 + 两井口辅助圆
        if (debug) {
          ctx.lineWidth = 2
          const axis: [number, number, number, string][] = [
            [1, 0, 0, '#FF375F'], [0, 1, 0, '#30D158'], [0, 0, 1, '#0A84FF'],
          ]
          for (const [dx, dy, dz, ac] of axis) {
            const a = toScreen(0, 0, 0)
            const b = toScreen(dx * 1.7 * R, dy * 1.7 * R, dz * 1.7 * R)
            ctx.globalAlpha = 0.9
            ctx.strokeStyle = ac
            ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke()
          }
          for (const [qx, qz, qs] of [[0, 0, sE], [Mx, Mz, sM]] as [number, number, number][]) {
            const qp = toScreen(qx, -Yg, qz)
            const qr = qs * (camD / qp.z)
            ctx.globalAlpha = 0.55
            ctx.strokeStyle = '#FF9F0A'
            ctx.beginPath(); ctx.arc(qp.x, qp.y, qr, 0, Math.PI * 2); ctx.stroke()
          }
        }
        ctx.restore()
      }
    }
  }

  // 绘制月球（纯数字星球）：不再绘制任何矢量层（渐变球体底 / 月海陨石坑 / 经纬线均已移除），
  // 月球完全由 0/1 组成 —— 体积感与光影全部由数字自身表达：
  //   明暗 = 球面法线 × 世界光照（受光面浓、背光面淡）；
  //   球缘 = 法线朝向观察者分量（边缘数字隐去 → 圆盘「鼓起来」）；
  //   1=结构（30° 经纬骨架带，见 buildMoon）、0=面，颜色恒定单色。
  // 公转前后过渡仍用 frontMix 调 alpha，切换层级瞬间两侧 alpha 相同 → 无跳变闪动。
  const drawMoonNow = () => {
    if (!moon) return
    const { wx, wz, wm, wy, frontMix, alpha } = moon
    // T24b 音乐律动 0..1（播放中由播放器写入；未播放为 0 → 完全静止）
    const beat = Math.max(0, Math.min(1, opts.beat ?? 0))
    ctx.save()
    const mRot = t * 0.16                 // 自转：约 40s/圈，慢速有序

    // 视图空间光照方向取「左上前方」，与深色主题行星球体的高光同向 → 全站光感一致
    const LX = -0.46, LY = 0.56, LZ = 0.69
    // 把「屏幕光照方向」换算到世界空间，用于球面法线点积。
    //   相机基：右 = (1,0,0)、上 = (0,ct,−st)、朝向观察者 = (0,st,ct)；
    //   故 L_world = LX·右 + LY·上 + LZ·(朝向观察者)。
    const LWX = LX
    const LWY = LY * ct + LZ * st
    const LWZ = -LY * st + LZ * ct
    // 球面法线点积求光照强度：背面粒子的法线真实朝后 → 自然变暗。
    // 下限 0.24 保证暗面仍有可辨的 01 纹理而非纯黑。
    const litFromNormal = (xr: number, y0: number, zr: number) =>
      0.24 + 0.76 * Math.max(0, xr * LWX + y0 * LWY + zr * LWZ)

    // 月面 01 颜色（第9轮需求：饱和度/亮度提高）——改用强调色亮端（col.core）而非大陆深色，
    // 在浅/深主题下都比地球大陆色更亮更饱和，与月球「夜空最亮天体」的观感匹配
    const moonInk = mixColor(col.core, '#ffffff', 0.16)
    const proj: { mp: BinaryEarthPart; px: number; py: number; f: number; s: number; lit: number; edge: number }[] = []
    for (const mp of moonParts) {
      const c = Math.cos(mp.lat)
      const y0 = Math.sin(mp.lat)
      const xr = c * Math.cos(mp.lon + mRot)     // 绕 Y 自转：经度累加
      const zr = c * Math.sin(mp.lon + mRot)
      // 月面世界坐标 = 月球球心（含轨道面高度 wy）+ 自转球面点×mr → 统一透视投影
      const pr = toScreen(wx + xr * wm, wy + y0 * wm, wz + zr * wm)
      proj.push({
        mp, px: pr.x, py: pr.y,
        f: Math.max(0, Math.min(1, depthFront(pr.z))), s: pr.s,
        lit: litFromNormal(xr, y0, zr),
        // 球缘衰减：法线朝向观察者分量（无球体底后，靠它把圆盘「鼓」出来）
        edge: Math.max(0, y0 * st + zr * ct),
      })
    }
    proj.sort((a, b) => a.f - b.f)        // 背面先画、正面后画（与地球同序）
    for (const q of proj) {
      const f = q.f                       // 0=月背 .. 1=月面（连续，自转时平滑变化不闪）
      // 白色闪动（第9轮需求）：每个粒子按自身相位做慢速正弦闪动，
      // 波峰时切为纯白（与地球大陆的白色高光同语言），波谷回到品牌亮色
      const tw = Math.sin(t * 2.2 + q.mp.ph * Math.PI * 2)
      ctx.fillStyle = tw > 0.55 ? '#FFFFFF' : moonInk
      // 明暗浓度 = 光照 × 球缘衰减（边缘隐入虚空，替代原 limb darkening）× 闪动幅度
      ctx.globalAlpha = Math.min(1, alpha * (0.80 + 0.20 * frontMix)
        * (0.34 + 0.66 * q.lit) * (0.42 + 0.58 * q.edge)
        * (0.86 + 0.14 * tw) * q.mp.mag)
      // T24b 随音乐节奏微微跳动：字号 ±8% 呼吸（月面全幅、月背减半，保持立体感不夸张）
      // 字号再乘光照系数（受光面略大、背光面略小）→ 强化球面隆起感
      const sz = Math.max(4, q.mp.s * q.s * (0.72 + 0.28 * f) * (0.86 + 0.14 * q.lit)
                          * (1 + beat * 0.08 * (0.5 + 0.5 * f)))
      ctx.font = `700 ${sz | 0}px ui-monospace, "SF Mono", Menlo, Consolas, monospace`
      ctx.fillText(q.mp.d, q.px, q.py)
    }
    ctx.restore()
  }

  // 三段绘制：背面地球粒子 →（月球在球后）月球 → 正面地球粒子 →（月球在球前）月球
  // 背面 zc ≥ camD（远于球心），正面 zc < camD（近于球心）
  for (const g of glyphs) {
    if (g.z < camD) continue
    ctx.globalAlpha = g.alpha
    ctx.fillStyle = g.color
    ctx.font = g.font
    ctx.fillText(g.ch, g.px, g.py)
  }
  if (moon && !moon.front) drawMoonNow()
  for (const g of glyphs) {
    if (g.z >= camD) continue
    ctx.globalAlpha = g.alpha
    ctx.fillStyle = g.color
    ctx.font = g.font
    ctx.fillText(g.ch, g.px, g.py)
  }
  if (moon && moon.front) drawMoonNow()

  ctx.globalAlpha = 1
  ctx.restore()          // 还原 zoom 整体缩放，保持调用方（dpr 等）变换状态
}
