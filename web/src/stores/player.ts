// 播放器数据层（第29轮 n3）：音乐播放的唯一数据源（Pinia store）。
// GalaxyPlayer（hero/侧栏）、PlayerPanel（弹出播放器）以及未来扩展（歌词面板、场景联动）
// 一律经由本 store 的状态与 action 读写，视图组件不持有音频状态。
// 行为要点：
// - 单例 <audio> 常驻 store：视图卸载不中断播放（弹出播放器/重新打开 widget 可继续控制）。
// - Web Audio 频谱 graph 懒初始化（play() 手势链路内激活），rAF 可视化引擎自驱、空闲自停。
// - ui.heroMusic 为初始页个性化偏好（单向消费）：store 读取音量/循环/曲目，不反向写回。
import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { http } from '@/api/client'
import { currentIndex, parseLrc } from '@/utils/lrc'
import type { LrcLine } from '@/utils/lrc'
import { setMusicBeat } from '@/blog/musicBeat'   // T24b：全局律动信号（初始页月球随节奏微跳）
import { useUiStore } from './ui'

export interface MusicTrack {
  id: string | number
  name: string
  url: string
  artist?: string | null
  album?: string | null
  lrc?: string | null                 // LRC 歌词全文；null = 纯音乐
}
interface MusicResp { tracks: MusicTrack[] }

// 后端返回的 url 形如 /api/...；做前缀兜底，避免部署路径差异导致 404
function norm(u: string): string {
  return /^(https?:|data:)/.test(u) || u.startsWith('/api') ? u : `/api${u.startsWith('/') ? '' : '/'}${u}`
}

export const usePlayerStore = defineStore('player', () => {
  // ---- 曲目与播放状态 ----
  const tracks = ref<MusicTrack[]>([])
  const cur = ref(0)                    // 当前曲目下标
  const loaded = ref(false)             // /music 请求是否已完成（成败均置位）
  const current = computed(() => tracks.value[cur.value] || null)
  const t = ref(0)                      // 当前播放秒数（timeupdate 驱动）
  const duration = ref(0)               // 当前曲目总时长（loadedmetadata 驱动）
  const playing = ref(false)
  const needClick = ref(false)          // 自动播放被浏览器策略拦截 → 「点击播放」提示态
  const vol = ref(80)                   // 音量 0-100
  const mode = ref<'list' | 'single'>('list')   // 循环模式：列表循环 / 单曲循环

  // ---- 歌词：lrc 全文随清单返回，本地解析 ----
  const lines = ref<LrcLine[]>([])
  const curIdx = computed(() => currentIndex(lines.value, t.value))
  watch(current, (tr) => {
    t.value = 0
    duration.value = 0
    lines.value = tr?.lrc ? parseLrc(tr.lrc) : []
  }, { immediate: true })

  // ---- 单例 <audio>：store 内唯一音频元素，切换曲目复用不重建 ----
  let audio: HTMLAudioElement | null = null
  let curSrc = ''                       // 已装载的源（同曲目恢复播放不重置进度）
  function ensureEl(): HTMLAudioElement | null {
    if (audio) return audio
    try { audio = new Audio() } catch { return null }
    audio.addEventListener('play', () => { playing.value = true; needClick.value = false })
    audio.addEventListener('pause', () => { playing.value = false; setMusicBeat(0) })   // T24b 暂停即清零律动
    audio.addEventListener('timeupdate', () => { t.value = audio?.currentTime || 0 })
    audio.addEventListener('loadedmetadata', () => { duration.value = audio?.duration || 0 })
    audio.addEventListener('ended', () => {
      // 单曲循环由 loop 属性处理（不触发 ended）；列表循环自动切下一曲并继续播放
      if (mode.value === 'single' || !tracks.value.length) return
      cur.value = (cur.value + 1) % tracks.value.length
      play()
    })
    return audio
  }

  // ---- 播放控制（数据接口）----
  async function play() {
    const el = ensureEl()
    const tr = current.value
    if (!el || !tr) return
    ensureAudioGraph()
    el.loop = mode.value === 'single'
    el.volume = vol.value / 100
    const src = norm(tr.url)
    if (curSrc !== src) { curSrc = src; el.src = src }
    try {
      await el.play()
      started = true
      needClick.value = false
    } catch {
      needClick.value = true
    }
  }
  function pause() { audio?.pause() }
  function togglePlay() { playing.value ? pause() : play() }
  function step(d: number) {
    const n = tracks.value.length
    if (!n) return
    cur.value = (cur.value + d + n) % n
  }
  function select(i: number) {
    const n = tracks.value.length
    if (!n) return
    cur.value = ((i % n) + n) % n     // 绝对选择：watch(cur) 在播放中无缝续播
  }
  // 弹出播放器曲目行点选：未在播放时点选即播放；播放中由 watch(cur) 无缝续播
  function pick(i: number) {
    select(i)
    if (!playing.value) play()
  }
  function toggleMode() { mode.value = mode.value === 'list' ? 'single' : 'list' }
  function seek(sec: number) {
    const el = ensureEl()
    if (!el || !Number.isFinite(sec)) return
    const max = Number.isFinite(el.duration) ? el.duration : 0
    el.currentTime = Math.max(0, Math.min(max, sec))
    t.value = el.currentTime
  }

  // 播放中音量渐变到 0 后暂停（初始页滚动离场时调用），随后恢复音量供下次播放
  async function fadeOutAndPause(ms = 700) {
    const el = ensureEl()
    if (!el || el.paused) return
    const from = el.volume
    const t0 = performance.now()
    await new Promise<void>((res) => {
      const stepFn = (now: number) => {
        const k = Math.min(1, (now - t0) / Math.max(1, ms))
        el.volume = Math.max(0, from * (1 - k))
        if (k < 1) requestAnimationFrame(stepFn)
        else res()
      }
      requestAnimationFrame(stepFn)
    })
    el.pause()
    el.volume = vol.value / 100
  }

  // ---- 曲目清单（GET /api/music，幂等：多视图并发调用只发一次请求）----
  let inflight: Promise<void> | null = null
  function ensureTracks(): Promise<void> {
    if (loaded.value) return Promise.resolve()
    if (!inflight) {
      inflight = (async () => {
        try {
          const r = await http.get<MusicResp>('/music')
          tracks.value = Array.isArray(r?.tracks) ? r.tracks : []
        } catch {
          tracks.value = []              // 请求失败与空清单同样显示「暂无曲目」
        }
        loaded.value = true
        inflight = null
      })()
    }
    return inflight
  }

  // ---- 初始页个性化（单向消费 ui.heroMusic）：音量/循环/曲目定位 ----
  function applyHeroMusic() {
    const m = useUiStore().heroMusic
    vol.value = Math.max(0, Math.min(100, Math.round(m.volume)))
    mode.value = m.loop === 'one' ? 'single' : 'list'
    if (m.track) {
      const i = tracks.value.findIndex((x) => String(x.id) === m.track)
      if (i >= 0 && i !== cur.value) cur.value = i   // watch(cur) 在播放中无缝续播
    }
  }
  // 个性化配置实时应用：设置面板改动即时生效（全局同一播放器，无需区分视图）
  watch(() => useUiStore().heroMusic, () => applyHeroMusic(), { deep: true })

  // ---- 自动播放尝试：本次会话仅首次生效（视图切换重挂载不打扰）；开关门控由调用方决定 ----
  let started = false                   // 本次页面会话是否已成功开播过
  function tryAutoplay(force = false) {
    if (!tracks.value.length || playing.value) return
    if (!force && started) return
    play()                              // 被拦截则转「点击播放」提示态
  }

  // ---- 音量/循环/切曲联动 ----
  watch(vol, (v) => { if (audio) audio.volume = v / 100 })
  watch(mode, (m) => { if (audio) audio.loop = m === 'single' })
  watch(cur, () => { if (playing.value) play() })   // 手动切曲时若在播放则无缝续播

  // ---- 星系旋转 + 音频可视化：单 rAF 驱动；播放加速 / 暂停指数减速至停止 ----
  const angle = ref(0)                  // 主环（太阳系 / 01 星系）
  const angle2 = ref(0)                 // 装饰带（反向慢速）
  const BASE_SPD = 22                   // 播放中角速度（度/秒）
  let speed = 0
  let rafId = 0
  let lastTs = 0

  // ---- Web Audio 频谱（B2）：AudioContext + AnalyserNode 懒初始化，play() 手势链路内激活 ----
  // 响度柱状（B4）与纯音乐 5×5 律动网格（B3）共用同一份频率数据
  const BARS = 24                                       // 柱状图柱数
  const barAmp = ref<number[]>(new Array(BARS).fill(0))
  const gridAmp = ref<number[]>(new Array(25).fill(0))  // 5×5 律动网格振幅（行优先）
  let audioCtx: AudioContext | null = null
  let analyser: AnalyserNode | null = null
  let freqData: Uint8Array<ArrayBuffer> | null = null
  let beatEnv = 0                       // T24b 律动包络：即时上升/指数缓落

  function ensureAudioGraph() {
    if (audioCtx) {
      if (audioCtx.state === 'suspended') audioCtx.resume().catch(() => {})
      return
    }
    try {
      const AC = window.AudioContext
        || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
      if (!AC) return
      const el = ensureEl()
      if (!el) return
      const ctx = new AC()
      const src = ctx.createMediaElementSource(el)
      const an = ctx.createAnalyser()
      an.fftSize = 256
      an.smoothingTimeConstant = 0.8
      src.connect(an)
      an.connect(ctx.destination)      // 元素接入 graph 后必须回连 destination 才出声
      audioCtx = ctx
      analyser = an
      freqData = new Uint8Array(an.frequencyBinCount)
    } catch { /* 初始化失败：可视化降级为静止（不影响播放） */ }
  }

  // 频段 [lo,hi) bin 平均值 → 归一化 0..1
  function bandAvg(lo: number, hi: number): number {
    if (!analyser || !freqData) return 0
    const a = Math.max(0, Math.min(freqData.length - 1, lo))
    const b = Math.max(a + 1, Math.min(freqData.length, hi))
    let s = 0
    for (let i = a; i < b; i++) s += freqData[i]
    return s / ((b - a) * 255)
  }

  // 可视化更新：目标值即时上升、指数缓落（柱状上升动画 + 网格律动）
  function updateVis() {
    const decay = 0.86
    const arr = barAmp.value
    for (let i = 0; i < BARS; i++) {
      const lo = 2 + Math.round((i / BARS) * 96)
      const hi = 2 + Math.round(((i + 1) / BARS) * 96)
      const tgt = Math.min(1, Math.pow(bandAvg(lo, Math.max(hi, lo + 1)), 1.25) * 1.2)
      arr[i] = tgt > arr[i] ? tgt : arr[i] * decay + tgt * 0.14
      if (arr[i] < 0.004) arr[i] = 0
    }
    const g = gridAmp.value
    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 5; c++) {
        const d = Math.max(Math.abs(r - 2), Math.abs(c - 2))  // 环距：0 中心 / 1 中环 / 2 外环
        const off = (r * 5 + c) % 5
        // 第29轮需求①：低频居中（鼓点/贝斯在视觉中心），中环中音，外环高音
        const raw = d === 0 ? bandAvg(2 + off, 15)            // 中心 = 低音
          : d === 1 ? bandAvg(20 + off * 6, 52)               // 中环 = 中音
            : bandAvg(72 + off, 112)                          // 外环 = 高音
        const tgt = Math.min(1, raw * 1.25)
        const j = r * 5 + c
        g[j] = tgt > g[j] ? tgt : g[j] * decay + tgt * 0.14
      }
    }
  }
  function visIdle(): boolean {
    for (const v of barAmp.value) if (v > 0.01) return false
    for (const v of gridAmp.value) if (v > 0.01) return false
    return true
  }

  function tick(ts: number) {
    const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0
    lastTs = ts
    speed += ((playing.value ? BASE_SPD : 0) - speed) * Math.min(1, dt * 2.2)
    if (analyser && playing.value && freqData) {
      analyser.getByteFrequencyData(freqData)
      // T24b：低频（鼓点/贝斯）能量 → 全局律动信号；即时上升、指数缓落避免抖动
      beatEnv = Math.max(Math.min(1, bandAvg(2, 15) * 1.4), beatEnv * 0.88)
      setMusicBeat(beatEnv)
    } else if (freqData) freqData.fill(0)
    updateVis()
    if (!playing.value && speed < 0.02 && visIdle()) { speed = 0; rafId = 0; return }
    angle.value = (angle.value + speed * dt) % 360
    angle2.value = (angle2.value - speed * 0.4 * dt + 360) % 360
    rafId = requestAnimationFrame(tick)
  }
  function ensureSpin() { if (!rafId) { lastTs = 0; rafId = requestAnimationFrame(tick) } }
  watch(playing, ensureSpin)

  return {
    // 状态（数据接口）
    tracks, cur, loaded, current, t, duration, playing, needClick, vol, mode,
    lines, curIdx, gridAmp, barAmp, angle, angle2,
    // 控制接口
    ensureTracks, applyHeroMusic, tryAutoplay,
    play, pause, togglePlay, step, select, pick, toggleMode, seek, fadeOutAndPause,
  }
})
