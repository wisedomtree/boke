<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import { useAccountStore } from '@/stores/account'
import { buildBinaryEarth, buildMoon, drawBinaryEarth, type BinaryEarthPart } from './binaryEarth'
import { getMusicBeat } from './musicBeat'   // T24b：音乐律动信号（月球 0/1 随节奏微跳）
import GalaxyPlayer from '@/components/widgets/GalaxyPlayer.vue'

const props = defineProps<{ leaving: boolean }>()
const emit = defineEmits<{ (e: 'enter'): void }>()

const ui = useUiStore()
const blog = useBlogStore()
const account = useAccountStore()

// 仅博客首页信息流且未打开文章时展示
const active = computed(() => ui.mode === 'blog' && ui.blogView === 'home' && !blog.currentPost)
const isDark = computed(() => ui.theme === 'dark')
const hero = computed(() => ui.hero)
// T5：设置壁纸后初始页 Hero 透出全局图层1壁纸（无壁纸时保持原有不透明异地星空/纸白底）
const hasWall = computed(() => !!ui.bgImage)
// 需求①：初始页「透明度」滑杆——第16轮需求①精简：仅保留透明度调节本身，
// 移除鼠标跟随光斑、液态折射、壁纸模糊等附加效果（用户反馈观感差）。
// 滑杆只驱动玻璃面自身的遮罩浓度（--hero-face-a）：越高越透、越低越接近纯色面。
// -1 = 未手动调整 → 沿用既有观感：有壁纸时玻璃面全透（否则遮罩会压住壁纸），无壁纸时用主题默认浓度。
const faceAlpha = computed(() => {
  const t = ui.heroTransparency
  if (t >= 0) return 1 - t / 100
  if (hasWall.value) return 0
  return isDark.value ? 0.74 : 0.72
})

// ---- 打字机欢迎语（访客向：介绍这座花园，而非作者自白） ----
const PHRASES = [
  '这里沉淀着博主的文章、项目、视频与收藏。',
  '一处沉淀，多形态绽放：欢迎随意浏览。',
  '愿每一次到访，都有新的启发。',
]
const phrase = ref('')
let ti = 0, ci = 0, deleting = false, timer = 0
const TS = 110, TD = 44, HOLD = 2100, GAP = 560
function typeLoop() {
  const cur = PHRASES[ti]
  if (!deleting) {
    ci++
    phrase.value = cur.slice(0, ci)
    if (ci >= cur.length) { deleting = true; timer = window.setTimeout(typeLoop, HOLD); return }
    timer = window.setTimeout(typeLoop, TS)
  } else {
    ci--
    phrase.value = cur.slice(0, ci)
    if (ci <= 0) { deleting = false; ti = (ti + 1) % PHRASES.length; timer = window.setTimeout(typeLoop, GAP); return }
    timer = window.setTimeout(typeLoop, TD)
  }
}

// 欢迎对象是「访客」：标题展示博主名（仅取作者资料，绝不回退到当前登录者——
// 旧逻辑用 auth.user 回退会导致登录用户看到「欢迎来到自己的博客」的错位欢迎语）
const sayName = computed(() => account.data?.name?.trim() || '博主')

const stats = computed(() => [
  { n: blog.meta?.total ?? 0, l: '文章' },
  { n: blog.contentTypes.project || 0, l: '项目' },
  { n: (blog.contentTypes.video || 0) + (blog.contentTypes.music || 0), l: '音视频' },
  { n: blog.contentTypes.link || 0, l: '收藏' },
])

// ---- 深色：太阳系（强调色联动、去杂色渐变）----
const ORBITS = [
  { r: 62, size: 7, cls: 'pl-o1', dur: 26, ccw: false },
  { r: 96, size: 9, cls: 'pl-o2', dur: 34, ccw: true },
  { r: 132, size: 8, cls: 'pl-o3', dur: 46, ccw: false },
  { r: 168, size: 11, cls: 'pl-o4', dur: 60, ccw: true },
  { r: 206, size: 7, cls: 'pl-o5', dur: 82, ccw: false },
]

// —— T7.2 小行星带：介于第 2/3 轨道（r=96/132）之间的密集小点环，缓慢整体旋转；纯装饰，模块加载时生成一次 ——
const BELT = Array.from({ length: 56 }, (_, i) => {
  const a = (i / 56) * Math.PI * 2 + (Math.random() - 0.5) * 0.05
  const r = 112 + (Math.random() - 0.5) * 9
  return {
    x: Math.round(Math.cos(a) * r * 10) / 10,
    y: Math.round(Math.sin(a) * r * 10) / 10,
    s: Math.round((0.8 + Math.random() * 1.2) * 10) / 10,
    o: Math.round((0.2 + Math.random() * 0.45) * 100) / 100,
  }
})

// ---- 交互：进入首页 ----
// 需求②：入场「模糊→清晰」过渡层的显隐。初值为 true 触发首帧动画；
// 动画播完置 false 摘除该层（见模板）。必须显式复位——内部 CSS 动画会随 DOM 重新插入而重播，
// 本层若不跟着复位，二次进入首页时就会缺少这一层模糊过渡，与其他元素的入场不同步。
const entryClear = ref(true)
watch(active, (on) => { if (on) entryClear.value = true })
const bgRef = ref<HTMLElement | null>(null)
// 滚轮进度：target 截取值、disp 阻尼显示值（Lenis 式平滑，可「感受过程」）
const target = ref(0)
const disp = ref(0)
let entered = false
let rafId = 0

// ---- T5.4 初始页音乐播放器：hero 进入/退出流程淡出停止（标志位保证只触发一次） ----
// 倒回（p<0.5）不自动续播：保持已停止态，由用户手动点播；再次进站时组件重挂载会重新尝试自动播放
interface PlayerHandle { pause(): void; fadeOutAndPause(ms?: number): Promise<void> }
const playerRef = ref<PlayerHandle | null>(null)
let playerFaded = false
function fadeOutPlayer() {
  if (playerFaded) return
  playerFaded = true
  void playerRef.value?.fadeOutAndPause(700)
}

function enter() {
  if (entered || props.leaving) return
  entered = true
  exitT0 = performance.now()    // 退场时间线起点（分段驱动 disp/gridFade，见 tick）
  disp0 = disp.value            // 记录退场时的进度起点（滚轮直入/滚到阈值两条路径值不同）
  // 注意：不在此处置 heroOnce——否则 heroActive 立即变 false、英雄页被瞬间卸载，退场编排动画失效。
  // 由 BlogView.onEnter 在退场编排播完（1000ms）后统一标记「本会话已看过」
  window.clearTimeout(timer) // 冻结打字机，定格欢迎语
  fadeOutPlayer() // T5.4：滚轮推进（disp≥0.93）与 enterNow 直入两条路径最终都汇聚到此处
  emit('enter')
}
// 回车/点击/CTA：直入（快速推到阈值，阻尼仍保留轻微缓冲）
function enterNow() {
  if (entered || props.leaving) return
  target.value = 1
  disp.value = Math.max(disp.value, 0.9)
}

function onKey(e: KeyboardEvent) {
  // T5.4：焦点在播放器内时（按钮聚焦后按空格/回车应操作播放器），不触发 hero 直入
  const tgt = e.target as HTMLElement | null
  if (tgt?.closest?.('.bh-player')) return
  if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown' || e.key === 'ArrowRight') {
    e.preventDefault()
    enterNow()
  }
}
function onWheel(e: WheelEvent) {
  if (entered || props.leaving) return
  e.preventDefault()
  target.value = Math.max(0, Math.min(1, target.value + e.deltaY * 0.0015))
}
function onMove(e: PointerEvent) {
  const el = bgRef.value
  if (!el) return
  const r = el.getBoundingClientRect()
  const x = (e.clientX - r.left) / r.width - 0.5
  const y = (e.clientY - r.top) / r.height - 0.5
  el.style.setProperty('--px', (x * 20).toFixed(1) + 'px')
  el.style.setProperty('--py', (y * 20).toFixed(1) + 'px')
}

// ---- 浅色：01 二进制·数字星球（地球→银河系，01 组成，从小到大的宇宙感）----
const cvs = ref<HTMLCanvasElement | null>(null)
let parts: BinaryEarthPart[] = []
let moonParts: BinaryEarthPart[] = []
const accent = ref('#5E5CE6')
const accent2 = ref('#5AC8FA')
// 退场编排（第17/18轮需求）：引力场淡出系数 + 银河炸开系数，均由 tick 时间线驱动
const gridFade = ref(1)
const burst = ref(0)

function syncAccent() {
  const cs = getComputedStyle(document.documentElement)
  accent.value = (cs.getPropertyValue('--brand') || '#5E5CE6').trim() || '#5E5CE6'
  accent2.value = (cs.getPropertyValue('--brand-3') || '#5AC8FA').trim() || '#5AC8FA'
}
syncAccent()
watch(() => ui.accent + ui.theme, syncAccent)

function buildParts() {
  const cv = cvs.value
  if (!cv) return
  const w = cv.clientWidth || innerWidth
  const h = cv.clientHeight || innerHeight
  if (!w || !h) return
  const dpr = Math.min(2, window.devicePixelRatio || 1)
  cv.width = w * dpr
  cv.height = h * dpr
  // 粒子密度随「初始页动效强度」联动。
  // 地球半径放大 1.2 倍（表面积 ×1.44），为保持 0/1 间距不变，粒子数同比 ×1.44，让地球更精细
  // T20 密度提升：球面 0/1 加密（×1.44→×2.0，起步约 1200 粒），消除球体中空感
  const n = Math.round((600 + ui.heroFx * 15) * 2.0)
  parts = buildBinaryEarth(w, h, n)
  // 月球也由 0/1 组成：第9轮需求「更紧凑」——粒子数按球面密布提升（≈340 起），
  // 配合大方差字号，月面呈疏密错落的饱满观感
  moonParts = buildMoon(Math.round(340 + ui.heroFx * 1.6))
}
function draw() {
  const cv = cvs.value
  if (!cv || !parts.length) return
  const ctx = cv.getContext('2d')
  if (!ctx) return
  const dpr = Math.min(2, window.devicePixelRatio || 1)
  const w = cv.width / dpr, h = cv.height / dpr
  if (!w || !h) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, w, h)
  // 星球居中偏右、略放大下沉，与左下文字形成「重叠 + 景深」的对角关系
  // 第22轮·需求②：zoom 0.75 整体「拉远」（地球=当前 75%，月球/引力场/01 文字/坐标系同步等比）
  drawBinaryEarth(ctx, parts, w, h, hero.value, accent.value, accent2.value, 'light', {
    centerX: w * 0.60,
    centerY: h * 0.50,
    radius: Math.min(w, h) * 0.42,   // 地球放大（用户反馈初始页 01 球体观感不明显，需更大更饱满）
    moon: true,
    moonParts,
    zoom: 0.75,
    beat: getMusicBeat(),            // T24b：月球 0/1 随音乐节奏微微跳动（未播放时为 0）
    gridFade: gridFade.value,        // 退场编排：引力场先消失
    galaxyBurst: burst.value,        // 退场编排：银河短暂展示后「炸开」
    galaxyRot: 20,                   // 银河自转倍率：0.04*20≈0.8rad/s → 约 8s/圈（需求②：旋臂旋转需肉眼可辨）
  })
}

// ---- 主循环：滚轮阻尼推进 hero + 二进制绘制 ----
// 退场时间线（第23轮需求②③：无定格，总 1.6s，与 BlogView.onEnter 定时器对齐）：
//   0~1.10s    左侧文字+播放器移出、右侧文字移出；同时星球聚拢成银河（引力场 0~0.25s 先隐）
//   1.10~1.50s 银河成型即「炸开」消隐——无暂停
//   ≈0.50s 起  三阶段与炸开同步开始：三栏同时移入，速度放慢为原来的 0.75 倍（时长 ×1.333）
let exitT0 = 0
let disp0 = 0
function tick() {
  if (props.leaving && exitT0) {
    const el = (performance.now() - exitT0) / 1000
    // 一阶段：引力场先隐（0~0.25s）+ 星球→银河（0~1.10s，延长以便清晰观察形变过程）
    gridFade.value = 1 - Math.min(1, el / 0.25)
    const mp = Math.min(1, el / 1.1)
    const e2 = mp * mp * (3 - 2 * mp)
    disp.value = disp0 + (1 - disp0) * e2
    // 二阶段：银河成型即炸开（1.10~1.50s），不再停留
    burst.value = Math.max(0, Math.min(1, (el - 1.1) / 0.4))
  } else {
    disp.value += (target.value - disp.value) * 0.085
    if (Math.abs(target.value - disp.value) < 0.0006) disp.value = target.value
  }
  ui.setHero(disp.value)
  if (disp.value >= 0.93 && !entered) enter()
  if (!isDark.value) draw()
  // 退场期间必须继续驱动（银河 morph/炸开都在此循环里）；正常进入后停表
  if (entered && !props.leaving) return
  rafId = requestAnimationFrame(tick)
}

const stars = Array.from({ length: 42 }, (_, i) => ({
  left: Math.round(Math.random() * 100),
  top: Math.round(Math.random() * 100),
  d: (Math.round(Math.random() * 16) + 6) + 's',
  dim: Math.round(Math.random() * 90 + 10),
}))

// 背景/文本随 hero 联动
// T27 需求②：滚动联动拆分——整体只管淡出；左字（txtin）向左移、右字（corner）向右移，方向性退场
// 第17轮需求③：退场编排期间（leaving）整体透明度交还各段的 CSS 关键帧动画接管——
// 若仍按 hero 联动淡出，右侧文字会在银河阶段被父层提前压暗，看不到「移出窗口」的完整行程
const txtStyle = computed(() => ({ opacity: props.leaving ? 1 : Math.max(0, 1 - ui.hero * 0.78) }))
const txtinStyle = computed(() => ({ transform: `translateX(${ui.hero * -150}px)` }))
const cornerStyle = computed(() => ({ transform: `translateX(${ui.hero * 150}px)` }))
const sysStyle = computed(() => {
  const p = ui.hero
  return {
    opacity: Math.max(0, 1 - p * 1.16),
    transform: `translate(calc(-50% + var(--px,-0px)), calc(-50% + var(--py,-0px))) scale(${1 + p * 0.6})`,
    filter: `blur(${p * 9}px)`,
  }
})

// T7.3 滚动暗隐：hero 背景随进度向 --app-bg 收敛（平方缓入 + 晚启动，避免过早盖住星系形成过程）
// 第17轮需求③：退场编排期间强制关闭——银河阶段需完整可见，整层淡出交给 bhOverOut 在尾段收束
const fadeStyle = computed(() => {
  if (props.leaving) return { opacity: 0 }
  const p = ui.hero
  const o = Math.max(0, Math.min(1, (p - 0.55) / 0.45))
  return { opacity: (o * o).toFixed(3) }
})

let ro: ResizeObserver | null = null
onMounted(() => {
  if (!account.ready) account.load()
  typeLoop()
  window.addEventListener('keydown', onKey)
  if (cvs.value && isDark.value === false) {
    buildParts()
    ro = new ResizeObserver(() => buildParts())
    ro.observe(cvs.value)
  }
  rafId = requestAnimationFrame(tick)
})
// 浅色：heroFx 变化重建 canvas 粒子；深色：太阳系/星尘浓度由 fxFactor 响应式联动，无需重建
watch(() => ui.heroFx, () => { if (!isDark.value && cvs.value) buildParts() })
// 深→浅切换后 canvas 由 v-if 重新挂载：补建粒子与尺寸监听（原逻辑仅初始浅色构建，切换后星球空白）
watch(isDark, async (dark) => {
  if (dark) { ro?.disconnect(); ro = null; return }
  await nextTick()
  if (!cvs.value) return
  buildParts()
  if (!ro) { ro = new ResizeObserver(() => buildParts()); ro.observe(cvs.value) }
})
// T5.4 兜底：父级置 leaving（跃迁退出）也要停音乐；enter() 早退的 leaving 场景由此覆盖
watch(() => props.leaving, (lv) => { if (lv) fadeOutPlayer() })

onBeforeUnmount(() => {
  window.clearTimeout(timer)
  window.removeEventListener('keydown', onKey)
  cancelAnimationFrame(rafId)
  ro?.disconnect()
  ro = null
  // T5.4 兜底：未经 enter/leaving 直接卸载（如中途切走）时立即停止播放
  playerRef.value?.pause()
})
</script>

<template>
  <!-- 全屏欢迎封面：Teleport 到 body，覆盖顶栏之上；与首页为「切换」关系 -->
  <Teleport to="body">
    <div v-if="active" ref="bgRef" class="blog-hero"
      :class="{ 'bh-out': leaving, 'bh-dark': isDark, 'bh-light': !isDark, 'has-wall': hasWall }"
      @click="enterNow" @pointermove="onMove" @wheel="onWheel">
      <!-- 玻璃底（第16轮需求①精简）：只保留 saturate 提饱和 + 静态顶部高光/斜向光带反射；
           移除液态折射滤镜与鼠标跟随光斑（用户反馈效果差）；
           玻璃面浓淡由「透明度」滑杆驱动（--hero-face-a，与图层1/2/3 完全解耦） -->
      <div class="bh-bg" :style="{ '--hero-face-a': String(faceAlpha) }"
        :class="{ 'bh-dark': isDark, 'bh-light': !isDark }" aria-hidden="true"></div>

      <!-- 浅色：01 二进制·数字星球（地球→银河系）主体画布 -->
      <canvas v-if="!isDark" ref="cvs" class="bh-binary" aria-hidden="true"></canvas>

      <!-- 深色：星尘 + 星云 + 太阳系 -->
      <template v-else>
        <span v-for="(s, i) in stars" :key="'s' + i" class="bh-star"
          :style="{ left: s.left + '%', top: s.top + '%', animationDuration: s.d, opacity: s.dim / 100 }"></span>
        <div class="bh-neb bh-n1"></div>
        <div class="bh-neb bh-n2"></div>
      </template>

      <!-- T27 需求②：.bh-txt 仅承载整体淡出，位移由左字（txtin 左移）/右字（corner 右移）各自承担 -->
      <div class="bh-txt" :style="txtStyle">
        <div class="bh-txtin" :style="txtinStyle">
          <div class="bh-badge"><span class="bh-dot"></span>欢迎来访</div>
          <!-- T26：博主名与「的知识博客」后缀区分排版（名字保持大字主色，后缀缩小降级） -->
          <h1 v-if="isDark" class="bh-title">
            <span class="bh-greet">欢迎来到</span>
            <span class="bh-name">{{ sayName }}<em class="bh-suffix">的知识博客</em></span>
          </h1>
          <div v-if="!isDark" class="bh-lname">
            <span class="bh-lgreet">欢迎来到</span>
            <span class="bh-lmain">{{ sayName }}<em class="bh-suffix">的知识博客</em></span>
          </div>
          <!-- 装饰：相近色系分隔线 + 星点，衔接标题与打字机引导，缓解左上留白 -->
          <div class="bh-deco" aria-hidden="true">
            <span class="bh-dec"></span>
            <span class="bh-dec-star"></span>
            <span class="bh-dec"></span>
          </div>
          <div class="bh-type"><span class="bh-cursor"></span>{{ phrase }}</div>
        </div>
        <!-- T26：简介语 + 数据统计移到右下角（与左下角播放器对角呼应）；T27 需求②：滚动/退场时向右移出 -->
        <div class="bh-corner" :style="cornerStyle">
          <!-- 需求④：显式换行——「一处沉淀，多形态绽放」独立成第二行，不再被 max-width 从中间硬折 -->
          <p class="bh-bio">精选自博主的公开文章与收藏，<br /><b>一处沉淀，多形态绽放</b>。</p>
          <div class="bh-stats">
            <div v-for="s in stats" :key="s.l" class="bh-s">
              <div class="bh-n">{{ s.n }}</div>
              <div class="bh-l">{{ s.l }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- 深色：太阳系 -->
      <div v-if="isDark" class="bh-sys" :style="sysStyle">
        <svg viewBox="-360 -360 720 720" class="bh-svg">
          <defs>
            <!-- T7.2 太阳辉光：单渐变多层圆叠加，模拟多层 blur 光圈 -->
            <radialGradient id="bh-sunglow">
              <stop offset="0" stop-color="#FFF6D6" stop-opacity=".9" />
              <stop offset=".35" stop-color="#FFE9A8" stop-opacity=".38" />
              <stop offset="1" stop-color="#FFE9A8" stop-opacity="0" />
            </radialGradient>
            <!-- T7.2 行星球面明暗：左上高光 + 边缘压暗，叠在任意底色行星上都能出体积感 -->
            <radialGradient id="bh-pshade" cx=".34" cy=".3" r=".95">
              <stop offset="0" stop-color="#fff" stop-opacity=".5" />
              <stop offset=".45" stop-color="#fff" stop-opacity="0" />
              <stop offset="1" stop-color="#000" stop-opacity=".32" />
            </radialGradient>
          </defs>
          <g class="sys">
            <circle v-for="(o, i) in ORBITS" :key="i" class="orbit" :r="o.r"
              :style="{ animationDuration: o.dur + 's', animationDirection: o.ccw ? 'reverse' : 'normal' }" />
            <!-- T7.2 小行星带粒子环：置于行星之下，整体缓慢旋转 -->
            <g class="belt">
              <circle v-for="(b, i) in BELT" :key="'b' + i" class="belt-dot" :cx="b.x" :cy="b.y" :r="b.s"
                :style="{ opacity: b.o }" />
            </g>
            <g v-for="(o, i) in ORBITS" :key="'p' + i" class="planeg"
              :style="{ animationDuration: o.dur + 's', animationDirection: o.ccw ? 'reverse' : 'normal' }">
              <circle class="planet" :class="o.cls" :r="o.size" :cx="o.r" cy="0" />
              <circle class="planet-shade" :r="o.size" :cx="o.r" cy="0" />
            </g>
            <!-- T7.2 太阳辉光分层：外圈 → 中圈 → 内圈 → 亮核 -->
            <circle class="sun-glow2" r="66" fill="url(#bh-sunglow)" opacity=".26" />
            <circle class="sun-glow" r="42" fill="url(#bh-sunglow)" opacity=".55" />
            <circle class="sun-halo" r="26" fill="url(#bh-sunglow)" />
            <circle class="sun" r="17" />
          </g>
        </svg>
      </div>

      <!-- T7.3 滚动暗隐：随进度向 --app-bg 收敛，与博客首页背景无缝衔接（场景之上、文字之下） -->
      <div class="bh-fade" :style="fadeStyle" aria-hidden="true"></div>

      <!-- T5.4 初始页星系音乐播放器：右下角毛玻璃悬浮卡（z4 在 bh-fade 之上、与文字 z3 同级以上，深浅主题组件自适配）。
           stop 冒泡：点击/滚轮操作播放器不得误触发 hero 推进（enterNow / onWheel）；播放器挂载后自行拉曲目并尝试自动播放 -->
      <div class="bh-player" @click.stop @wheel.stop>
        <GalaxyPlayer ref="playerRef" hero />
      </div>

      <!-- 需求②：入场「模糊→清晰」过渡层（整屏、盖在画布/星云/太阳系/文字/角标之上）：
           以 backdrop-filter 模糊其身后的一切，动画把模糊半径收回 0 并淡出 —— 初始页于是「整体从模糊对焦清晰」，
           替代原先「从完全透明浮现」的出现方式。动画播完由 @animationend 摘除本层，
           避免常驻一层全屏 backdrop-filter 的持续开销。 -->
      <div v-if="entryClear" class="bh-entry" aria-hidden="true" @animationend="entryClear = false"></div>

      <div class="bh-edge bh-edge-top"></div>
      <div class="bh-edge bh-edge-bot"></div>
    </div>
  </Teleport>
</template>

<style scoped>
/* ===== 全屏固定覆盖层：铺满视口、盖过顶栏（z6）。双层背景由主题类驱动（bh-dark / bh-light）。 ===== */
/* 注意：本层严禁声明 will-change——无论声明 filter 还是 opacity，都会让本层成为 backdrop root，
   其子层 .bh-bg 的 backdrop-filter 将取不到身后的壁纸而完全失效（「玻璃模糊」滑杆调了没反应）。
   入场/退场均为一次性 CSS 动画（opacity/transform/filter 动画自带合成层），无需 will-change 预声明。 */
.blog-hero{--px:0px;--py:0px;position:fixed;inset:0;z-index:60;overflow:hidden;cursor:pointer}

/* 需求②：文字对比度令牌——深色主题用暗色投影、浅色主题用白描边 + 冷灰投影，
   让文字在任何衬底（含调到最透后露出的壁纸）上都能与底面拉开层次，提升清晰度与可读性。
   第6轮需求④：升级为「立体字」——多段 text-shadow 自下而上叠出顶光亮边 + 中段实体投影 + 远段环境投影，
   常规文字（问候/打字机/简介/统计/徽标）统一挂这套令牌即获得浮雕质感。 */
/* 第7轮需求③：初始页 Hero 文字「局部提饱和」令牌——只在本组件内换用更鲜明的局部色，
   绝不改动 app.css 的全局墨色/品牌令牌（其他页面维持原样）。
   --hero-hi/--hero-mid：渐变字（.bh-name/.bh-lmain）的头部与中段色，把原先的纯白起始端换成带品牌色的亮调，
   避免大字标题因「白色占比过高」而显得灰白失彩；--hero-sec：次级文字（问候/后缀/徽标/简介）的鲜明色，
   替代深色主题下偏灰的 --ink-2。--hero-3d 末尾追加 saturate() 作为「饱和度参数」，统一为渐变字再提一档。 */
.blog-hero.bh-dark{--hero-tshadow:0 1px 0 rgba(255,255,255,.16),0 2px 4px rgba(4,6,14,.55),0 12px 30px rgba(4,6,14,.34);--hero-glow:0 2px 10px rgba(4,6,14,.50);
  --hero-hi:color-mix(in srgb,var(--brand-2) 24%,#fff);--hero-mid:color-mix(in srgb,var(--brand) 42%,var(--brand-2));
  --hero-sec:color-mix(in srgb,var(--brand-2) 58%,#cfd8ff);
  --hero-3d:drop-shadow(0 1px 0 rgba(255,255,255,.30)) drop-shadow(0 2px 2px rgba(0,0,0,.45)) drop-shadow(0 12px 26px rgba(0,0,0,.42)) saturate(1.16)}
.blog-hero.bh-light{--hero-tshadow:0 1px 0 rgba(255,255,255,.95),0 2px 4px rgba(26,28,44,.24),0 10px 26px rgba(26,28,44,.18);--hero-glow:0 1px 3px rgba(40,40,60,.32);
  --hero-hi:color-mix(in srgb,var(--brand-2) 18%,#fff);--hero-mid:color-mix(in srgb,var(--brand) 46%,var(--brand-2));
  --hero-sec:color-mix(in srgb,var(--brand) 72%,#33334a);
  --hero-3d:drop-shadow(0 1px 0 rgba(255,255,255,.95)) drop-shadow(0 2px 3px rgba(26,28,44,.28)) drop-shadow(0 10px 20px rgba(26,28,44,.20)) saturate(1.16)}

/* 玻璃底：backdrop 仅 saturate（见 .bh-bg 注释）。
   注意：祖先若带 filter / opacity<1 / will-change:filter 会形成 backdrop root，让本层取不到背景而失效，
   所以 .blog-hero 的 will-change 不声明 filter（退场动画自带 filter，届时整体本就在淡出，无碍）。 */
.bh-bg{position:absolute;inset:0;z-index:0;pointer-events:none;
  /* 第16轮需求①：仅保留 saturate 提饱和（玻璃通透基底，与全站规范一致）；
     液态折射与模糊均已移除——用户反馈观感差，且全屏 blur/位移是性能大户 */
  backdrop-filter:saturate(1.6);
  -webkit-backdrop-filter:saturate(1.6)}
/* 玻璃反射（静态）：顶部高光渐变 + 斜向镜面光带——不再跟随鼠标（第16轮需求①移除） */
.bh-bg::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:
    linear-gradient(180deg,rgba(255,255,255,.16) 0%,rgba(255,255,255,.05) 7%,transparent 16%),
    linear-gradient(112deg,transparent 30%,rgba(255,255,255,.075) 38%,rgba(255,255,255,.02) 46%,transparent 54%);
  mix-blend-mode:screen}
.blog-hero.bh-light .bh-bg::after{mix-blend-mode:normal;opacity:.7}

/* —— 深色：深空玻璃——单色磨砂面 + 底部极淡强调色辉光（去多重杂色渐变）。
   需求①：遮罩浓度全部由 --hero-face-a 驱动（0=全透、1=纯色面）——
   -1 回退值 0.74 与旧观感一致；有壁纸时为 0（彻底透明，露出壁纸）。
   该变量只作用于此玻璃面，与图层1/2/3 的调节完全无关。 —— */
.bh-bg.bh-dark{background:
  radial-gradient(120% 80% at 50% 112%, color-mix(in srgb,var(--brand) calc(var(--hero-face-a,.74) * 12%), transparent), transparent 62%),
  color-mix(in srgb,var(--app-bg,#0E1017) calc(var(--hero-face-a,.74) * 100%), transparent)}

/* —— 浅色：纸白玻璃——纯净单色磨砂面 + 同位置极淡品牌辉光（去色斑与点阵网格） —— */
.bh-bg.bh-light{background:
  radial-gradient(130% 90% at 50% 112%, color-mix(in srgb,var(--brand) calc(var(--hero-face-a,.72) * 7%), transparent), transparent 60%),
  color-mix(in srgb,var(--paper,#FFFFFF) calc(var(--hero-face-a,.72) * 100%), transparent)}

/* 第6轮：原「有壁纸即透明」的硬规则已内聚进 faceAlpha（有壁纸时返回 0），
   故此处不再单独声明——保证「透明度」滑杆在有/无壁纸两种情况下都是同一套逻辑。 */

/* 滚动暗隐 / 顶部边缘渐隐：透出壁纸时不再收敛为不透明底色，避免把壁纸遮死 */
.blog-hero.has-wall .bh-fade{background:transparent}
.blog-hero.has-wall.bh-light .bh-fade{background:transparent}
.blog-hero.has-wall .bh-edge-top,.blog-hero.has-wall.bh-light .bh-edge-top{background:linear-gradient(180deg,rgba(11,13,22,.28) 0%,transparent 100%)}
.blog-hero.has-wall.bh-light .bh-edge-top{background:linear-gradient(180deg,rgba(255,255,255,.30) 0%,transparent 100%)}

.bh-binary{position:absolute;inset:0;width:100%;height:100%;z-index:1}

.bh-star{position:absolute;width:2px;height:2px;border-radius:50%;background:#cfd4ff;
  box-shadow:0 0 4px 1px rgba(200,210,255,.45);animation:bhTw 3.2s ease-in-out infinite}
@keyframes bhTw{0%,100%{opacity:var(--o,.5)}50%{opacity:1}}

.bh-neb{position:absolute;border-radius:50%;filter:blur(80px);pointer-events:none;mix-blend-mode:screen;transition:transform var(--dur-mid) ease}
.bh-n1{width:640px;height:640px;left:-160px;top:-120px;background:radial-gradient(circle,color-mix(in srgb,var(--brand) 34%,transparent),transparent 70%);transform:translate(var(--px,-0px), var(--py,-0px)) scale(1.06)}
.bh-n2{width:560px;height:560px;right:-140px;bottom:-120px;background:radial-gradient(circle,color-mix(in srgb,var(--brand-3) 26%,transparent),transparent 70%);transform:translate(calc(var(--px,-0px) * -1), calc(var(--py,-0px) * -1))}

/* 需求②：文字锚点往右上移动——上移（padding-top 18vh→14vh）让文案贴近视线上缘；
   右移（padding-left 抬升）避免紧贴左缘，与偏右的地球构成更匀称的对角构图。
   仍保持左对齐排版，只是整体位置向右上偏移 */
.bh-txt{position:absolute;inset:0;display:flex;align-items:flex-start;justify-content:flex-start;
  padding-left:clamp(56px,8vw,156px);padding-right:clamp(20px,4vw,60px);padding-top:14vh;z-index:3;will-change:transform,opacity}
/* 文字可读性衬底（第4轮）：位于文字层内部（随 .bh-txt 的 z3 一起盖在玻璃底/画布之上），
   左侧文字区恒有一层低对比柔化衬底——玻璃模糊只负责底层观感，衬底负责把字与底稳稳拉开，
   二者互不干扰；右缘渐隐到透明，不形成可见硬边。
   第6轮需求②：浅色衬底由 74% 降到 48% 并拉长衰减（0%→52%→100%），
   消除原先那条明显的「浅白色竖带」，改为几乎不可察的柔和过渡——可读性交给更深的字色承担。
   第8轮（文字清晰度）：回升至 56% 并加浓中段，保证浅色壁纸/亮底上正文依然可读，仍保持右缘渐隐无硬边。 */
.bh-txt::before{content:"";position:absolute;left:0;top:0;bottom:0;width:min(820px,66vw);
  pointer-events:none;z-index:-1;
  background:linear-gradient(90deg,rgba(6,8,16,.58) 0%,rgba(6,8,16,.32) 46%,rgba(6,8,16,0) 100%)}
.blog-hero.bh-light .bh-txt::before{
  background:linear-gradient(90deg,rgba(255,255,255,.56) 0%,rgba(255,255,255,.28) 52%,transparent 100%)}
/* 第8轮需求（有壁纸·浅色主题 → 「暗衬底 + 亮文字」方案）：
   壁纸明暗不可预知（如深空照片），原「白衬底 + 深色字」会在暗壁纸上形成灰雾且字看不清；
   有壁纸时改用局部暗色衬底 + 亮色文字 + 暗色投影，任何壁纸上都保持可读，
   同时不再出现整片白色雾面。无壁纸时维持纸白玻璃 + 深色字的原有观感。 */
.blog-hero.has-wall.bh-light{--hero-tshadow:0 1px 0 rgba(255,255,255,.14),0 2px 4px rgba(4,6,14,.55),0 12px 28px rgba(4,6,14,.42);
  --hero-3d:drop-shadow(0 1px 0 rgba(255,255,255,.18)) drop-shadow(0 2px 3px rgba(0,0,0,.55)) drop-shadow(0 12px 26px rgba(0,0,0,.45)) saturate(1.16)}
.blog-hero.has-wall.bh-light .bh-txt::before{
  background:linear-gradient(90deg,rgba(6,8,18,.50) 0%,rgba(6,8,18,.26) 48%,transparent 100%)}
.blog-hero.has-wall.bh-light .bh-txtin{color:#F5F7FF}
.blog-hero.has-wall.bh-light .bh-lgreet,
.blog-hero.has-wall.bh-light .bh-type,
.blog-hero.has-wall.bh-light .bh-bio,
.blog-hero.has-wall.bh-light .bh-suffix{color:rgba(240,244,255,.94)}
.blog-hero.has-wall.bh-light .bh-bio b{color:#fff}
.blog-hero.has-wall.bh-light .bh-badge{color:#E8EEFF;border-color:rgba(255,255,255,.30);background:rgba(255,255,255,.10)}
.blog-hero.has-wall.bh-light .bh-dot{background:#30D158;box-shadow:0 0 0 3px rgba(48,209,88,.25)}
.blog-hero.has-wall.bh-light .bh-n{color:#F5F7FF}
.blog-hero.has-wall.bh-light .bh-l{color:rgba(214,224,255,.80)}
/* T6：浅色与深色共用同一布局锚点；仅保留配色/投影差异 */
.bh-txtin{max-width:min(560px,90vw);color:var(--ink,#fff)}
.blog-hero.bh-light .bh-txtin{max-width:min(640px,92vw);color:var(--ink,#2a2a33)}
.bh-badge{display:inline-flex;align-items:center;gap:8px;font-size:14px;font-weight:700;letter-spacing:2.5px;
  color:var(--hero-sec);background:color-mix(in srgb,var(--brand) 14%,transparent);border:1px solid color-mix(in srgb,var(--brand) 28%,transparent);
  padding:7px 17px;border-radius:99px;margin-bottom:22px;backdrop-filter:blur(4px)}
.blog-hero.bh-light .bh-badge{color:var(--hero-sec);background:color-mix(in srgb,var(--brand) 8%,transparent);border-color:color-mix(in srgb,var(--brand) 18%,transparent)}
.bh-dot{width:7px;height:7px;border-radius:50%;background:#30D158;box-shadow:0 0 0 3px rgba(48,209,88,.18)}
.blog-hero.bh-light .bh-dot{background:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 16%,transparent)}
/* T27 需求①：字阶和谐化——主标题 70→64 收敛，引导语微升，缩小标题与辅助字间的跳跃 */
.bh-title{font-size:clamp(40px,6vw,74px);font-weight:900;letter-spacing:-3px;line-height:1.04;margin:0}
.bh-greet{display:block;font-size:clamp(19px,2.6vw,28px);font-weight:700;color:var(--hero-sec);letter-spacing:0;margin-bottom:14px}
/* 主名字：品牌渐变字（白→相近色系流动），后缀（.bh-suffix）保持次级色，形成主副层级。
   需求④：渐变字不能用 text-shadow（字面透明会被阴影穿透糊掉），改用多层 drop-shadow 造立体——
   顶面白亮边 + 中段实体投影 + 远段环境投影，见 --hero-3d */
.bh-name{background:linear-gradient(115deg,var(--hero-hi) 15%,var(--hero-mid) 58%,var(--brand-3) 98%);
  -webkit-background-clip:text;background-clip:text;color:transparent;
  filter:var(--hero-3d);white-space:nowrap}
/* 浅色：极简问候（小字引导 + 大字博客名），与地球重叠；投影创造字浮于星球前的景深 */
.bh-lname{display:block;margin:0 0 6px}
.bh-lgreet{display:block;font-size:clamp(19px,2.6vw,28px);font-weight:700;letter-spacing:0;color:var(--hero-sec);margin-bottom:12px}
.bh-lmain{display:block;font-size:clamp(40px,6vw,74px);font-weight:900;letter-spacing:-3px;color:var(--ink,#23232b);
  text-shadow:0 1px 0 rgba(255,255,255,.6),0 14px 34px rgba(30,30,40,.14)}
/* 浅色主名字：主题品牌色渐变字（与深色 .bh-name 同构）。
   需求②④：渐变末端由极亮薄荷色改为「薄荷×辅助色」的深混色，消除字尾发白；
   立体感同样交给 --hero-3d 多层 drop-shadow（text-shadow 与渐变字不兼容）
   第9轮需求④：整名一行显示不换行（white-space:nowrap） */
.blog-hero.bh-light .bh-lmain{font-size:clamp(40px,6vw,74px);letter-spacing:-3px;white-space:nowrap;
  background:linear-gradient(115deg,var(--brand) 12%,var(--hero-mid) 58%,color-mix(in srgb,var(--brand-3) 55%,var(--brand-2)) 100%);
  -webkit-background-clip:text;background-clip:text;color:transparent;text-shadow:none;
  filter:var(--hero-3d)}
/* T26：博主名与「的知识博客」后缀区分——后缀缩小、降字重、次级色，形成主副层级。
   需求④：字号由 0.3em 提到 0.9em（与主名仅差 10%），后缀不再「小到看不清」 */
.bh-suffix{font-style:normal;font-size:.9em;font-weight:600;letter-spacing:0;margin-left:.1em;
  color:var(--hero-sec);text-shadow:none}
.blog-hero.bh-light .bh-suffix{color:var(--hero-sec)}
.bh-type{font-size:clamp(17px,2.2vw,25px);font-weight:600;color:color-mix(in srgb,var(--brand-2) 16%,var(--ink,#e8ecff));line-height:1.75;min-height:1.75em;margin:30px 0 0;max-width:46ch}
/* 需求②：浅色引导语由次级灰(ink-2/500)提到主字色(ink/600)，消除在浅衬底上的「发白」观感。
   第7轮需求③：再叠 22% 品牌色微调，让正文也带上一点色彩倾向（仍保持深墨色的可读性）。 */
.blog-hero.bh-light .bh-type{color:color-mix(in srgb,var(--brand) 22%,var(--ink,#46464f));font-weight:600;font-size:clamp(17px,2.2vw,25px)}
/* 需求②：常规文字（徽标/问候/引导语/简介/统计）统一挂主题对比投影，深色底压暗、浅色底提白，
   把字与底拉开层次；渐变字（.bh-name/.bh-lmain）改用 filter:drop-shadow，见下 */
.bh-badge,.bh-greet,.bh-lgreet,.bh-type,.bh-bio,.bh-n,.bh-l{text-shadow:var(--hero-tshadow)}
.bh-cursor{display:inline-block;width:2px;height:1em;background:var(--brand);vertical-align:-2px;margin-left:3px;animation:bhBlink 1.05s steps(1) infinite}
@keyframes bhBlink{0%,44%{opacity:1}45%,100%{opacity:0}}
/* 装饰分隔线 + 星点：用相近色系（--brand-2/--brand-3）衔接待编辑区，柔化左上留白 */
.bh-deco{display:flex;align-items:center;gap:12px;margin:20px 0 0;user-select:none}
.bh-dec{height:1px;width:46px;flex-shrink:0;background:linear-gradient(90deg,transparent,color-mix(in srgb,var(--brand) 58%,transparent))}
.bh-deco .bh-dec:last-child{background:linear-gradient(90deg,color-mix(in srgb,var(--brand) 58%,transparent),transparent)}
.bh-dec-star{width:8px;height:8px;flex-shrink:0;transform:rotate(45deg);border-radius:2px;
  background:linear-gradient(135deg,var(--brand-2),var(--brand-3));
  box-shadow:0 0 10px color-mix(in srgb,var(--brand) 42%,transparent)}
.bh-bio{font-size:clamp(14px,1.5vw,16px);color:var(--hero-sec);line-height:1.9;margin:16px 0 0}
.bh-bio b{color:var(--ink,#fff);font-weight:700}
.bh-stats{display:flex;gap:30px;margin-top:34px}
/* T26：简介语 + 数据统计右下角落位（对角呼应左下角播放器），右对齐排版。
   T27 需求②：入场动画换 bhCornerIn（无显式 to 帧），结束后交还内联 cornerStyle 的 transform 控制权 */
.bh-corner{position:absolute;right:5vw;bottom:8vh;z-index:3;display:flex;flex-direction:column;
  align-items:flex-end;text-align:right;max-width:min(320px,60vw);
  animation:bhCornerIn var(--dur-slow) var(--ease-out) both;animation-delay:.4s}
/* 需求②：起点同样由「完全透明」改为「低透明 + 模糊」（只改 from，to 交还原有内联 cornerStyle 的 transform） */
@keyframes bhCornerIn{from{opacity:.45;filter:blur(6px);transform:translateY(16px)}}
.bh-corner .bh-bio{margin:0}
.bh-corner .bh-stats{margin:18px 0 0}
.bh-n{font-size:clamp(26px,3vw,36px);font-weight:800;letter-spacing:-1px;color:color-mix(in srgb,var(--brand-2) 20%,var(--ink,#fff))}
.bh-l{font-size:clamp(12px,1.2vw,13px);color:color-mix(in srgb,var(--brand-2) 40%,var(--ink-3,#a5a9dd));margin-top:3px;letter-spacing:1.4px}

/* 第22轮·需求③：CTA 与折线引导图标已移除（保留回车/滚轮/点击进入能力），此处不再渲染下方提示 */

/* 深色太阳系（精简辉光，弱化杂色）；T7.1 放大并右移，让银河与文字形成更饱满的对角构图 */
.bh-sys{position:absolute;left:60%;top:50%;width:min(88vh,74vw);height:min(88vh,74vw);
  transform:translate(calc(-50% + var(--px,-0px)), calc(-50% + var(--py,-0px)));z-index:1;opacity:.96}
.bh-svg{width:100%;height:100%;overflow:visible;filter:drop-shadow(0 0 22px color-mix(in srgb,var(--brand) 26%,transparent))}
.sys{transform-origin:0 0;transform:scale(1);will-change:transform}
.orbit{fill:none;stroke:rgba(150,160,255,.16);stroke-width:1;transform-origin:0 0;animation:bhSpin 40s linear infinite}
.planeg{transform-origin:0 0;animation:bhSpin 20s linear infinite}
.planet{transform-origin:0 0}
.pl-o1{fill:var(--brand)}
.pl-o2{fill:var(--brand-2)}
.pl-o3{fill:var(--brand-3)}
.pl-o4{fill:#FF9F0A}
.pl-o5{fill:#64D2FF}
.sun{fill:#FFE9A8;transform-origin:0 0}
/* T7.2 辉光分层：sun-glow2/sun-glow/sun-halo 的 fill=url(#bh-sunglow) 在模板上指定，
   CSS 不得声明 fill（样式表特异性会覆盖 presentation attribute，导致渐变失效） */
.planet-shade{fill:url(#bh-pshade);pointer-events:none}
.belt{transform-origin:0 0;animation:bhSpin 60s linear infinite}
.belt-dot{fill:#cfd4ff}
@keyframes bhSpin{to{transform:rotate(360deg)}}

/* T7.3 滚动暗隐：随进度向 --app-bg 收敛的 overlay（z1 与场景同级、DOM 在后故覆盖其上；文字 z3 在其上） */
.bh-fade{position:absolute;inset:0;z-index:1;pointer-events:none;background:var(--app-bg,#0b0d16);will-change:opacity}

/* ===== T5.4 初始页音乐播放器（T26 移至左下角，与右下角 bh-corner 形成对角呼应）；z4 在 bh-fade 之上；深浅主题各自配色 ===== */
.bh-player{position:absolute;left:5vw;bottom:8vh;z-index:4;display:flex;cursor:default;
  width:min(340px,30vw);padding:12px;border-radius:18px;
  background:transparent;border:none;box-shadow:none}
/* 初始页模式适配（不触碰组件核心样式）：面板撑满卡片宽度，歌词限高由内部 flex 布局自然滚动 */
.bh-player :deep(.gp){flex:1;min-width:0;width:100%}
.bh-player :deep(.gp-lyrics){max-height:108px}

.bh-edge{position:absolute;left:0;right:0;height:18vh;pointer-events:none;z-index:2}
.bh-edge-top{top:0;background:linear-gradient(180deg,var(--app-bg,#0b0d16) 0%,transparent 100%)}
/* 底部不虚化：去掉下缘渐隐，避免月球/星球底部被压暗（用户反馈初始页下方不应虚化） */
.bh-edge-bot{bottom:0;background:transparent}
.blog-hero.bh-light .bh-edge-top{background:linear-gradient(180deg,var(--paper,#FCFCFA) 0%,transparent 100%)}
.blog-hero.bh-light .bh-edge-bot{background:transparent}

/* ===== 需求② 入场「模糊→清晰」：整屏过渡层（z5，盖在画布/星云/太阳系/文字/角标之上）=====
   它自身不画任何颜色，只把「身后已绘制的一切」做 backdrop 模糊；动画同时收敛「模糊半径」与「不透明度」，
   于是初始页呈现「整体从模糊→对焦清晰」的连续过程，而不是原先那种「从完全透明浮现」的出现方式。
   opacity 的下降天然形成「模糊图与原图」的交叉淡化：中途 = 半模糊半清晰，过渡不会在两态之间硬切。
   动画 0.9s 播完后由模板的 @animationend 摘除本层 —— 避免留下一层常驻全屏 backdrop-filter 的无谓开销。 */
.bh-entry{position:absolute;inset:0;z-index:5;pointer-events:none;
  animation:bhEntryClear var(--dur-slow) var(--ease-soft) both}
@keyframes bhEntryClear{
  from{opacity:1;backdrop-filter:blur(14px) saturate(.86);-webkit-backdrop-filter:blur(14px) saturate(.86)}
  to{opacity:0;backdrop-filter:blur(0px) saturate(1);-webkit-backdrop-filter:blur(0px) saturate(1)}
}

/* 入场渐次动画（需求②：起点由「完全透明」改为「低透明 + 模糊」，与上面的整体渐清叠加，
   形成「由虚到实」的对焦感；各帧只改 from，to 仍交给元素自身（保留内联 transform 控制权）） */
.bh-txtin{animation:bhTxtIn var(--dur-slow) var(--ease-out) both}
@keyframes bhTxtIn{from{opacity:.42;filter:blur(7px);transform:translateY(22px)}}
.bh-txtin>*{animation:bhUp var(--dur-slow) var(--ease-out) both}
.bh-txtin>*:nth-child(1){animation-delay:.10s}
.bh-txtin>*:nth-child(2){animation-delay:.20s}
.bh-txtin>*:nth-child(3){animation-delay:.30s}
.bh-txtin>*:nth-child(4){animation-delay:.40s}
.bh-txtin>*:nth-child(5){animation-delay:.50s}
.bh-txtin>*:nth-child(6){animation-delay:.60s}
.bh-txtin>*:nth-child(7){animation-delay:.70s}
@keyframes bhUp{from{opacity:.45;transform:translateY(16px)}to{opacity:1;transform:none}}

/* ===== 跃迁退出（第23轮需求②③：总 1.6s，与 BlogView.onEnter 定时器对齐）=====
   一阶段 0~1.1s：左字+播放器左出、右字右出（纯位移，不做渐隐），同时星球聚拢成银河（时长延长以便清晰观察）
   二阶段 1.1~1.5s：银河炸开（形变由 JS galaxyBurst 驱动，粒子保持可见，不再单独淡出画布）
   三阶段 65% 起：整层渐隐至 100%，与首页三栏入场做交叉淡出（消除「白屏后突然出现」） */
.blog-hero.bh-out{--bh-exit:1.6s;animation:bhOverOut var(--bh-exit) var(--ease-out) both;pointer-events:none;cursor:default}
@keyframes bhOverOut{
  0%{opacity:1;filter:brightness(1)}
  65%{opacity:1;filter:brightness(1.3)}
  100%{opacity:0;filter:brightness(1.6);transform:scale(1.04)}
}
.blog-hero.bh-out .bh-sys{animation:bhSysOut var(--bh-exit) var(--ease-out) both}
@keyframes bhSysOut{
  0%{transform:translate(calc(-50% + var(--px,-0px)), calc(-50% + var(--py,-0px))) scale(1)}
  100%{transform:translate(calc(-50% + var(--px,-0px)), calc(-50% + var(--py,-0px))) scale(1.6);filter:blur(3px);opacity:0}
}
/* 一阶段：左字与播放器一起向左移出窗口（0.45s），右字同步向右移出。
   第18轮需求②b：文字与播放器「仅执行两侧移出」——关键帧只保留 transform，
   不做任何 opacity 变化（渐隐会让移出过程显得发虚、与需求不符） */
.blog-hero.bh-out .bh-txtin{animation:bhTxtOutL .45s var(--ease-out) both}
@keyframes bhTxtOutL{100%{transform:translateX(-58vw)}}
.blog-hero.bh-out .bh-corner{animation:bhTxtOutR .45s var(--ease-out) both}
@keyframes bhTxtOutR{100%{transform:translateX(58vw)}}
/* 播放器随左字同向左出（仅桌面；移动端居中锚点由下方媒体查询单独处理） */
.blog-hero.bh-out .bh-player{animation:bhPlayerOut .45s var(--ease-out) both}
@keyframes bhPlayerOut{to{transform:translateX(-45vw)}}
/* 二阶段：银河画布保持可见（形变由 JS galaxyBurst 驱动向外炸开），
   不再单独淡出画布——否则 0.5~0.88s 整屏只剩近白底，即「白屏」来源 */

/* 需求②：矮视口（横屏笔记本 / 小窗）下，顶部文案与左下播放器、右下简介容易相撞——
   收敛字阶与顶锚、抬高底部锚点，保证「左上文案 / 左下播放器 / 右下简介」三块始终分层不重叠 */
@media (max-height:720px) and (min-width:861px){
  .bh-txt{padding-top:9vh}
  .bh-title,.blog-hero.bh-light .bh-lmain{font-size:clamp(32px,4.4vw,52px)}
  .bh-greet,.bh-lgreet{font-size:clamp(16px,2vw,22px);margin-bottom:8px}
  .bh-badge{margin-bottom:14px;padding:5px 14px}
  .bh-deco,.bh-type{margin-top:18px}
  .bh-corner,.bh-player{bottom:5vh}
  .bh-stats{margin-top:20px}
  .bh-n{font-size:clamp(22px,2.4vw,28px)}
}

@media (max-width:860px){
  /* T27 需求①：移动端同样锚定上 1/4（padding-top 覆盖为 16vh，避免桌面 24vh 偏低）；padding 简写不得丢掉顶部锚定 */
  .bh-txt{justify-content:center;padding:16vh 4vw 0}
  .bh-txtin{text-align:center;max-width:88vw}
  .bh-type{margin-left:auto;margin-right:auto}
  .bh-deco{justify-content:center}
  /* T7.1/T6：移动端太阳系尺寸独立覆盖（86vw 已近全宽，不再放大）；left 回收至 54% 防右缘裁切 */
  .bh-sys{width:min(86vw,84vh);height:min(86vw,84vh);top:54%;left:54%}
  .bh-stats{justify-content:center}
  /* 移动端播放器底部居中悬浮（CTA/提示行已移除，无需再为其让位） */
  .bh-player{right:auto;left:50%;transform:translateX(-50%);bottom:2.5vh;width:min(320px,92vw);padding:10px;border-radius:14px}
  /* 移动端退场：播放器保持居中锚点，向下沉出屏幕（桌面是向左移出）；同样只位移不渐隐 */
  .blog-hero.bh-out .bh-player{animation:bhPlayerOutM .45s var(--ease-out) both}
  @keyframes bhPlayerOutM{to{transform:translateX(-50%) translateY(30vh)}}
  .bh-player :deep(.gp){--gs:104px;gap:10px}
  .bh-player :deep(.gp-lyrics){display:none}
}
</style>
