<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import { useAccountStore } from '@/stores/account'
import { buildBinaryEarth, buildMoon, drawBinaryEarth, type BinaryEarthPart } from './binaryEarth'
import { HERO_SEQ, HERO_RANGE } from './heroTiming'
import { createHeroCamera } from '@/composables/fx/heroCamera'   // T39：初始页 3D 视角（星球 + 文字共用同一相机）
import { fxLevel } from '@/composables/fx/quality'               // T39：低质量档降级 01 律动细节
import GalaxyPlayer from '@/components/widgets/GalaxyPlayer.vue'

const emit = defineEmits<{ (e: 'enter'): void }>()

const ui = useUiStore()
const blog = useBlogStore()
const account = useAccountStore()

// 仅博客首页信息流且未打开文章时展示
const active = computed(() => ui.mode === 'blog' && ui.blogView === 'home' && !blog.currentPost)
const isDark = computed(() => ui.theme === 'dark')
// 是否透出全局图层1壁纸（有壁纸时文字改用「暗衬底 + 亮字」以保证任何壁纸上可读）
const hasWall = computed(() => !!ui.bgImage)
// 初始页自身不再有玻璃底：Hero 整层透明，星球/银河/太阳系直接浮在页面主题底色之上，
// 深浅主题的底色由页面 .bg-base 提供（浅色冷紫 / 深色深空蓝），从根本上消除「玻璃面中性色与主题底色不符」的串味。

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

// ---- 进入进度（0~1）：唯一进度源 ----
// 滚轮 / 点击 / 键盘推进 p，再由 CSS 变量 --hp-*（逐帧写到 html）驱动
// 「文字移出 / 银河渐隐 / 三栏进入 / 顶栏落入」。之所以写到 html 而非组件根：
// Hero（Teleport 到 body）、三栏（.bv-cols）、顶栏三者没有共同近祖，html 是唯一能被它们同时继承的宿主；
// custom property 天然向下继承，各消费方无需自行绑定，也避开了每帧穿过 Vue 响应式带来的整树 diff。
const clamp01 = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v)
const sub = (v: number, a: number, b: number) => clamp01((v - a) / (b - a))

// 时间常数（秒）：滚轮要「跟手」（小）→ 停手即定格在该进度；点击要柔和收束（大）。
const TAU_FOLLOW = 0.06
const TAU_SETTLE = HERO_SEQ.total / 5.5

let p = 0                       // 当前进度
let pTarget = 0                 // 目标进度（滚轮直接累加；点击置 1）
let tau = TAU_FOLLOW
let entered = false
let frozen = false              // 打字机是否已冻结（进度离开 0 即冻结，回到 0 且未进入则恢复）
let lastWritten = -1            // 上次写出的进度（相同则跳过，省去无谓的样式重算）

// 把统一进度拆成各元素的子进度并下发；消费方见 <style> 里的 calc(var(--hp-*))
function writeProgressVars() {
  if (Math.abs(p - lastWritten) < 0.0002) return
  lastWritten = p
  const s = document.documentElement.style
  s.setProperty('--hp-text', sub(p, 0, HERO_RANGE.textOut).toFixed(4))
  s.setProperty('--hp-gfx', sub(p, HERO_RANGE.gfxStart, HERO_RANGE.gfxEnd).toFixed(4))
  s.setProperty('--hp-left', sub(p, HERO_RANGE.leftStart, HERO_RANGE.leftEnd).toFixed(4))
  s.setProperty('--hp-right', sub(p, HERO_RANGE.rightStart, HERO_RANGE.rightEnd).toFixed(4))
  s.setProperty('--hp-mid', sub(p, HERO_RANGE.midStart, HERO_RANGE.midEnd).toFixed(4))
}

// ---- 交互：进入首页 ----
// 需求②：入场「模糊→清晰」过渡层的显隐。初值为 true 触发首帧动画；
// 动画播完置 false 摘除该层（见模板）。必须显式复位——内部 CSS 动画会随 DOM 重新插入而重播，
// 本层若不跟着复位，二次进入首页时就会缺少这一层模糊过渡，与其他元素的入场不同步。
const entryClear = ref(true)
let entryTimer = 0
function armEntryClear() {
  entryClear.value = true
  window.clearTimeout(entryTimer)
  entryTimer = window.setTimeout(() => { entryClear.value = false }, 1000)
}
watch(active, (on) => { if (on) armEntryClear() }, { immediate: true })
const bgRef = ref<HTMLElement | null>(null)
const txt3d = ref<HTMLElement | null>(null)   // 3D 文字层容器（承载相机变换）
// T39 交互相机：星球 canvas 与 3D 文字层共用同一份 yaw/pitch/dist，保证「星球与文字一起转」
const cam = createHeroCamera()

// ---- T5.4 初始页音乐播放器：进入首页时淡出停止（标志位保证只触发一次） ----
interface PlayerHandle { pause(): void; fadeOutAndPause(ms?: number): Promise<void> }
const playerRef = ref<PlayerHandle | null>(null)
let playerFaded = false
function fadeOutPlayer() {
  if (playerFaded) return
  playerFaded = true
  void playerRef.value?.fadeOutAndPause(700)
}

// 点击 / 键盘：一键快速播完（进度以 TAU_SETTLE 收敛到 1）
function play() {
  if (entered) return
  tau = TAU_SETTLE
  pTarget = 1
}
// 到达终点：淡出音乐、通知父级卸载 Hero（父级随即把三栏切回默认可见——p=1 时两者数值一致，无跳变）
function commitEnter() {
  if (entered) return
  entered = true
  fadeOutPlayer()
  emit('enter')
}

function onKey(e: KeyboardEvent) {
  // 焦点在播放器内时（按钮聚焦后按空格/回车应操作播放器），不触发进入
  const tgt = e.target as HTMLElement | null
  if (tgt?.closest?.('.bh-player')) return
  if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown' || e.key === 'ArrowRight') {
    e.preventDefault(); play()
  }
}
// 滚轮：ctrl+滚轮 = 调远近（相机 dolly，不推进进入进度）；普通滚轮 = 直接累加进度并「定格」——
// 停手即停在当前进度，不回弹；滚到 1 才进入首页，滚回 0 则回到初始态。
// 灵敏度由设置项 ui.heroWheelSens 决定：滚满全程所需的滚动距离（px，越小越灵敏）。
function onWheel(e: WheelEvent) {
  if (entered) return
  e.preventDefault()
  if (e.ctrlKey) { cam.zoomBy(e.deltaY, 1); return }   // ctrl+滚轮：仅调远近
  tau = TAU_FOLLOW
  pTarget = clamp01(pTarget + e.deltaY / Math.max(120, ui.heroWheelSens || 800))
}

// ---- T39 指针交互：左键按住拖动 → 只转视角（不进入）；单击 → 进入 ----
// 用「位移阈值」区分单击与拖动：按下后位移 ≤6px 视为单击（触发进入），超过则视为拖动（抑制随后的 click）。
let downX = 0, downY = 0, moved = false
function onDown(e: PointerEvent) {
  if (e.button !== 0 || entered) return
  downX = e.clientX
  downY = e.clientY
  moved = false
  cam.beginDrag(e.clientX, e.clientY, ui.fx.heroDrag)
  const el = e.currentTarget as HTMLElement
  try { el.setPointerCapture(e.pointerId) } catch { /* 环境不支持指针捕获时静默降级 */ }
}
function onMove(e: PointerEvent) {
  const el = bgRef.value
  if (el) {
    const r = el.getBoundingClientRect()
    // 指针视差（归一化 -0.5~0.5）：由相机统一收敛，避免与拖动视角各自写 DOM
    cam.setParallax((e.clientX - r.left) / r.width - 0.5, (e.clientY - r.top) / r.height - 0.5)
  }
  if (!cam.dragging) return
  if (Math.abs(e.clientX - downX) > 6 || Math.abs(e.clientY - downY) > 6) moved = true
  cam.moveDrag(e.clientX, e.clientY)
}
function onUp(e: PointerEvent) {
  cam.endDrag()
  const el = e.currentTarget as HTMLElement
  try { if (el.hasPointerCapture?.(e.pointerId)) el.releasePointerCapture(e.pointerId) } catch { /* 同上 */ }
}
function onClick() {
  if (moved) { moved = false; return }   // 拖动转视角过 → 本次不收尾进入
  play()
}

// ---- 浅色：01 二进制·数字星球（地球→银河系，01 组成，从小到大的宇宙感）----
const cvs = ref<HTMLCanvasElement | null>(null)
let parts: BinaryEarthPart[] = []
let moonParts: BinaryEarthPart[] = []
let morph = 0                     // 银河成形进度 0（01 地球）→1（银河），直接跟随进度前段
const accent = ref('#5E5CE6')
const accent2 = ref('#5AC8FA')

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
  // 月球也由 0/1 组成：粒子数按球面密布提升（≈340 起），配合大方差字号，月面呈疏密错落的饱满观感
  moonParts = buildMoon(Math.round(340 + ui.heroFx * 1.6))
}
// 每帧生效的相机值（已含进入时「归位 + 前推」收敛），由主循环写入、draw 读取。
// 之所以不直接在 draw 里算：canvas 在渐隐后会停止重绘，而文字层仍需每帧更新 → 相机演算须独立于绘制。
let camYawEff = 0, camPitchEff = 0, camDistEff = 1
let lastPx = '', lastPy = ''       // 上次写入的视差（字符串比较，避免每帧无谓样式重算）

// 相机下发：① 进入收敛（cp: camPush→1 时视角归位 + 前推拉近）
// ② 视差 --px/--py（星云与太阳系沿用；变化才写 DOM）
// ③ 3D 文字层 transform（随相机偏航/俯仰轻微跟随，保持可读；随距离做 translateZ 景深）
function updateCamera(prog: number) {
  const st = cam.state()
  const cp = sub(prog, HERO_RANGE.camPush, 1)
  camYawEff = st.yaw * (1 - cp)
  camPitchEff = st.pitch * (1 - cp)
  camDistEff = st.dist * (1 - cp * 0.34)
  const el = bgRef.value
  if (el) {
    const px = (st.px * (1 - cp)).toFixed(1) + 'px'
    const py = (st.py * (1 - cp)).toFixed(1) + 'px'
    if (px !== lastPx) { el.style.setProperty('--px', px); lastPx = px }
    if (py !== lastPy) { el.style.setProperty('--py', py); lastPy = py }
  }
  const t3 = txt3d.value
  if (t3) {
    // 系数 0.35/0.28 为「既跟随又不过度」的观感调校值；translateZ 由距离倍率反推景深
    t3.style.transform =
      `translateZ(${((1 - camDistEff) * 140).toFixed(1)}px) ` +
      `rotateY(${(camYawEff * 0.35).toFixed(2)}deg) rotateX(${(camPitchEff * 0.28).toFixed(2)}deg)`
  }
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
  drawBinaryEarth(ctx, parts, w, h, morph, accent.value, accent2.value, 'light', {
    centerX: w * 0.60,
    centerY: h * 0.50,
    radius: Math.min(w, h) * 0.42,
    moon: true,
    moonParts,
    zoom: 0.75,
    // T39：相机三自由度（星球/月球/引力场同步旋转与缩放）
    camYaw: camYawEff,
    camPitch: camPitchEff,
    camDist: camDistEff,
    // T39：引力场形状 + 边缘渐隐（来自个性化设置，默认圆场 + 渐隐）
    fieldShape: ui.fx.fieldShape,
    fieldEdgeFade: ui.fx.fieldEdgeFade === 'on',
    // T39：01 自生律动（与音乐无关）；低质量档只保留整体呼吸
    heroPulse: ui.fx.heroPulse,
    pulseSimple: fxLevel.value === 'low',
    galaxyRot: 20,                   // 银河自转倍率：0.04*20≈0.8rad/s → 约 8s/圈
  })
}

// ---- 主循环：进度逼近 + 银河成形 + 二进制绘制 ----
// 进度用「帧率无关的指数逼近」：p += (target - p) * (1 - e^(-dt/tau))，
// tau 由交互类型切换（滚轮跟手 / 点击与吸附柔和），故滚轮可 1:1 拖动、点击仍一键快速播完。
let rafId = 0
let lastT = 0
function tick(now: number) {
  const dt = lastT ? Math.min(0.05, (now - lastT) / 1000) : 0
  lastT = now
  if (Math.abs(pTarget - p) > 0.0004) p += (pTarget - p) * (1 - Math.exp(-dt / tau))
  else p = pTarget
  // 打字机：进度离开 0 即冻结（定格欢迎语），回到 0 且未进入则恢复
  if (!frozen && p > 0.004) { frozen = true; window.clearTimeout(timer) }
  else if (frozen && p <= 0.004 && !entered) { frozen = false; typeLoop() }
  writeProgressVars()
  // 银河成形：进度前段把 01 地球 morph 到银河（直接映射，保证可拖动而非阻尼滞后）
  morph = clamp01(p / HERO_RANGE.morph)
  // T39 相机：阻尼收敛 → 进入时归位 + 前推 → 下发视差与 3D 文字层
  cam.update(dt)
  updateCamera(p)
  // 渐隐完成后画布已不可见 → 停止重绘，避免与三栏进入抢主线程造成掉帧
  if (!isDark.value && p < HERO_RANGE.gfxEnd) draw()
  // 到达终点 → 提交进入（父级卸载 Hero，三栏切回默认可见）
  if (!entered && pTarget >= 1 && p >= 1) commitEnter()
  rafId = requestAnimationFrame(tick)
}

const stars = Array.from({ length: 42 }, (_, i) => ({
  left: Math.round(Math.random() * 100),
  top: Math.round(Math.random() * 100),
  d: (Math.round(Math.random() * 16) + 6) + 's',
  dim: Math.round(Math.random() * 90 + 10),
}))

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
  // 复位进度变量：二次进入初始页（登录后 heroOnce 复位）时，避免沿用上一次遗留的 p=1 造成「一进场就已展开」
  p = 0; pTarget = 0; lastWritten = -1; writeProgressVars()
  // T39：相机同样复位（否则二次进入会沿用上轮拖动/缩放的残留视角）
  cam.reset(); lastPx = ''; lastPy = ''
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

onBeforeUnmount(() => {
  window.clearTimeout(timer)
  window.clearTimeout(entryTimer)
  window.removeEventListener('keydown', onKey)
  cancelAnimationFrame(rafId)
  ro?.disconnect()
  ro = null
  // T5.4 兜底：未经 enter 直接卸载（如中途切走）时立即停止播放
  playerRef.value?.pause()
})
</script>

<template>
  <!-- 全屏欢迎封面：Teleport 到 body，覆盖顶栏之上；与首页为「切换」关系 -->
  <Teleport to="body">
    <div v-if="active" ref="bgRef" class="blog-hero"
      :class="{ 'bh-dark': isDark, 'bh-light': !isDark, 'has-wall': hasWall }"
      @click="onClick" @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp"
      @pointercancel="onUp" @wheel="onWheel">
      <!-- 初始页不再有玻璃底——星球/银河/太阳系直接浮在页面主题底色之上（浅色冷紫 / 深色深空蓝） -->

      <!-- 浅色：01 二进制·数字星球（地球→银河系）主体画布 -->
      <canvas v-if="!isDark" ref="cvs" class="bh-binary" aria-hidden="true"></canvas>

      <!-- 深色：星尘 + 星云 + 太阳系。星尘包一层容器承载「随进度渐隐」，
           避免用 !important 覆盖星星自身的闪烁动画与随机亮度（否则静态时亮度会被抹平） -->
      <template v-else>
        <div class="bh-stars" aria-hidden="true">
          <span v-for="(s, i) in stars" :key="'s' + i" class="bh-star"
            :style="{ left: s.left + '%', top: s.top + '%', animationDuration: s.d, opacity: s.dim / 100 }"></span>
        </div>
        <div class="bh-neb bh-n1"></div>
        <div class="bh-neb bh-n2"></div>
      </template>

      <!-- .bh-txt 仅作 perspective 容器；.bh-3d 承载相机变换（T39 3D 文字层）；
           进入时仍由 CSS 让左字左移、右字右移并淡出 -->
      <div class="bh-txt">
        <div class="bh-3d" ref="txt3d">
        <div class="bh-txtin">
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
        <!-- T26：简介语 + 数据统计移到右下角（与左下角播放器对角呼应）；进入时随右字向右移出。
             外层 .bh-corner 承载「随进度右移淡出」，内层 .bh-corner-in 承载入场上浮动画——
             两者分离，避免关键帧动画（fill:both）长期压制进度驱动的 opacity/transform。 -->
        <div class="bh-corner">
          <div class="bh-corner-in">
            <p class="bh-bio">精选自博主的公开文章与收藏，<br /><b>一处沉淀，多形态绽放</b>。</p>
            <div class="bh-stats">
              <div v-for="s in stats" :key="s.l" class="bh-s">
                <div class="bh-n">{{ s.n }}</div>
                <div class="bh-l">{{ s.l }}</div>
              </div>
            </div>
          </div>
        </div>
        </div>
      </div>

      <!-- 深色：太阳系 -->
      <div v-if="isDark" class="bh-sys">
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

      <!-- T5.4 初始页星系音乐播放器：左下角毛玻璃悬浮卡。初始态持续播放；进入时随银河一并淡出。
           stop 冒泡：点击/滚轮操作播放器不得误触发 hero 进入 -->
      <div class="bh-player" @click.stop @pointerdown.stop @wheel.stop>
        <GalaxyPlayer ref="playerRef" hero />
      </div>

      <!-- 入场「模糊→清晰」过渡层（整屏、盖在画布/星云/太阳系/文字/角标之上）：
           以 backdrop-filter 模糊其身后的一切，动画把模糊半径收回 0 并淡出 —— 初始页于是「整体从模糊对焦清晰」。
           动画播完由 @animationend 摘除本层，避免常驻一层全屏 backdrop-filter 的持续开销。 -->
      <div v-if="entryClear" class="bh-entry" aria-hidden="true" @animationend="entryClear = false"></div>

      <div class="bh-edge bh-edge-top"></div>
      <div class="bh-edge bh-edge-bot"></div>
    </div>
  </Teleport>
</template>

<style scoped>
/* ===== 全屏覆盖层：铺满视口、盖过顶栏（z6）。自身完全透明，主题底色由页面 .bg-base 提供；
   深/浅两套文字令牌由主题类（bh-dark / bh-light）切换。 ===== */
/* user-select:none：初始页整屏可按住左键拖动转视角，若不屏蔽选中，拖动会顺带框选到文字，
   出现整片高亮；初始页文字只作展示，无选中需求，故整层禁用文本选择。 */
.blog-hero{--px:0px;--py:0px;position:fixed;inset:0;z-index:60;overflow:hidden;cursor:pointer;
  user-select:none;-webkit-user-select:none}

/* 需求②：文字对比度令牌——深色主题用暗色投影、浅色主题用白描边 + 冷灰投影，
   让文字在任何衬底（含调到最透后露出的壁纸）上都能与底面拉开层次。 */
.blog-hero.bh-dark{--hero-tshadow:0 1px 0 rgba(255,255,255,.16),0 2px 4px rgba(4,6,14,.55),0 12px 30px rgba(4,6,14,.34);--hero-glow:0 2px 10px rgba(4,6,14,.50);
  --hero-hi:color-mix(in srgb,var(--brand-2) 24%,#fff);--hero-mid:color-mix(in srgb,var(--brand) 42%,var(--brand-2));
  --hero-sec:color-mix(in srgb,var(--brand-2) 58%,#cfd8ff);
  --hero-3d:drop-shadow(0 1px 0 rgba(255,255,255,.30)) drop-shadow(0 2px 2px rgba(0,0,0,.45)) drop-shadow(0 12px 26px rgba(0,0,0,.42)) saturate(1.16)}
.blog-hero.bh-light{--hero-tshadow:0 1px 0 rgba(255,255,255,.95),0 2px 4px rgba(26,28,44,.24),0 10px 26px rgba(26,28,44,.18);--hero-glow:0 1px 3px rgba(40,40,60,.32);
  --hero-hi:color-mix(in srgb,var(--brand-2) 18%,#fff);--hero-mid:color-mix(in srgb,var(--brand) 46%,var(--brand-2));
  --hero-sec:color-mix(in srgb,var(--brand) 72%,#33334a);
  --hero-3d:drop-shadow(0 1px 0 rgba(255,255,255,.95)) drop-shadow(0 2px 3px rgba(26,28,44,.28)) drop-shadow(0 10px 20px rgba(26,28,44,.20)) saturate(1.16)}

.bh-binary{position:absolute;inset:0;width:100%;height:100%;z-index:1}

/* 深色星尘容器：承载随进度渐隐；星星自身保留闪烁动画与随机亮度（内联 opacity） */
.bh-stars{position:absolute;inset:0;pointer-events:none}
.bh-star{position:absolute;width:2px;height:2px;border-radius:50%;background:#cfd4ff;
  box-shadow:0 0 4px 1px rgba(200,210,255,.45);animation:bhTw 3.2s ease-in-out infinite}
@keyframes bhTw{0%,100%{opacity:var(--o,.5)}50%{opacity:1}}

.bh-neb{position:absolute;border-radius:50%;filter:blur(80px);pointer-events:none;mix-blend-mode:screen;transition:transform var(--dur-mid) ease}
.bh-n1{width:640px;height:640px;left:-160px;top:-120px;background:radial-gradient(circle,color-mix(in srgb,var(--brand) 34%,transparent),transparent 70%);transform:translate(var(--px,-0px), var(--py,-0px)) scale(1.06)}
.bh-n2{width:560px;height:560px;right:-140px;bottom:-120px;background:radial-gradient(circle,color-mix(in srgb,var(--brand-3) 26%,transparent),transparent 70%);transform:translate(calc(var(--px,-0px) * -1), calc(var(--py,-0px) * -1))}

/* 文字锚点：整体向右上偏移，与偏右的地球构成更匀称的对角构图。
   T39：.bh-txt 退化为「perspective 容器 + 层级」，原 flex 布局与内边距移交 .bh-3d（相机变换层） */
.bh-txt{position:absolute;inset:0;z-index:3;perspective:1100px}
/* T39 3D 文字层：承载相机变换（rotateY/rotateX/translateZ，由 BlogHero 逐帧写入）。
   preserve-3d 让内部文字保持立体；will-change 提升为独立合成层，变换不引发整树重排。 */
.bh-3d{position:absolute;inset:0;display:flex;align-items:flex-start;justify-content:flex-start;
  padding-left:clamp(56px,8vw,156px);padding-right:clamp(20px,4vw,60px);padding-top:14vh;
  transform-style:preserve-3d;will-change:transform}
/* 有壁纸·浅色主题 → 「暗衬底 + 亮文字」方案：壁纸明暗不可预知，改用亮字 + 暗投影保证可读 */
.blog-hero.has-wall.bh-light{--hero-tshadow:0 1px 0 rgba(255,255,255,.14),0 2px 4px rgba(4,6,14,.55),0 12px 28px rgba(4,6,14,.42);
  --hero-3d:drop-shadow(0 1px 0 rgba(255,255,255,.18)) drop-shadow(0 2px 3px rgba(0,0,0,.55)) drop-shadow(0 12px 26px rgba(0,0,0,.45)) saturate(1.16)}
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
/* T27 需求①：字阶和谐化——主标题收敛，引导语微升，缩小标题与辅助字间的跳跃 */
.bh-title{font-size:clamp(40px,6vw,74px);font-weight:900;letter-spacing:-3px;line-height:1.04;margin:0}
.bh-greet{display:block;font-size:clamp(19px,2.6vw,28px);font-weight:700;color:var(--hero-sec);letter-spacing:0;margin-bottom:14px}
/* 主名字：品牌渐变字（白→相近色系流动），后缀保持次级色，形成主副层级 */
.bh-name{background:linear-gradient(115deg,var(--hero-hi) 15%,var(--hero-mid) 58%,var(--brand-3) 98%);
  -webkit-background-clip:text;background-clip:text;color:transparent;
  filter:var(--hero-3d);white-space:nowrap}
/* 浅色：极简问候（小字引导 + 大字博客名），与地球重叠；投影创造字浮于星球前的景深 */
.bh-lname{display:block;margin:0 0 6px}
.bh-lgreet{display:block;font-size:clamp(19px,2.6vw,28px);font-weight:700;letter-spacing:0;color:var(--hero-sec);margin-bottom:12px}
.bh-lmain{display:block;font-size:clamp(40px,6vw,74px);font-weight:900;letter-spacing:-3px;color:var(--ink,#23232b);
  text-shadow:0 1px 0 rgba(255,255,255,.6),0 14px 34px rgba(30,30,40,.14)}
.blog-hero.bh-light .bh-lmain{font-size:clamp(40px,6vw,74px);letter-spacing:-3px;white-space:nowrap;
  background:linear-gradient(115deg,var(--brand) 12%,var(--hero-mid) 58%,color-mix(in srgb,var(--brand-3) 55%,var(--brand-2)) 100%);
  -webkit-background-clip:text;background-clip:text;color:transparent;text-shadow:none;
  filter:var(--hero-3d)}
.bh-suffix{font-style:normal;font-size:.9em;font-weight:600;letter-spacing:0;margin-left:.1em;
  color:var(--hero-sec);text-shadow:none}
.blog-hero.bh-light .bh-suffix{color:var(--hero-sec)}
.bh-type{font-size:clamp(17px,2.2vw,25px);font-weight:600;color:color-mix(in srgb,var(--brand-2) 16%,var(--ink,#e8ecff));line-height:1.75;min-height:1.75em;margin:30px 0 0;max-width:46ch}
.blog-hero.bh-light .bh-type{color:color-mix(in srgb,var(--brand) 22%,var(--ink,#46464f));font-weight:600;font-size:clamp(17px,2.2vw,25px)}
.bh-badge,.bh-greet,.bh-lgreet,.bh-type,.bh-bio,.bh-n,.bh-l{text-shadow:var(--hero-tshadow)}
.bh-cursor{display:inline-block;width:2px;height:1em;background:var(--brand);vertical-align:-2px;margin-left:3px;animation:bhBlink 1.05s steps(1) infinite}
@keyframes bhBlink{0%,44%{opacity:1}45%,100%{opacity:0}}
.bh-deco{display:flex;align-items:center;gap:12px;margin:20px 0 0;user-select:none}
.bh-dec{height:1px;width:46px;flex-shrink:0;background:linear-gradient(90deg,transparent,color-mix(in srgb,var(--brand) 58%,transparent))}
.bh-deco .bh-dec:last-child{background:linear-gradient(90deg,color-mix(in srgb,var(--brand) 58%,transparent),transparent)}
.bh-dec-star{width:8px;height:8px;flex-shrink:0;transform:rotate(45deg);border-radius:2px;
  background:linear-gradient(135deg,var(--brand-2),var(--brand-3));
  box-shadow:0 0 10px color-mix(in srgb,var(--brand) 42%,transparent)}
.bh-bio{font-size:clamp(14px,1.5vw,16px);color:var(--hero-sec);line-height:1.9;margin:16px 0 0}
.bh-bio b{color:var(--ink,#fff);font-weight:700}
.bh-stats{display:flex;gap:30px;margin-top:34px}
/* T26：简介语 + 数据统计右下角落位（对角呼应左下角播放器），右对齐排版 */
.bh-corner{position:absolute;right:5vw;bottom:8vh;z-index:3}
/* 内层承载「入场自下浮入」（关键帧 fill:both 会长期压制 opacity/transform，故与进度驱动的外层分离） */
.bh-corner-in{display:flex;flex-direction:column;align-items:flex-end;text-align:right;max-width:min(320px,60vw);
  animation:bhCornerIn var(--dur-slow) var(--ease-out) both;animation-delay:.4s}
@keyframes bhCornerIn{from{opacity:.45;filter:blur(6px);transform:translateY(16px)}}
.bh-corner .bh-bio{margin:0}
.bh-corner .bh-stats{margin:18px 0 0}
.bh-n{font-size:clamp(26px,3vw,36px);font-weight:800;letter-spacing:-1px;color:color-mix(in srgb,var(--brand-2) 20%,var(--ink,#fff))}
.bh-l{font-size:clamp(12px,1.2vw,13px);color:color-mix(in srgb,var(--brand-2) 40%,var(--ink-3,#a5a9dd));margin-top:3px;letter-spacing:1.4px}

/* 深色太阳系（精简辉光，弱化杂色）；T7.1 放大并右移，让银河与文字形成更饱满的对角构图。
   进入时随 --hp-gfx 放大 + 虚化 + 淡出，避免单纯淡出显得平 */
.bh-sys{position:absolute;left:60%;top:50%;width:min(88vh,74vw);height:min(88vh,74vw);z-index:1;
  transform:translate(calc(-50% + var(--px,-0px)), calc(-50% + var(--py,-0px))) scale(calc(1 + .6 * var(--hp-gfx,0)));
  opacity:calc(.96 * (1 - var(--hp-gfx,0)));
  filter:blur(calc(3px * var(--hp-gfx,0)))}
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

/* ===== T5.4 初始页音乐播放器（左下角，与右下角 bh-corner 对角呼应）；z4；深浅主题各自配色 ===== */
.bh-player{position:absolute;left:5vw;bottom:8vh;z-index:4;display:flex;cursor:default;
  width:min(340px,30vw);padding:12px;border-radius:18px;
  background:transparent;border:none;box-shadow:none}
.bh-player :deep(.gp){flex:1;min-width:0;width:100%}
.bh-player :deep(.gp-lyrics){max-height:108px}

.bh-edge{position:absolute;left:0;right:0;height:18vh;pointer-events:none;z-index:2}
/* 常规态不铺色：旧版此处用中性底色在顶部铺一条 18vh 渐变，与页面实际底色不符（浅色冷紫 / 深色深空蓝），
   会显出一条与周围色调不符的「黑灰」横带（用户反馈）。顶部收边交给文字自身立体字阴影即可。 */
.bh-edge-top{top:0;background:transparent}
/* 底部不虚化：去掉下缘渐隐，避免月球/星球底部被压暗 */
.bh-edge-bot{bottom:0;background:transparent}

/* ===== 入场「模糊→清晰」：整屏过渡层（z5）=====
   它自身不画任何颜色，只把「身后已绘制的一切」做 backdrop 模糊；动画同时收敛模糊半径与不透明度。
   动画 0.9s 播完后由模板的 @animationend 摘除本层 —— 避免留下一层常驻全屏 backdrop-filter 的开销。 */
.bh-entry{position:absolute;inset:0;z-index:5;pointer-events:none;
  animation:bhEntryClear var(--dur-slow) var(--ease-soft) both}
@keyframes bhEntryClear{
  from{opacity:1;backdrop-filter:blur(14px) saturate(.86);-webkit-backdrop-filter:blur(14px) saturate(.86)}
  to{opacity:0;backdrop-filter:blur(0px) saturate(1);-webkit-backdrop-filter:blur(0px) saturate(1)}
}

/* 入场渐次动画：整屏「模糊→清晰」由 .bh-entry 层承担，此处仅逐项上浮，形成由虚到实的层次感。
   注意：.bh-txtin 自身不挂关键帧动画——它的 transform 交由进度驱动，避免两者抢占同一 transform。 */
.bh-txtin>*{animation:bhUp var(--dur-slow) var(--ease-out) both}
.bh-txtin>*:nth-child(1){animation-delay:.10s}
.bh-txtin>*:nth-child(2){animation-delay:.20s}
.bh-txtin>*:nth-child(3){animation-delay:.30s}
.bh-txtin>*:nth-child(4){animation-delay:.40s}
.bh-txtin>*:nth-child(5){animation-delay:.50s}
.bh-txtin>*:nth-child(6){animation-delay:.60s}
.bh-txtin>*:nth-child(7){animation-delay:.70s}
@keyframes bhUp{from{opacity:.45;transform:translateY(16px)}to{opacity:1;transform:none}}

/* ===== 进入首页：进度驱动（--hp-* 由 BlogHero 逐帧写入 html，Hero / 三栏 / 顶栏共用）=====
   每个元素把自己的子进度（0~1）映射为位移/透明度；p=0 时全部为恒等态，故无需额外的开关类。
   用 calc() 直接算，走合成器（transform/opacity），不产生逐帧主线程重排。 */
.blog-hero .bh-txtin{
  opacity:calc(1 - var(--hp-text,0));
  transform:translateX(calc(-58vw * var(--hp-text,0)))}
.blog-hero .bh-corner{
  opacity:calc(1 - var(--hp-text,0));
  transform:translateX(calc(58vw * var(--hp-text,0)))}
/* 图形渐隐：画布/星尘容器/星云/播放器统一随 --hp-gfx 淡出 */
.blog-hero .bh-binary,
.blog-hero .bh-stars,
.blog-hero .bh-neb,
.blog-hero .bh-player{opacity:calc(1 - var(--hp-gfx,0))}

/* 需求②：矮视口（横屏笔记本 / 小窗）下，顶部文案与左下播放器、右下简介容易相撞——
   收敛字阶与顶锚、抬高底部锚点，保证三块始终分层不重叠 */
@media (max-height:720px) and (min-width:861px){
  .bh-3d{padding-top:9vh}
  .bh-title,.blog-hero.bh-light .bh-lmain{font-size:clamp(32px,4.4vw,52px)}
  .bh-greet,.bh-lgreet{font-size:clamp(16px,2vw,22px);margin-bottom:8px}
  .bh-badge{margin-bottom:14px;padding:5px 14px}
  .bh-deco,.bh-type{margin-top:18px}
  .bh-corner,.bh-player{bottom:5vh}
  .bh-stats{margin-top:20px}
  .bh-n{font-size:clamp(22px,2.4vw,28px)}
}

@media (max-width:860px){
  /* T27 需求①：移动端同样锚定上 1/4；padding 简写不得丢掉顶部锚定 */
  .bh-3d{justify-content:center;padding:16vh 4vw 0}
  .bh-txtin{text-align:center;max-width:88vw}
  .bh-type{margin-left:auto;margin-right:auto}
  .bh-deco{justify-content:center}
  /* T7.1/T6：移动端太阳系尺寸独立覆盖；left 回收至 54% 防右缘裁切 */
  .bh-sys{width:min(86vw,84vh);height:min(86vw,84vh);top:54%;left:54%}
  .bh-stats{justify-content:center}
  /* 移动端播放器底部居中悬浮 */
  .bh-player{right:auto;left:50%;transform:translateX(-50%);bottom:2.5vh;width:min(320px,92vw);padding:10px;border-radius:14px}
  .bh-player :deep(.gp){--gs:104px;gap:10px}
  .bh-player :deep(.gp-lyrics){display:none}
}
</style>