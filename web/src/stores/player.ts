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
import { musicAccountApi } from '@/api/musicAccount'
import { loadMusicSource, saveMusicSource, sameMusicSource } from '@/utils/musicSource'
import type { MusicSource } from '@/utils/musicSource'
import { currentIndex, parseLrcBilingual } from '@/utils/lrc'
import type { LrcLine } from '@/utils/lrc'
import { useUiStore } from './ui'

export interface MusicTrack {
  id: string | number
  name: string
  url: string                         // 本地曲目＝同源文件地址；账号曲目＝播放时回填的同源代理地址
  artist?: string | null
  album?: string | null
  cover?: string | null               // 专辑封面（账号曲目由上游回传；缺失时由 TrackCover 生成兜底封面）
  lrc?: string | null                 // LRC 歌词全文；null = 未取到（账号曲目按需懒取，纯音乐始终 null）
  // ---- 账号歌单队列专用（第 42 轮）----
  hash?: string                       // 上游文件 hash（懒解析播放地址用）
  audioId?: string                    // 上游 album_audio_id
  duration?: number                   // 上游时长（秒）；歌词检索需用
  playable?: boolean                  // 已知不可播放（VIP/加密音源）→ 自动跳过
}

// 频段聚合信号：低/中/高/综合响度/节拍包络（均 0..1）。
// 供前端特效层（星河 / 音域 / 歌词脉冲）统一消费，避免各特效重复划分频段。
export interface PlayerSignals {
  bass: number
  mid: number
  high: number
  level: number
  beat: number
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
  const curErr = ref('')                // 当前曲目不可播放的原因（VIP/版权受限/网络）；空串＝无异常
  const vol = ref(80)                   // 音量 0-100
  const mode = ref<'list' | 'single'>('list')   // 循环模式：列表循环 / 单曲循环
  // 播放来源（第 42 轮）：本地曲目 / 账号歌单；由音乐组件配置写入并本地持久化
  const source = ref<MusicSource>(loadMusicSource())

  // ---- 歌词：lrc 全文随清单返回，本地解析 ----
  const lines = ref<LrcLine[]>([])
  const curIdx = computed(() => currentIndex(lines.value, t.value))
  let failStreak = 0                    // 连续播放失败计数：达一轮即停，防「无限切歌」
  watch(current, (tr) => {
    t.value = 0
    duration.value = 0
    lines.value = tr?.lrc ? parseLrcBilingual(tr.lrc) : []
    failStreak = 0
    void ensureLyric(tr)
  }, { immediate: true })

  // ---- 单例 <audio>：store 内唯一音频元素，切换曲目复用不重建 ----
  let audio: HTMLAudioElement | null = null
  let curSrc = ''                       // 已装载的源（同曲目恢复播放不重置进度）
  function ensureEl(): HTMLAudioElement | null {
    if (audio) return audio
    try { audio = new Audio() } catch { return null }
    audio.addEventListener('play', () => { playing.value = true; needClick.value = false })
    audio.addEventListener('pause', () => { playing.value = false })   // T39：初始页不再消费音乐律动，仅维护播放态
    audio.addEventListener('timeupdate', () => {
      t.value = audio?.currentTime || 0
      // 确有声音输出（进度在走）＝本曲可播：清掉失败计数与提示，避免历史失败影响后续曲目
      if ((audio?.currentTime || 0) > 1) { failStreak = 0; curErr.value = '' }
    })
    audio.addEventListener('loadedmetadata', () => { duration.value = audio?.duration || 0 })
    // 媒体加载失败（源不可达 / VIP 无音源 / 类型不支持）：顺延下一曲，避免「静默无声」。
    // 注意：切换来源时 resetAudioElement 会把 src 置空，这一动作本身也会触发一次 error；那不是播放失败。
    audio.addEventListener('error', () => {
      if (!audio?.getAttribute('src')) return
      onTrackError()
    })
    audio.addEventListener('ended', () => {
      // 单曲循环由 loop 属性处理（不触发 ended）；列表循环自动切下一曲并继续播放
      if (mode.value === 'single' || !tracks.value.length) return
      const d = audio?.duration
      if (!d || !Number.isFinite(d) || d < 1) {
        // 极短 / 未知时长的异常流也会触发 ended：与加载失败同样处理，否则会无限切歌
        onTrackError()
        return
      }
      cur.value = (cur.value + 1) % tracks.value.length
      play()
    })
    return audio
  }

  // 单曲播放失败：顺延下一曲；连续失败达一轮即停止并给出可读原因。
  // 为什么不标记「永久不可播」：能走到媒体 error 说明上游确实给出了地址（多为 CDN 抖动/格式问题），
  // 下次播放仍值得重试；真正无音源的曲目会在 resolveTrackUrl 里被判定，不走这条路径。
  // 为什么必须计数：整张歌单都失败时每曲都会立刻失败，若无上限就会「一直在切换歌曲」自激。
  function onTrackError(): boolean {
    failStreak += 1
    curErr.value = '该曲目无法播放（可能为 VIP / 版权受限，或音源加载失败）'
    const n = tracks.value.length
    if (!n || failStreak >= n) {           // 整轮都失败：停在原处提示，不再自动切歌
      curErr.value = '当前歌单暂无可用音源（可能均为 VIP / 版权受限）'
      playing.value = false
      try { audio?.pause() } catch { /* ignore */ }
      return false
    }
    cur.value = (cur.value + 1) % n
    play()
    return true
  }

  // 重建音频元素并丢弃旧 Web Audio graph。
  // 为什么需要：MediaElementSource 与元素一一绑定且不可解绑；一旦把跨域外链媒体接入 graph，
  // 会因 CORS 污染导致【完全静音】。故「本地 ↔ 账号歌单」切换来源时必须换元素重来。
  function resetAudioElement() {
    if (audio) {
      try { audio.pause() } catch { /* ignore */ }
      audio.src = ''
    }
    audio = null
    curSrc = ''
    playing.value = false
    if (audioCtx) {
      void audioCtx.close().catch(() => { /* ignore */ })
      audioCtx = null
      analyser = null
      freqData = null
    }
  }

  // 账号队列：按 hash 懒解析——先确认上游是否有音源，再回填同源代理地址。
  // 为什么要先确认：代理地址加载失败只能拿到通用错误提示，先探一次才能区分「VIP 无音源」与「网络异常」。
  async function resolveTrackUrl(tr: MusicTrack): Promise<string | null> {
    if (tr.url) return tr.url
    const src = source.value
    if (!tr.hash || src.kind !== 'account') return null
    try {
      const r = await musicAccountApi.songUrl(src.provider, tr.hash, tr.audioId || '')
      if (r.url) {
        tr.url = musicAccountApi.streamSrc(src.provider, tr.hash, tr.audioId || '')
        return tr.url
      }
      tr.playable = false                 // 上游明确无音源（VIP/版权受限）：本次会话不再重试该曲
    } catch { /* 网络异常：不判死，下次播放仍会重试 */ }
    return null
  }

  // 账号歌单歌词懒取：当前曲切到且清单未带歌词时请求一次，成功即回填并解析。
  // 为什么要懒取：歌词检索要走上游两次请求，整批预取代价过大；本地曲目歌词随清单返回，无需请求。
  async function ensureLyric(tr: MusicTrack | null): Promise<void> {
    if (!tr || tr.lrc) return
    const src = source.value
    if (src.kind !== 'account' || !tr.hash) return
    const id = tr.id
    try {
      const r = await musicAccountApi.lyric(src.provider, tr.hash, tr.audioId || '', tr.duration || 0)
      if (!r.lyric) return                     // 无歌词（纯音乐 / 上游检索不到）：保留律动占位
      tr.lrc = r.lyric                         // 回填到曲目对象，再次切回即时可读
      if (String(current.value?.id) === String(id)) lines.value = parseLrcBilingual(r.lyric)
    } catch { /* 歌词非关键数据：失败静默保留占位 */ }
  }

  // 定位可播放曲目：当前曲不可用则向后顺延，最多遍历一轮。
  // 关键：只在命中的那一刻写一次 cur —— 解析过程中反复改 cur 会反复触发 watch(cur) 的 play()，
  // 在「整张歌单都失败」时形成「一直在切换歌曲」的自激循环（本轮核心修复点）。
  async function ensurePlayableUrl(): Promise<string | null> {
    const n = tracks.value.length
    for (let i = 0; i < n; i++) {
      const idx = (cur.value + i) % n
      const tr = tracks.value[idx]
      if (!tr || tr.playable === false) continue
      const url = tr.url || (tr.hash ? await resolveTrackUrl(tr) : '')
      if (url) {
        if (idx !== cur.value) cur.value = idx
        return url
      }
    }
    return null
  }

  // ---- 播放控制（数据接口）----
  let resolving = false                 // 解析/顺延期间抑制 watch(cur) 的重入 play
  async function play() {
    const el = ensureEl()
    if (!el || resolving) return
    resolving = true
    let url: string | null = null
    try { url = await ensurePlayableUrl() } finally { resolving = false }
    if (!url) {
      // 静默失败是上一轮的核心体验问题：无可用音源必须给出可读原因，而不是「点了没反应」
      if (!curErr.value) curErr.value = '当前歌单暂无可用音源（可能均为 VIP / 版权受限）'
      return
    }
    curErr.value = ''
    // 跨域外链不接入 Web Audio（CORS 污染会导致静音），仅同源音源启用频谱律动；
    // 账号音源已改走 /api/music/stream 同源代理，故此处自然放行（可视化随之恢复）
    if (!/^https?:/i.test(url)) ensureAudioGraph()
    el.loop = mode.value === 'single'
    el.volume = vol.value / 100
    const src = norm(url)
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
    failStreak = 0
    cur.value = (cur.value + d + n) % n
  }
  function select(i: number) {
    const n = tracks.value.length
    if (!n) return
    failStreak = 0                    // 手动选曲视为一次全新尝试，清掉历史失败计数与提示
    curErr.value = ''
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

  // ---- 曲目清单（幂等：多视图并发调用只发一次请求）----
  let inflight: Promise<void> | null = null

  // 按来源加载队列：本地走 GET /api/music；账号歌单走账号接口（仅元数据，地址播放时懒解析）
  async function loadTracks(src: MusicSource): Promise<MusicTrack[]> {
    if (src.kind === 'account') {
      const r = await musicAccountApi.playlistSongs(src.provider, src.playlistId)
      return (r.songs || []).map((s) => ({
        id: `${src.provider}:${s.hash || s.name}`,
        name: s.name, url: '', artist: s.artist ?? null, album: s.album ?? null, cover: s.cover ?? null, lrc: null,
        hash: s.hash, audioId: s.audio_id, duration: s.duration || 0,
      }))
    }
    const r = await http.get<MusicResp>('/music')
    return Array.isArray(r?.tracks) ? r.tracks : []
  }

  function ensureTracks(): Promise<void> {
    if (loaded.value) return Promise.resolve()
    if (!inflight) {
      inflight = (async () => {
        try {
          tracks.value = await loadTracks(source.value)
        } catch {
          tracks.value = []              // 请求失败与空清单同样显示「暂无曲目」
        }
        loaded.value = true
        inflight = null
      })()
    }
    return inflight
  }

  // 切换播放来源（音乐组件配置调用）：持久化 + 重置队列与音频元素（本地↔跨域需换元素）后重载
  async function setSource(next: MusicSource): Promise<void> {
    if (sameMusicSource(source.value, next)) return
    saveMusicSource(next)
    source.value = next
    tracks.value = []
    cur.value = 0
    loaded.value = false
    inflight = null
    curErr.value = ''
    failStreak = 0
    resetAudioElement()
    await ensureTracks()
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
  // 频段聚合信号（第 41 轮）：播放时每帧刷新，暂停/空闲归零；消费方自行做衰减/脉冲加工
  const spectrum = ref<PlayerSignals>({ bass: 0, mid: 0, high: 0, level: 0, beat: 0 })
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
      // T24b：低频（鼓点/贝斯）能量 → 律动包络；即时上升、指数缓落避免抖动
      beatEnv = Math.max(Math.min(1, bandAvg(2, 15) * 1.4), beatEnv * 0.88)
      // 第 41 轮：聚合低/中/高/总响度，供特效层统一消费（划分与 gridAmp 的环距口径一致）
      const bass = bandAvg(2, 15)
      const mid = bandAvg(20, 52)
      const high = bandAvg(72, 112)
      spectrum.value = {
        bass, mid, high,
        level: Math.min(1, bass * 0.6 + mid * 0.3 + high * 0.1),
        beat: beatEnv,
      }
    } else if (freqData) {
      freqData.fill(0)
      beatEnv = 0
      spectrum.value = { bass: 0, mid: 0, high: 0, level: 0, beat: 0 }   // 暂停/空闲归零
    }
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
    source,
    tracks, cur, loaded, current, t, duration, playing, needClick, curErr, vol, mode,
    lines, curIdx, gridAmp, barAmp, angle, angle2, spectrum,
    // 控制接口
    ensureTracks, applyHeroMusic, tryAutoplay, setSource,
    play, pause, togglePlay, step, select, pick, toggleMode, seek, fadeOutAndPause,
  }
})
