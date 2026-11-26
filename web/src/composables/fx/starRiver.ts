// 弹窗「背景星河」特效（第41轮）：three.js 粒子流，随音乐起伏、随行切换脉冲。
// 参考 Mineradio `02-visual/03-lyrics-star-river.js`：420 粒子 + 三层视差(seed/lane/deepSeed) + 自定义 shader。
// 关键取舍：
//  - three.js 走**动态 import**（懒加载），不进首屏 chunk（验收：three 为独立 chunk）；
//  - 不复刻参考的 uMap 贴图（避免额外纹理资源），片元改为程序化圆形软边；
//  - 作为 FxModule 注册进单 rAF 引擎，便于统一帧门控与 document.hidden 停表。
import type { FxModule } from './engine'
import type { FxContext } from './quality'
import { readSignals, approach } from './audioReactive'
import { useUiStore } from '@/stores/ui'
import { stagePose, tickStagePose } from './stagePose'

// 各质量档粒子数（第47轮对齐参考项目 BACKGROUND_STAR_RIVER_COUNT=1400）。
// 旧值 420/240/120 在 760px 宽的舞台里密度太稀，看不出「星河」只像几粒灰尘；
// 首帧还有约 20% 粒子被左右边缘淡出，实际可见量需留出余量。
const COUNT_BY_LEVEL: Record<string, number> = { high: 1400, medium: 900, low: 520 }
const BASE_H = 2.4            // 正交相机世界高度（粒子以此归一化，宽度按宽高比推导）

// 星河形态（第49轮用户第5点）——参考项目 Mineradio 的星河不是「均匀撒点」，
// 而是几条沿弧线流动的光带 + 少量散尘：带内中间厚、边缘薄，靠弧线相位错开交织出「河」的形状。
// 旧实现把 lane 均分成 6 条水平带、y 只做小幅正弦，观感是满屏噪点，没有可辨认的轮廓。
// 这里保持正交相机与「世界高度归一化」的既有约束，只重写粒子分布：
//   lane ≥ 0.86  → 散尘（低速、低亮、铺满画布，避免只剩一条孤带）；
//   其余       → 3 条带，中心线 = 低频大弧 + 高频起伏，纵向用三次均匀分布之和近似高斯（中间密）；
//   亮度 = 边缘淡出 × 带心增强（ridge），带心才是亮星，两侧逐渐隐入黑场。
const VERT = `
precision highp float;
attribute float seed,lane,depthSeed;
uniform float uTime,uPixel,uBass,uBeat,uWidth,uHeight,uSizeK;
varying float vSeed,vLane,vGlow;
float hash(float n){ return fract(sin(n)*43758.5453123); }
void main(){
  float h1 = hash(seed * 2.13);
  float h2 = hash(seed * 5.1);
  float isDust = step(0.80, lane);
  float bandIdx = floor(lane * 3.0);
  float speed = mix(0.030 + h1 * 0.042 + bandIdx * 0.004, 0.008 + h1 * 0.014, isDust);
  float flow = fract(h2 + uTime * speed);
  float u = (flow - 0.5) * 2.0;                       // -1..1：横向归一化坐标
  // 带中心线：三条带各自错相，叠加成一条宽窄不一、缓慢起伏的「河」
  float arc = sin(u * 1.55 + bandIdx * 2.1 + 0.9) * 0.62
            + sin(u * 3.7 + bandIdx * 1.2 + uTime * 0.045) * 0.18;
  // 三次均匀分布求和 ≈ 高斯：带内中间密、两头薄（单次随机值只能得到均匀厚度，带就没有边界）
  float gauss = (hash(seed * 3.3) + hash(seed * 4.7) + hash(seed * 6.1) - 1.5) / 1.5;
  float thick = 0.045 + h2 * 0.090 + bandIdx * 0.010;
  float yBand = (arc * 0.30 + gauss * thick) * uHeight * 2.0 + (bandIdx - 1.0) * uHeight * 0.10;
  float yDust = (hash(seed * 9.1) - 0.5) * uHeight * 1.94;
  float y = mix(yBand, yDust, isDust);
  float x = u * uWidth * 0.5 * (1.04 + hash(seed * 7.7) * 0.14) + sin(uTime * 0.16 + seed * 0.9) * 0.02;
  float z = -0.08 + (depthSeed - 0.5) * 0.44 + sin(uTime * (0.18 + h1 * 0.24) + seed) * 0.08;
  // 横向边缘淡出：带的端点自然消失，不在左右边界被硬切
  float edge = smoothstep(0.0, 0.12, flow) * (1.0 - smoothstep(0.88, 1.0, flow));
  float ridge = exp(-gauss * gauss * 2.6);
  vSeed = seed; vLane = lane;
  vGlow = edge * (0.55 + 0.45 * sin(uTime * (0.9 + h1 * 0.7) + seed))
        * mix(0.34 + ridge * 0.92, 0.54, isDust);
  vec3 pos = vec3(x, y, z);
  vec4 mv = modelViewMatrix * vec4(pos, 1.0);
  float dist = max(0.45, -mv.z);
  // 「星等」：约 8% 的粒子放大当亮星；散尘整体压小，避免抢走光带的轮廓
  float hero = step(0.92, hash(seed * 15.0)) * (1.0 - isDust * 0.55);
  float size = (0.030 + hash(seed * 12.0) * 0.040 + vGlow * 0.024 + uBeat * 0.012 + hero * 0.060) * (1.0 + uBass * 0.18);
  gl_PointSize = clamp(size * uSizeK * uPixel * 120.0 / dist, 1.0, 7.0);
  gl_Position = projectionMatrix * mv;
}`

// 亮/暗主题两种混合策略（uLight 0=暗 1=亮）：
// 参考项目（Mineradio）是深色画布，用 AdditiveBlending 叠亮，天然像星光；
// 本项目浅色纸面下加色混合会被白底吞掉（观感只剩几粒灰点），因此亮色主题改用 NormalBlending，
// 并且不再把颜色往上提亮（提亮会趋白），改用「深一点的冷色 + 较高 alpha」来保证可见度。
const FRAG = `
precision highp float;
uniform vec3 uColorA,uColorB;
uniform float uOpacity,uTime,uBeat,uLight;
varying float vSeed,vLane,vGlow;
void main(){
  vec2 uv = gl_PointCoord - 0.5;
  float d = length(uv);
  // 两层结构：外层柔光晕（a）+ 内层亮核（core）。只有「晕」在浅色纸面上会像灰点，
  // 加一个亮核后暗场里才有「星」的锐度（第48轮用户第6点：星河观感偏弱）。
  float a = smoothstep(0.5, 0.06, d);
  if(a < 0.02) discard;
  float core = smoothstep(0.28, 0.0, d);
  float tw = pow(0.5 + 0.5 * sin(uTime * (0.55 + fract(vSeed) * 0.35) + vSeed), 4.0);
  vec3 col = mix(uColorA, uColorB, smoothstep(0.12, 0.92, vLane) * 0.45 + tw * 0.42 + vGlow * 0.26);
  float alpha = a * uOpacity * mix(
    0.24 + vGlow * 0.80 + tw * 0.34 + uBeat * 0.12,
    0.42 + vGlow * 0.48 + tw * 0.28 + uBeat * 0.08,
    uLight);
  float gain = mix(0.90 + vGlow * 0.80 + tw * 0.38, 1.0, uLight);
  // 亮核只在暗场叠白（浅色主题叠白会趋白一片，反而糊掉星点）
  vec3 coreCol = vec3(1.0, 0.98, 0.94) * core * (1.0 - uLight) * 0.5;
  gl_FragColor = vec4(col * gain + coreCol, alpha);
}`

// 从 CSS 变量解析品牌色（--brand / --brand-3），失败回退给定默认
function cssColor(el: HTMLElement, name: string, fb: string): string {
  try {
    const v = getComputedStyle(el).getPropertyValue(name).trim()
    return v || fb
  } catch { return fb }
}

export function createStarRiver(): FxModule {
  let renderer: import('three').WebGLRenderer | null = null
  let scene: import('three').Scene | null = null
  let camera: import('three').OrthographicCamera | null = null
  let points: import('three').Points | null = null
  let material: import('three').ShaderMaterial | null = null
  let geometry: import('three').BufferGeometry | null = null
  let ro: ResizeObserver | null = null
  let host: HTMLElement | null = null
  let staticOnly = false
  let bass = 0
  let beat = 0
  let opacity = 0
  // 主题色对：亮色主题下的星河要比品牌色更深，否则白底上几乎不可见（见 FRAG 注释）
  let coolDark: import('three').Color | null = null
  let warmDark: import('three').Color | null = null
  let coolLight: import('three').Color | null = null
  let warmLight: import('three').Color | null = null
  let lastLight = -1
  let disposed = false
  let three: typeof import('three') | null = null

  // 是否按「暗场」观感渲染。第48轮：弹窗舞台可切墨黑环境（.mpl.is-ink），
  // 此时即使站点是浅色主题，星河也该用加色混合 + 亮核——否则黑底上只剩几粒暗灰点。
  function isLightTheme(): boolean {
    if (document.documentElement.getAttribute('data-theme') === 'dark') return false
    return !host?.closest('.mpl.is-ink')
  }

  function fit(): void {
    if (!renderer || !camera || !material || !host) return
    const w = Math.max(2, host.clientWidth)
    const h = Math.max(2, host.clientHeight)
    const aspect = w / h
    renderer.setSize(w, h, false)
    camera.left = (-BASE_H * aspect) / 2
    camera.right = (BASE_H * aspect) / 2
    camera.top = BASE_H / 2
    camera.bottom = -BASE_H / 2
    camera.updateProjectionMatrix()
    material.uniforms.uWidth.value = BASE_H * aspect * 0.92
    material.uniforms.uHeight.value = BASE_H * 0.62
  }

  function render(): void {
    if (renderer && scene && camera) renderer.render(scene, camera)
  }

  return {
    name: 'starRiver',

    // 开关由配置控制；「仅星河」模式（musicVisual === 'star'）即使开关关闭也应可见。
    // reduced-motion 时仍挂载但只画静态一帧（见 mount/frame）
    enabled(): boolean {
      const fx = useUiStore().fx
      return fx.starRiver === 'on' || fx.musicVisual === 'star'
    },

    async mount(el, ctx: FxContext): Promise<void> {
      if (disposed || !el) return
      host = el
      staticOnly = ctx.reduced
      const THREE = await import('three')
      if (disposed || !host) return
      three = THREE

      const count = COUNT_BY_LEVEL[ctx.level] ?? 520
      const density = useUiStore().fx.starDensity || 1
      const n = Math.max(60, Math.round(count * density))

      const seeds = new Float32Array(n)
      const lanes = new Float32Array(n)
      const depths = new Float32Array(n)
      for (let i = 0; i < n; i++) {
        seeds[i] = Math.random() * 1000
        lanes[i] = Math.random()
        depths[i] = Math.random()
      }
      geometry = new THREE.BufferGeometry()
      geometry.setAttribute('seed', new THREE.BufferAttribute(seeds, 1))
      geometry.setAttribute('lane', new THREE.BufferAttribute(lanes, 1))
      geometry.setAttribute('depthSeed', new THREE.BufferAttribute(depths, 1))
      // 位置由 shader 计算，但需给一个占位 position 让 three 计算包围盒
      geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3))

      const colA = cssColor(host, '--brand', '#5E5CE6')
      const colB = cssColor(host, '--brand-3', colA)
      // 暗色：参考项目的天蓝→薄荷冷色（加色混合下更亮）；亮色：同色相压深，正常混合下仍可辨
      coolDark = new THREE.Color('#9BDDFF')
      warmDark = new THREE.Color('#C3AEFF')
      coolLight = new THREE.Color(colA)
      warmLight = new THREE.Color(colB)
      const light = isLightTheme()
      lastLight = light ? 1 : 0
      material = new THREE.ShaderMaterial({
        uniforms: {
          uTime: { value: 0 },
          uPixel: { value: ctx.dpr },
          uBass: { value: 0 },
          uBeat: { value: 0 },
          uWidth: { value: 4.2 },
          uHeight: { value: 1.5 },
          uOpacity: { value: 0 },
          uLight: { value: lastLight },
          uSizeK: { value: light ? 1.18 : 1.0 },
          uColorA: { value: light ? coolLight.clone() : coolDark.clone() },
          uColorB: { value: light ? warmLight.clone() : warmDark.clone() },
        },
        vertexShader: VERT,
        fragmentShader: FRAG,
        transparent: true,
        depthWrite: false,
        depthTest: false,
        blending: light ? THREE.NormalBlending : THREE.AdditiveBlending,
      })
      points = new THREE.Points(geometry, material)
      points.frustumCulled = false

      scene = new THREE.Scene()
      scene.add(points)
      camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 20)
      camera.position.z = 3
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: false, powerPreference: 'low-power' })
      renderer.setPixelRatio(ctx.dpr)
      renderer.domElement.style.cssText = 'width:100%;height:100%;display:block'
      host.appendChild(renderer.domElement)
      fit()

      if (typeof ResizeObserver !== 'undefined') {
        ro = new ResizeObserver(() => fit())
        ro.observe(host)
      }
      if (staticOnly) render()   // reduced-motion：只画一帧
    },

    frame(ctx: FxContext, dt: number, t: number): void {
      if (staticOnly || !material) return
      // 世界姿态与 3D 地形共享（stagePose 按 t 去重，两个模块同帧只积分一次）：
      // 拖拽时星河作为远景层只做轻微位移 + 微旋，形成视差层次，不跟着地形同幅旋转。
      tickStagePose(dt, t)
      const sig = readSignals()
      bass = approach(bass, sig.bass, dt, 0.25)
      beat = approach(beat, sig.beat, dt, 0.12)
      // 主题可能在使用中被切换：每帧同步混合模式与色对（只在变化时写，避免无谓赋值）
      const light = isLightTheme() ? 1 : 0
      if (light !== lastLight) {
        lastLight = light
        if (three) {
          material.blending = light ? three.NormalBlending : three.AdditiveBlending
          material.needsUpdate = true
        }
        material.uniforms.uLight.value = light
        material.uniforms.uSizeK.value = light ? 1.18 : 1.0
        const a = light ? coolLight : coolDark
        const b = light ? warmLight : warmDark
        if (a) material.uniforms.uColorA.value.copy(a)
        if (b) material.uniforms.uColorB.value.copy(b)
      }
      // 有音乐时随响度提亮，空闲时回落到基础可见度（亮色主题需要更高基础 alpha，
      // 因为正常混合没有加色的叠加增益；暗色主题仍按参考项目的低 alpha 走）
      const target = light ? 0.78 + sig.level * 0.18 : 0.62 + sig.level * 0.32
      opacity = approach(opacity, target, dt, 0.5)
      if (points) {
        // 偏航/俯仰限幅后再映射：拖拽可以一直转，但远景层只该「跟手一点点」
        const rx = Math.max(-1.0, Math.min(1.0, stagePose.rotX))
        const ry = Math.max(-1.0, Math.min(1.0, stagePose.rotY))
        points.position.set(ry * 0.14, -rx * 0.05, 0)
        points.rotation.z = ry * 0.035
      }
      const u = material.uniforms
      u.uTime.value = t
      u.uBass.value = bass
      u.uBeat.value = beat
      u.uOpacity.value = opacity
      u.uPixel.value = ctx.dpr
      render()
    },

    unmount(): void {
      disposed = true
      ro?.disconnect(); ro = null
      if (renderer) {
        renderer.dispose()
        if (renderer.domElement.parentNode) renderer.domElement.parentNode.removeChild(renderer.domElement)
      }
      geometry?.dispose(); material?.dispose()
      scene?.clear()
      renderer = null; scene = null; camera = null; points = null; material = null; geometry = null
      host = null; three = null
      coolDark = warmDark = coolLight = warmLight = null
      lastLight = -1
    },
  }
}