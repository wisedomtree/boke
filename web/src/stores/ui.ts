import { defineStore } from 'pinia'
import { defaultWidgetsFor } from '@/components/widgets/registry'
import { authApi } from '@/api/auth'
import { setQuality as setFxQualityModule } from '@/composables/fx/quality'
import { useAuthStore } from './auth'

export type Mode = 'blog' | 'kb'
export type Theme = 'light' | 'dark'
// 界面字号档位（基准 px 见 App.vue FS_BASE）：xs 紧凑 12 / sm 偏小 13 / md 标准 14 / lg 偏大 16 / xl 放大 18
export type Fs = 'xs' | 'sm' | 'md' | 'lg' | 'xl'
export type Layout = 'cols-1' | 'cols-2'
export type Accent = 'vermilion' | 'ink' | 'pine' | 'ochre' | 'graphite' | 'custom'
export type Radius = 'sm' | 'md' | 'lg'
export type Density = 'cozy' | 'comfy' | 'loose'
export type BgEffect = 'on' | 'off'
// 预设风格：控制中性色（纸面/墨色/描边/阴影）与整体质感；强调色仍独立可调
export type StylePreset = 'apple' | 'mono' | 'graphite' | 'pearl'
// 文字颜色（第50轮）：四档文字色，按主题分别保存（浅色下选的深墨在深色主题里不可读，
// 分主题存避免「切主题后必须重调」）。空串 = 跟随当前预设风格。
export type TextTier = 'ink' | 'ink2' | 'ink3' | 'ink4'
export type TextPalette = Record<TextTier, string>
export interface TextColors { enabled: boolean; light: TextPalette; dark: TextPalette }

// ---- 主题方案（外观快照，第51轮）----
// 为什么只存「外观层」：切主题不该覆盖用户精心排过的列宽 / 博客容量 / 侧栏组件方案
// （见 ADR-44 决策 5 的 A 方案）。玻璃参数一并进快照，因为它属于观感不属于布局。
export interface GlassSnapshot { l2: boolean; l3: boolean; l4: boolean; blur: number; sheen: number }
export interface ThemeSnapshot {
  theme: Theme
  stylePreset: StylePreset
  accent: Accent
  accentCustom: string
  textColors: TextColors
  radius: Radius
  density: Density
  fs: Fs
  pad: number
  mainGap: number
  bgStrength: number
  bgEffect: BgEffect
  bgImage: string
  bgImageOpacity: number
  bgBlur: number
  l2Opacity: number
  l2Tint: number
  l3Opacity: number
  l4Opacity: number
  glass: GlassSnapshot
}
export interface SavedTheme { id: string; name: string; at: number; snapshot: ThemeSnapshot }

export type SettingsTab = '' | 'personal' | 'account' | 'ai' | 'retrieve' | 'compile' | 'blog' | 'sidebar' | 'infra' | 'eval' | 'admin' | 'comments' | 'dashboard'
export type AiZone = 'boke' | 'ops' | 'website' | 'harness'   // AI 设置四子块（ops=Agent 运维）
// 第56轮：侧边栏管理提级为顶级 tab（原为 blog 的子页签），紧邻「博客配置」之后
export type BlogTab = 'blog' | 'showcase' | 'about'
export type PersonalTab = 'hero' | 'display' | 'layer'   // 个性化三子块：初始页/显示/图层（知识库布局已迁入博客配置）
export type BlogView = 'home' | 'about' | 'showcase' | 'workbench'   // 博客顶栏视图（就地切换，不走路由；workbench 仅作者可见）
export type WidgetPage = 'home' | 'detail' | 'about'    // 侧栏组件三套方案：首页/详情/关于
export type Layer = 'author' | 'session'

export interface ApiKeyItem {
  id: string
  name: string
  provider: 'demo' | 'doubao' | 'openai'
  baseUrl: string
  key: string
  model: string
  enabled: boolean
}

export interface WidgetItem {
  id: string
  type: 'system' | 'plugin'
  title: string
  slot: 'left' | 'right'
  enabled: boolean
  order: number
  page: WidgetPage        // 属于哪套页面方案（首页/详情/关于）
  config?: Record<string, unknown>
}

// 初始页音乐个性化配置（GalaxyPlayer 非 compact 模式消费；schema 固定，勿随意改动字段名）
export interface HeroMusic {
  enabled: boolean
  volume: number                  // 0~100
  track: string                   // 曲目 id（GET /api/music 的 id）；'' = 自动选第一首
  loop: 'all' | 'one'
}

// ---- 音乐视觉特效 / 图层2玻璃 / 初始页 3D（第 41 轮）----
// 为什么收进单个 fx 对象：23 个字段若平铺 state，persist/restore/setter 三处各写一遍极易漏字段；
// 收敛为一个对象后，持久化只需 `fx: this.fx`，恢复只需一次浅合并 + 统一钳制。
export type FxQualityPref = 'auto' | 'high' | 'medium' | 'low'
export type OnOff = 'on' | 'off'
export type ReverbStyle = 'ring' | 'bars' | 'wave' | 'off'
export type MusicVisualPref = 'sonic' | 'star' | 'reverb'
export type FieldShape = 'circle' | 'square'
// 舞台环境（第48轮用户第6点）：跟随主题=品牌淡色晕染；ink=墨黑，供沉浸式听歌
export type StageEnv = 'theme' | 'ink'

export interface FxPrefs {
  // 质量档
  quality: FxQualityPref
  // 玻璃质感：三层各自开关，参数共用一套（ADR-39，避免设置项再次分散）
  l2GlassEnabled: boolean
  l3GlassEnabled: boolean
  l4GlassEnabled: boolean
  l2GlassBlur: number
  // 折射强度 / 边缘色差 / 饱和度：第47轮按用户要求不再暴露配置（固定为参考项目实测值，见 useL2Glass）
  l2GlassSheen: number
  // 音乐视觉特效（第45轮起归入「博客配置 → 侧边栏管理 → 音乐组件」，不放图层）
  musicVisual: MusicVisualPref
  // 第48轮：舞台环境（主题/墨黑）与「地形取色自专辑封面」
  stageEnv: StageEnv
  coverColor: OnOff
  starRiver: OnOff
  starDensity: number
  reverbStyle: ReverbStyle
  reverbGain: number
  sonicDensity: number
  sonicAmplitude: number
  sonicRotate: number
  sonicGlow: number
  // 3D 舞台「视角」：俯仰角（0~100，映射相机 phi）与视距（60~160，%）
  sonicTilt: number
  sonicDist: number
  lyricRows: number
  lyricTrans: 'auto' | 'off'
  lyricGlow: number
  lyricKaraoke: boolean
  // 第47轮：歌词字号倍率（0.7~1.8）与垂直位置（px，负=上移）
  lyricSize: number
  lyricY: number
  // 第48轮：舞台与组件的歌词互不干扰——组件（侧栏小卡）用一套更小的基准，
  // 与弹窗舞台的大字号分开存储，否则同一个小倍率在两种尺寸下观感差别过大。
  lyricMiniSize: number
  lyricMiniY: number

  // 左侧歌单队列（边缘触发）
  peekEnter: number
  peekLeave: number
  peekDelay: number
  // 初始页 3D 交互 / 引力场 / 01
  fieldShape: FieldShape
  fieldEdgeFade: OnOff
  heroDrag: number
  heroPulse: number
}

export const DEFAULT_FX: FxPrefs = {
  quality: 'auto',
  l2GlassEnabled: false,
  l3GlassEnabled: false,
  l4GlassEnabled: false,
  l2GlassBlur: 11,
  l2GlassSheen: 0.5,
  musicVisual: 'sonic',
  // 第49轮（用户第2点）：默认改为墨黑——参考项目 Mineradio 的舞台是纯黑空间，
  // 浅色纸面透出会让星河/地形失去边界；想要纸面观感仍可在 DIY 或视觉特效页切回「跟随主题」。
  stageEnv: 'ink',
  coverColor: 'on',
  starRiver: 'on',
  starDensity: 1,
  reverbStyle: 'ring',
  reverbGain: 1,
  sonicDensity: 1,
  sonicAmplitude: 1,
  sonicRotate: 1,
  sonicGlow: 1,
  sonicTilt: 28,
  sonicDist: 100,
  lyricRows: 3,
  lyricTrans: 'auto',
  lyricGlow: 1,
  lyricKaraoke: true,
  lyricSize: 1,
  lyricY: 0,
  lyricMiniSize: 1,
  lyricMiniY: 0,
  peekEnter: 48,
  peekLeave: 380,
  peekDelay: 500,
  fieldShape: 'circle',
  fieldEdgeFade: 'on',
  heroDrag: 1,
  heroPulse: 1,
}

const clampN = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))
// 逐字段校验 + 钳制：外部/旧桶脏值不得破坏布局（非法值直接丢弃，回落默认）
function clampFx(p: Partial<FxPrefs> | null | undefined): Partial<FxPrefs> {
  const o: Partial<FxPrefs> = {}
  if (!p || typeof p !== 'object') return o
  if (p.quality === 'auto' || p.quality === 'high' || p.quality === 'medium' || p.quality === 'low') o.quality = p.quality
  if (typeof p.l2GlassEnabled === 'boolean') o.l2GlassEnabled = p.l2GlassEnabled
  if (typeof p.l3GlassEnabled === 'boolean') o.l3GlassEnabled = p.l3GlassEnabled
  if (typeof p.l4GlassEnabled === 'boolean') o.l4GlassEnabled = p.l4GlassEnabled
  if (typeof p.l2GlassBlur === 'number') o.l2GlassBlur = Math.round(clampN(p.l2GlassBlur, 0, 30))
  if (typeof p.l2GlassSheen === 'number') o.l2GlassSheen = clampN(p.l2GlassSheen, 0, 1)
  if (p.musicVisual === 'sonic' || p.musicVisual === 'star' || p.musicVisual === 'reverb') o.musicVisual = p.musicVisual
  if (p.stageEnv === 'theme' || p.stageEnv === 'ink') o.stageEnv = p.stageEnv
  if (p.coverColor === 'on' || p.coverColor === 'off') o.coverColor = p.coverColor
  if (p.starRiver === 'on' || p.starRiver === 'off') o.starRiver = p.starRiver
  if (typeof p.starDensity === 'number') o.starDensity = clampN(p.starDensity, 0.4, 1.6)
  if (p.reverbStyle === 'ring' || p.reverbStyle === 'bars' || p.reverbStyle === 'wave' || p.reverbStyle === 'off') o.reverbStyle = p.reverbStyle
  if (typeof p.reverbGain === 'number') o.reverbGain = clampN(p.reverbGain, 0.4, 2)
  if (typeof p.sonicDensity === 'number') o.sonicDensity = clampN(p.sonicDensity, 0.5, 1.6)
  if (typeof p.sonicAmplitude === 'number') o.sonicAmplitude = clampN(p.sonicAmplitude, 0.4, 2)
  if (typeof p.sonicRotate === 'number') o.sonicRotate = clampN(p.sonicRotate, 0, 2)
  if (typeof p.sonicGlow === 'number') o.sonicGlow = clampN(p.sonicGlow, 0, 2)
  if (typeof p.sonicTilt === 'number') o.sonicTilt = clampN(p.sonicTilt, 0, 100)
  if (typeof p.sonicDist === 'number') o.sonicDist = clampN(p.sonicDist, 60, 160)
  if (typeof p.lyricRows === 'number') o.lyricRows = [3, 5, 7].includes(p.lyricRows) ? p.lyricRows : 3
  if (p.lyricTrans === 'auto' || p.lyricTrans === 'off') o.lyricTrans = p.lyricTrans
  if (typeof p.lyricGlow === 'number') o.lyricGlow = clampN(p.lyricGlow, 0, 2)
  if (typeof p.lyricKaraoke === 'boolean') o.lyricKaraoke = p.lyricKaraoke
  if (typeof p.lyricSize === 'number') o.lyricSize = clampN(p.lyricSize, 0.7, 1.8)
  if (typeof p.lyricY === 'number') o.lyricY = Math.round(clampN(p.lyricY, -140, 140))
  if (typeof p.lyricMiniSize === 'number') o.lyricMiniSize = clampN(p.lyricMiniSize, 0.7, 1.8)
  if (typeof p.lyricMiniY === 'number') o.lyricMiniY = Math.round(clampN(p.lyricMiniY, -80, 80))
  if (typeof p.peekEnter === 'number') o.peekEnter = Math.round(clampN(p.peekEnter, 8, 200))
  if (typeof p.peekLeave === 'number') o.peekLeave = Math.round(clampN(p.peekLeave, 120, 900))
  if (typeof p.peekDelay === 'number') o.peekDelay = Math.round(clampN(p.peekDelay, 0, 2000))
  if (p.fieldShape === 'circle' || p.fieldShape === 'square') o.fieldShape = p.fieldShape
  if (p.fieldEdgeFade === 'on' || p.fieldEdgeFade === 'off') o.fieldEdgeFade = p.fieldEdgeFade
  if (typeof p.heroDrag === 'number') o.heroDrag = clampN(p.heroDrag, 0, 3)
  if (typeof p.heroPulse === 'number') o.heroPulse = clampN(p.heroPulse, 0, 2)
  return o
}

const LS_KEY = 'boke-ui'                 // 访客/回退偏好桶（未登录时读写）
const LS_SESSION = 'boke-ui-session'     // 访客会话（退出即删）
const LS_COLS = 'boke-cols'              // 列宽（作者层）

// 登录用户偏好独立分桶：boke-ui.<username>；访客（未登录）保持 boke-ui。
// 以 auth.user 是否存在为键（而非 layer）：ui.spec 的持久化测试只设 layer 不注入用户 → 落回 boke-ui，行为不变。
function userBucket(): string {
  const name = useAuthStore().user?.username
  return name ? `${LS_KEY}.${name}` : LS_KEY
}

// 字号持久化版本：v1 仅 sm(12)/md(14)/lg(16)；v2 扩为 xs(12)/sm(13)/md(14)/lg(16)/xl(18)。
// fresh=false 表示旧桶数据，将旧 sm 迁移到新 xs（数值不变），避免 12px 用户被悄悄改成 13px。
const FS_PERSIST_V = 2
function normalizeFs(v: unknown, fresh: boolean): Fs {
  if (v === 'xs' || v === 'sm' || v === 'md' || v === 'lg' || v === 'xl') {
    return fresh ? v : (v === 'sm' ? 'xs' : v)
  }
  return 'md'
}

// 文字色默认值：不启用、四档全部跟随预设。用工厂函数而非共享常量，避免多个 store 实例互相污染。
export function defaultTextColors(): TextColors {
  return {
    enabled: false,
    light: { ink: '', ink2: '', ink3: '', ink4: '' },
    dark: { ink: '', ink2: '', ink3: '', ink4: '' },
  }
}

// 恢复时的校验：只接受 #RRGGBB，其余一律视为「跟随预设」，防止脏数据把界面写成不可读色。
const HEX_RE = /^#[0-9a-fA-F]{6}$/
function normalizeTextColors(raw: unknown): TextColors {
  const out = defaultTextColors()
  if (!raw || typeof raw !== 'object') return out
  const r = raw as Partial<TextColors>
  out.enabled = r.enabled === true
  for (const theme of ['light', 'dark'] as const) {
    const p = r[theme]
    if (!p || typeof p !== 'object') continue
    for (const tier of ['ink', 'ink2', 'ink3', 'ink4'] as const) {
      const v = (p as Record<string, unknown>)[tier]
      if (typeof v === 'string' && HEX_RE.test(v)) out[theme][tier] = v
    }
  }
  return out
}

// ---- 主题方案校验（第51轮）：坏条目直接丢弃，字段级非法值回落默认，不整包信任 localStorage ----
const THEME_LIMIT = 12
const THEME_NAME_MAX = 24
const ACCENT_KEYS: readonly Accent[] = ['vermilion', 'ink', 'pine', 'ochre', 'graphite', 'custom']
// 旧强调色键的迁移映射：历史 localStorage 里的糖果色键一律落到最接近的纸本油墨色，
// 避免「选着紫罗兰、显示成朱砂」的错位，也避免旧值被 pick 丢弃后无提示地回到默认。
const LEGACY_ACCENTS: Record<string, Accent> = {
  violet: 'vermilion', sky: 'ink', emerald: 'pine', rose: 'vermilion', amber: 'ochre',
}
const PRESET_KEYS: readonly StylePreset[] = ['apple', 'mono', 'graphite', 'pearl']
const RADIUS_KEYS: readonly Radius[] = ['sm', 'md', 'lg']
const DENSITY_KEYS: readonly Density[] = ['cozy', 'comfy', 'loose']
const FS_KEYS: readonly Fs[] = ['xs', 'sm', 'md', 'lg', 'xl']

function pick<T extends string>(v: unknown, keys: readonly T[], dflt: T): T {
  return keys.includes(v as T) ? (v as T) : dflt
}

function normalizeSnapshot(raw: unknown): ThemeSnapshot | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Partial<ThemeSnapshot>
  const g = (r.glass && typeof r.glass === 'object' ? r.glass : {}) as Partial<GlassSnapshot>
  const num = (v: unknown, lo: number, hi: number, dflt: number) =>
    typeof v === 'number' && Number.isFinite(v) ? Math.round(clampN(v, lo, hi) * 100) / 100 : dflt
  return {
    theme: r.theme === 'dark' ? 'dark' : 'light',
    stylePreset: pick(r.stylePreset, PRESET_KEYS, 'pearl'),
    accent: pick(LEGACY_ACCENTS[String(r.accent)] ?? r.accent, ACCENT_KEYS, 'vermilion'),
    accentCustom: typeof r.accentCustom === 'string' && HEX_RE.test(r.accentCustom) ? r.accentCustom : '#B23A2E',
    textColors: normalizeTextColors(r.textColors),
    radius: pick(r.radius, RADIUS_KEYS, 'md'),
    density: pick(r.density, DENSITY_KEYS, 'comfy'),
    fs: pick(r.fs, FS_KEYS, 'md'),
    pad: num(r.pad, 10, 190, 100),
    mainGap: num(r.mainGap, 0.4, 1.9, 1),
    bgStrength: num(r.bgStrength, 0, 100, 55),
    bgEffect: r.bgEffect === 'off' ? 'off' : 'on',
    bgImage: typeof r.bgImage === 'string' ? r.bgImage : '',
    bgImageOpacity: num(r.bgImageOpacity, 0, 100, 70),
    bgBlur: num(r.bgBlur, 0, 40, 12),
    l2Opacity: num(r.l2Opacity, 0, 100, 100),
    l2Tint: num(r.l2Tint, 0, 30, 5),
    l3Opacity: num(r.l3Opacity, 0, 100, 100),
    l4Opacity: num(r.l4Opacity, 0, 100, 100),
    glass: {
      l2: g.l2 === true,
      l3: g.l3 === true,
      l4: g.l4 === true,
      blur: num(g.blur, 0, 30, 11),
      sheen: num(g.sheen, 0, 1, 0.5),
    },
  }
}

function normalizeSavedThemes(raw: unknown): SavedTheme[] {
  if (!Array.isArray(raw)) return []
  const out: SavedTheme[] = []
  for (const it of raw) {
    if (out.length >= THEME_LIMIT) break
    if (!it || typeof it !== 'object') continue
    const o = it as Partial<SavedTheme>
    if (typeof o.id !== 'string' || !o.id) continue
    const snapshot = normalizeSnapshot(o.snapshot)
    if (!snapshot) continue
    const name = typeof o.name === 'string' ? o.name.trim().slice(0, THEME_NAME_MAX) : ''
    out.push({
      id: o.id,
      name: name || `主题 ${out.length + 1}`,
      at: typeof o.at === 'number' && Number.isFinite(o.at) ? o.at : 0,
      snapshot,
    })
  }
  return out
}

function makeThemeId(): string {
  try {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  } catch { /* 旧浏览器无 randomUUID */ }
  return `t${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`
}

export const useUiStore = defineStore('ui', {
  state: () => ({
    mode: 'blog' as Mode,
    theme: 'light' as Theme,
    fs: 'md' as Fs,
    pad: 100,                            // 知识库两侧留白（默认 100px，可 ±90 → 10~190）
    // 主区间距倍率（0.4~1.9，较原 0.6~1.6 跨度扩大 50%，以默认 100% 为中心向两侧对称扩展）：
    // 统一作用于「三栏之间 / 三栏↔顶栏 / 展示页左右」等主要大区域的间隔，
    // 由 App.vue 下发 --mgap，派生 --split-w（三栏间唯一缝隙）与舞台顶距；不影响卡片内部 padding
    mainGap: 1,
    layout: 'cols-2' as Layout,          // 博客文章流默认双栏
    // 个性化（作者默认）
    accent: 'vermilion' as Accent,
    accentCustom: '#B23A2E',            // 自选强调色（hex），仅 accent==='custom' 时生效
    radius: 'md' as Radius,
    density: 'comfy' as Density,
    stylePreset: 'pearl' as StylePreset,  // 默认暖白纸面（第103轮：编辑部纸本方向）   // 预设风格：控制中性色与质感；强调色仍独立可调
    textColors: defaultTextColors(),       // 文字颜色（作者层）：四档、按主题分别保存
    // 主题方案（第51轮）：外观快照列表，一键切换整套观感（最多 12 套，见 ADR-44）
    savedThemes: [] as SavedTheme[],
    bgStrength: 55,
    bgEffect: 'on' as BgEffect,
    // 图层体系（四层，ADR-39）：
    // 图层1=背景（壁纸/底色，bgImage/bgImageOpacity/bgBlur）；图层2=区域面（顶栏/三栏/博客卡片，l2Opacity/l2Tint）；
    // 图层3=容器面（区域内的卡片/区块/按钮底色，l3Opacity）；图层4=浮层（弹窗/菜单/歌单浮层，l4Opacity）。
    // 铁律：文字永不参与透明度，通透度只作用于背景/描边。
    l2Opacity: 100,
    // 图层2 淡色相：0~30，内容面背景混入很淡的品牌色，区分白色之间（第104轮默认 8→5，减少偏色）
    l2Tint: 5,
    // 图层3（容器面）通透度：0~100，默认 100
    l3Opacity: 100,
    // 图层4（浮层）通透度：0~100，默认 100（浮层保持不透明，保证内容可读）
    l4Opacity: 100,
    // 图层1（背景壁纸）：图片 URL（经 /api/upload/image 上传）+ 不透明度 + 玻璃模糊
    bgImage: '',
    bgImageOpacity: 70,
    bgBlur: 12,
    // AI 设置（作者层）：默认对话服务 + 各服务地址/选项
    aiDefault: 'dsh' as 'boke' | 'dsh' | 'deepseek-web',
    aiHarnessUrl: 'http://localhost:8001',
    aiWebUrl: 'https://chat.deepseek.com',
    aiShowTools: true,
    // 智能体与检索（后端运行时配置，经 /api/settings/agent 读写；本地缓存用于即时显示）
    aiRetrievalMode: 'balanced' as 'fast' | 'balanced' | 'quality',
    aiTopK: 5,
    aiMinScore: 0,                  // 相似度阈值：0=不过滤，>0 低于该相关度不返回
    aiAllowWrite: false,
    // AI 设置三子块当前展开（BokeAgent / 官网 / Harness）
    aiZone: 'boke' as AiZone,
    // —— BokeAgent 全链路配置（后端运行时，settings.json 持久化）——
    aiTemperature: 0.7,                 // LLM 采样温度
    aiChunkSize: 600,                   // 知识编译切片大小（字符）
    aiChunkOverlap: 80,                 // 切片重叠长度（字符）
    aiEmbedModel: 'text-embedding-v1',  // 向量化模型名
    aiSchema: { summary_len: 160, tags: 'auto' as 'auto' | 'frontmatter' | 'none', links: 'auto' as 'auto' | 'off' },
    // 查询改写开关（检索与生成 · 查询优化，作者层本地）：开启后用同义词/口语化改写增强召回
    aiQueryRewrite: true,
    // 编辑器选中文本 AI 工具开关（纯前端，作者层）
    editorAiTools: true,
    // 博客顶栏三视图（就地切换；纯内存态——刷新/新开页面即回默认首页，不做持久化恢复）
    blogView: 'home' as BlogView,
    // 设置视图：'' 关闭；其余为当前分类
    settingsTab: '' as SettingsTab,
    // 博客配置子标签（博客/侧边栏管理/展示/关于）
    blogTab: 'blog' as BlogTab,
    // 个性化子标签（初始页/显示/图层/知识库布局）
    personalTab: 'hero' as PersonalTab,
    // 博客配置（作者默认）
    blogCap: 2000,
    showCats: true,
    showTags: true,
    // 展示页开关（作者层）
    showcaseGithub: true,
    showcaseDownload: true,
    // 首页精选项目：从展示清单中选一个（id），可整体关闭
    showHomeProject: true,
    homeProject: 'boke',
    // 展示页定位：首页项目卡点击后携带，BlogShowcase 消费（就地跳转 + 选中该卡）
    showcasePick: '',
    // 文章阅读行号（IDE 式 gutter，间隔可调 1/5/10）
    docLineNos: true,
    docLineStep: 10,
    // 侧栏组件（作者默认，按页面方案：首页/详情/关于）
    widgets: [] as WidgetItem[],
    widgetPage: 'home' as WidgetPage,   // 侧边栏管理当前编辑的页面方案
    _widgetsInited: false,
    // API Key 列表（作者层，增删改）
    apiKeys: [] as ApiKeyItem[],
    // 后端当前生效的 LLM 连接信息（/api/settings/ai 返回，仅展示）
    llmActive: null as { model: string; base_url: string; has_key: boolean; source: 'runtime' | 'env' } | null,
    // 访客会话覆盖：仅记录被访客调整过的键
    sessionOverrides: {} as Record<string, unknown>,
    // 当前写入层：blog 浏览/下拉面板 = session；kb / 知识库设置 = author
    layer: 'session' as Layer,
    blogPanel: false,                    // 博客下拉面板显隐
    // 知识库右栏收缩（顶栏按钮切换；瞬态内存态，不持久化）
    kbRightCollapsed: false,
    // 读者设置弹窗（博客层）：读者在博客打开「账号与个性化」设置（瞬态，不进持久化）
    readerSettings: false,
    // 「我的评论」浮层（博客层，登录用户）：查看自己评论的审核状态与说明（瞬态，不进持久化）
    myCommentsOpen: false,
    // 组件统一弹窗（第29轮需求②）：当前弹出大面板的 widget id（''=关闭；瞬态，不进持久化）
    widgetPopup: '' as string,
    // —— 初始页场景（访客层，瞬态不进持久化）——
    // 进入进度由 BlogHero 逐帧写入 html 的 CSS 变量（--hp-*），store 不再持有离散阶段；
    // 三栏与顶栏的进入一律读该变量，保证「文字 / 银河 / 三栏 / 顶栏」同源同步。
    heroFx: 60,                          // 初始页动效强度 0~100（粒子密度/光轨浓度，持久化）
    heroWheelSens: 800,                  // 滚轮灵敏度：滚满整个进入动画所需的滚动距离（px，越小越灵敏，持久化）
    heroOn: false,                       // 初始页是否在线（驱动顶栏隐藏/淡入，离开时复位）
    heroOnce: false,                     // 初始页是否已看过（仅内存态：刷新/新开页面即重现初始页，登录后也会复位）
    // —— 初始页音乐个性化（随偏好桶持久化；BlogHero/GalaxyPlayer 消费）——
    heroMusic: { enabled: true, volume: 60, track: '', loop: 'all' } as HeroMusic,
    // —— 音乐视觉特效 / 图层2玻璃 / 初始页3D（随作者偏好桶持久化）——
    fx: { ...DEFAULT_FX } as FxPrefs,
    // 门禁意图标：用户点击「知识库」但尚未登录时置位，登录成功后自动进入
    _pendingKb: false,
    toastText: '',
    toastOn: false,
    _toastTimer: 0 as unknown as ReturnType<typeof setTimeout>,
    // 列宽（可拖拽，作者层持久化）
    // sc_l：展示页左列表宽度（第53轮），与博客左栏 b_l 独立——展示页是「一块大画布 + 左侧清单」，
    // 与首页三栏的列宽诉求不同，共用会让两边互相牵制。
    cols: { bl: 300, br: 300, b_l: 300, b_r: 300, sc_l: 300 },
  }),
  getters: {
    // 访客会话对博客相关配置的覆盖判定
    isSession: (s) => s.layer === 'session',
    apiKeysEnabled: (s) => s.apiKeys.filter((k) => k.enabled),
    // 侧边栏管理当前页签的组件（已排序）
    pageWidgets: (s) => s.widgets.filter((w) => w.page === s.widgetPage).sort((a, b) => a.order - b.order),
    // 指定页面方案的组件（博客左右栏按当前渲染页取）
    widgetsOf: (s) => (page: WidgetPage) => s.widgets.filter((w) => w.page === page),
  },
  actions: {
    goMode(m: Mode) {
      // 门禁：进入知识库仅作者；访客弹登录浮层，reader 提示无权限（见 requestKb）
      if (m === 'kb' && useAuthStore().requestKb()) return
      this.mode = m
      this.layer = m === 'blog' ? 'session' : 'author'
    },
    // 博客 → 轻量下拉面板（写会话层）
    openBlogPanel(open = true) {
      this.blogPanel = open
      this.layer = 'session'
    },
    // 读者设置弹窗：博客层打开/关闭（读者无知识库权限，账号资料与初始页音乐等在此配置）
    openReaderSettings() { this.readerSettings = true },
    closeReaderSettings() { this.readerSettings = false },
    // 「我的评论」浮层：博客层打开/关闭（登录用户查看自己的评论审核状态）
    openMyComments() { this.myCommentsOpen = true },
    closeMyComments() { this.myCommentsOpen = false },
    // 组件统一弹窗（第29轮需求②）：每个 widget 均可弹出的大面板，同一时刻仅一个
    openWidgetPopup(id: string) { this.widgetPopup = id },
    closeWidgetPopup() { this.widgetPopup = '' },
    // 初始页阶段已由「进度变量」取代（见 BlogHero 的 --hp-* 下发），此处不再有离散阶段 setter
    setHeroFx(v: number) {
      this.heroFx = Math.max(0, Math.min(100, Math.round(v)))
      this.persist()
    },
    // 滚轮灵敏度：滚满整个进入动画所需的滚动距离（px，200~2000；越小越灵敏）
    setHeroWheelSens(v: number) {
      this.heroWheelSens = Math.max(200, Math.min(2000, Math.round(v)))
      this.persist()
    },
    // 初始页音乐个性化：部分更新（开关/音量/默认曲目/循环），随当前偏好桶持久化；
    // 已登录用户 fire-and-forget 同步到服务端 settings（后端浅合并，失败静默不影响本地）
    setHeroMusic(patch: Partial<HeroMusic>) {
      this.heroMusic = { ...this.heroMusic, ...patch }
      this.heroMusic.volume = Math.max(0, Math.min(100, Math.round(this.heroMusic.volume)))
      this.persist()
      if (useAuthStore().user?.username) {
        try {
          void authApi.updateSettings({ heroMusic: { ...this.heroMusic } }).catch((e) => {
            console.warn('[ui] heroMusic 服务端同步失败:', e)
          })
        } catch { /* 测试环境/离线：仅本地保存 */ }
      }
    },
    // 服务端 settings 恢复路径（登录/会话恢复时调用）：直接覆盖本地 heroMusic，
    // 只写本地偏好桶，不走 setHeroMusic 以避免加载时反向触发一次无谓的服务端写
    applyServerHeroMusic(raw: unknown) {
      if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return
      const m = raw as Partial<HeroMusic>
      if (!['enabled', 'volume', 'track', 'loop'].some((k) => k in m)) return
      this.heroMusic = {
        enabled: m.enabled !== false,
        volume: typeof m.volume === 'number' ? Math.max(0, Math.min(100, Math.round(m.volume))) : this.heroMusic.volume,
        track: typeof m.track === 'string' ? m.track : '',
        loop: m.loop === 'one' ? 'one' : 'all',
      }
      this.persist()
    },
    // 初始页「已看过」标记：仅内存态——本次访问内看过即不再打扰，刷新/新开页面会重现初始页
    setHeroOnce(v: boolean) {
      this.heroOnce = v
    },
    // 访客重置：清空会话覆盖，回落到作者默认
    resetSession() {
      this.sessionOverrides = {}
      try { sessionStorage.removeItem(LS_SESSION) } catch { /* ignore */ }
      this.restore()
    },
    // 身份切换（登录成功/恢复会话/登出）后按当前用户重载偏好桶：
    // 登录 → boke-ui.<username>（访客会话覆盖不叠加）；登出 → 回到访客桶 boke-ui
    reloadForUser() {
      this.sessionOverrides = {}
      this.restore()
    },
    setSettingsTab(t: SettingsTab) {
      if (t) this.settingsTab = t
    },
    setBlogTab(t: BlogTab) {
      this.blogTab = t
    },
    setPersonalTab(t: PersonalTab) {
      this.personalTab = t
    },
    // 知识库右栏收缩/展开（顶栏按钮）
    toggleKbRight() {
      this.kbRightCollapsed = !this.kbRightCollapsed
    },
    toggleTheme() {
      this.theme = this.theme === 'dark' ? 'light' : 'dark'
      this.persist()
    },
    /** 显式指定明暗：设置中心的主题分段用（避免只能靠 toggle 推断当前值） */
    setTheme(t: Theme) {
      this.theme = t
      this.persist()
    },
    setFs(f: Fs) {
      this.fs = f
      this.persist()
    },
    setPad(v: number) {
      this.pad = v
      this.persist()
    },
    setMainGap(v: number) {
      // 钳制到 0.4~1.9（现场滑杆范围），避免滑杆越界或外部传入脏值破坏布局
      this.mainGap = Math.max(0.4, Math.min(1.9, Math.round(v * 100) / 100))
      this.persist()
    },
    setAccent(a: Accent) {
      this.accent = a
      this.persist()
    },
    setAccentCustom(hex: string) {
      this.accent = 'custom'
      this.accentCustom = /^#[0-9a-fA-F]{6}$/.test(hex) ? hex : this.accentCustom
      this.persist()
    },
    setRadius(r: Radius) {
      this.radius = r
      this.persist()
    },
    setDensity(d: Density) {
      this.density = d
      this.persist()
    },
    setStylePreset(p: StylePreset) {
      this.stylePreset = p
      this.persist()
    },
    /**
     * 恢复默认外观（第104轮）：只重置「主题层」字段，不动阅读布局（列宽/容量/行号/侧栏组件）
     * 与已保存的主题方案。默认口径与 state 初值保持一致（浅色 · pearl · 朱砂 · 标准几何）。
     */
    resetAppearance() {
      this.theme = 'light'
      this.stylePreset = 'pearl'
      this.accent = 'vermilion'
      this.accentCustom = '#B23A2E'
      this.textColors = defaultTextColors()
      this.radius = 'md'
      this.density = 'comfy'
      this.fs = 'md'
      this.pad = 100
      this.mainGap = 1
      this.bgStrength = 55
      this.bgEffect = 'on'
      this.l2Opacity = 100
      this.l2Tint = 5
      this.l3Opacity = 100
      this.l4Opacity = 100
      this.fx = {
        ...this.fx,
        l2GlassEnabled: false, l3GlassEnabled: false, l4GlassEnabled: false,
        l2GlassBlur: 11, l2GlassSheen: 0.5,
      }
      this.persist()
    },
    // ---- 文字颜色（作者层）----
    setTextColorsEnabled(v: boolean) {
      this.textColors.enabled = v
      this.persist()
    },
    /** 设置某一主题下某一档文字色；传空串 = 该档回到预设。 */
    setTextColor(theme: Theme, tier: TextTier, hex: string) {
      const v = hex.trim()
      this.textColors[theme][tier] = HEX_RE.test(v) ? v : ''
      this.persist()
    },
    /** 清空自定义文字色；不传 theme 则两套主题一起清空。 */
    resetTextColors(theme?: Theme) {
      if (theme) this.textColors[theme] = { ink: '', ink2: '', ink3: '', ink4: '' }
      else this.textColors = defaultTextColors()
      this.persist()
    },
    setBgStrength(v: number) {
      this.bgStrength = v
      this.persist()
    },
    setBgEffect(e: BgEffect) {
      this.bgEffect = e
      this.persist()
    },
    setL2Opacity(v: number) {
      // 第47轮按用户反馈放开到 0：内容面 alpha 由滑块直控，0% = 完全透明（只剩亮边/高光塑形）。
      // 旧实现下限 40 是「怕看不清」的保守假设，但参考项目的通透感恰恰来自低 alpha。
      this.l2Opacity = Math.max(0, Math.min(100, Math.round(v)))
      this.persist()
    },
    setL2Tint(v: number) {
      this.l2Tint = Math.max(0, Math.min(30, Math.round(v)))
      this.persist()
    },
    setL3Opacity(v: number) {
      this.l3Opacity = Math.max(0, Math.min(100, Math.round(v)))
      this.persist()
    },
    setL4Opacity(v: number) {
      this.l4Opacity = Math.max(0, Math.min(100, Math.round(v)))
      this.persist()
    },
    // ---- 主题方案（第51轮）----
    /** 把当前外观导出为快照（只含外观层，字段清单见 ThemeSnapshot）。 */
    captureTheme(): ThemeSnapshot {
      return {
        theme: this.theme, stylePreset: this.stylePreset, accent: this.accent, accentCustom: this.accentCustom,
        // 深拷贝：快照必须与后续的手动调整解耦，否则再改文字色会「回头改掉」已保存的主题
        textColors: {
          enabled: this.textColors.enabled,
          light: { ...this.textColors.light },
          dark: { ...this.textColors.dark },
        },
        radius: this.radius, density: this.density, fs: this.fs, pad: this.pad, mainGap: this.mainGap,
        bgStrength: this.bgStrength, bgEffect: this.bgEffect,
        bgImage: this.bgImage, bgImageOpacity: this.bgImageOpacity, bgBlur: this.bgBlur,
        l2Opacity: this.l2Opacity, l2Tint: this.l2Tint, l3Opacity: this.l3Opacity, l4Opacity: this.l4Opacity,
        glass: {
          l2: this.fx.l2GlassEnabled, l3: this.fx.l3GlassEnabled, l4: this.fx.l4GlassEnabled,
          blur: this.fx.l2GlassBlur, sheen: this.fx.l2GlassSheen,
        },
      }
    },
    /**
     * 保存当前外观为「主题方案」。
     * 同名且 overwrite=false 时返回 exists（由 UI 二次确认后再带 overwrite=true 调用），
     * 这样"误点保存"不会悄悄覆盖一套已经调好的主题。
     */
    saveTheme(name: string, overwrite = false): { ok: boolean; reason?: 'exists' | 'limit'; id: string } {
      const nm = name.trim().slice(0, THEME_NAME_MAX) || `主题 ${this.savedThemes.length + 1}`
      const dup = this.savedThemes.find((t) => t.name === nm)
      if (dup && !overwrite) return { ok: false, reason: 'exists', id: dup.id }
      if (!dup && this.savedThemes.length >= THEME_LIMIT) return { ok: false, reason: 'limit', id: '' }
      const id = dup ? dup.id : makeThemeId()
      const item: SavedTheme = { id, name: nm, at: Date.now(), snapshot: this.captureTheme() }
      this.savedThemes = dup ? this.savedThemes.map((t) => (t.id === id ? item : t)) : [item, ...this.savedThemes]
      this.persist()
      return { ok: true, id }
    },
    /** 一键应用某套主题：一次性写回外观字段，只 persist 一次。 */
    applyTheme(id: string): boolean {
      const t = this.savedThemes.find((x) => x.id === id)
      const s = t ? normalizeSnapshot(t.snapshot) : null
      if (!s) return false
      this.theme = s.theme
      this.stylePreset = s.stylePreset
      this.accent = s.accent
      this.accentCustom = s.accentCustom
      this.textColors = s.textColors
      this.radius = s.radius
      this.density = s.density
      this.fs = s.fs
      this.pad = s.pad
      this.mainGap = s.mainGap
      this.bgStrength = s.bgStrength
      this.bgEffect = s.bgEffect
      this.bgImage = s.bgImage
      this.bgImageOpacity = s.bgImageOpacity
      this.bgBlur = s.bgBlur
      this.l2Opacity = s.l2Opacity
      this.l2Tint = s.l2Tint
      this.l3Opacity = s.l3Opacity
      this.l4Opacity = s.l4Opacity
      this.fx = {
        ...this.fx,
        l2GlassEnabled: s.glass.l2, l3GlassEnabled: s.glass.l3, l4GlassEnabled: s.glass.l4,
        l2GlassBlur: s.glass.blur, l2GlassSheen: s.glass.sheen,
      }
      this.persist()
      return true
    },
    deleteTheme(id: string) {
      this.savedThemes = this.savedThemes.filter((t) => t.id !== id)
      this.persist()
    },
    /** 当前外观是否与某套快照一致：两侧都先归一化，避免浮点/字段顺序造成的假「不匹配」。 */
    themeMatches(t: SavedTheme): boolean {
      const a = normalizeSnapshot(this.captureTheme())
      const b = normalizeSnapshot(t.snapshot)
      return !!a && !!b && JSON.stringify(a) === JSON.stringify(b)
    },
    // 音乐视觉特效 / 图层2玻璃 / 初始页3D：统一浅合并 + 逐字段钳制（见 clampFx）
    setFx(patch: Partial<FxPrefs>) {
      this.fx = { ...this.fx, ...clampFx(patch) }
      if (patch.quality) setFxQualityModule(this.fx.quality)   // 同步到特效引擎（全局单例）
      this.persist()
    },
    // ---- AI 设置 ----
    setAiDefault(s: 'boke' | 'dsh' | 'deepseek-web') {
      this.aiDefault = s
      this.persist()
    },
    setAiHarnessUrl(u: string) {
      this.aiHarnessUrl = u.trim()
      this.persist()
    },
    setAiWebUrl(u: string) {
      this.aiWebUrl = u.trim()
      this.persist()
    },
    setAiShowTools(v: boolean) {
      this.aiShowTools = v
      this.persist()
    },
    // ---- 智能体与检索（后端运行时配置 + 编辑器工具开关）----
    setAiRetrievalMode(m: 'fast' | 'balanced' | 'quality') {
      this.aiRetrievalMode = m
      this.persist()
    },
    setAiTopK(v: number) {
      this.aiTopK = Math.max(1, Math.min(20, Math.round(v)))
      this.persist()
    },
    setAiMinScore(v: number) {
      this.aiMinScore = Math.max(0, Math.min(0.95, v))
      this.persist()
    },
    setAiAllowWrite(v: boolean) {
      this.aiAllowWrite = v
      this.persist()
    },
    setAiZone(z: AiZone) {
      this.aiZone = z
      this.persist()
    },
    setAiTemperature(v: number) {
      this.aiTemperature = Math.max(0, Math.min(2, v))
      this.persist()
    },
    setAiChunkSize(v: number) {
      this.aiChunkSize = Math.max(100, Math.min(2000, Math.round(v)))
      this.persist()
    },
    setAiChunkOverlap(v: number) {
      this.aiChunkOverlap = Math.max(0, Math.min(400, Math.round(v)))
      this.persist()
    },
    setAiEmbedModel(m: string) {
      this.aiEmbedModel = m.trim()
      this.persist()
    },
    setAiSchema(patch: Partial<{ summary_len: number; tags: 'auto' | 'frontmatter' | 'none'; links: 'auto' | 'off' }>) {
      this.aiSchema = { ...this.aiSchema, ...patch }
      this.persist()
    },
    setAiQueryRewrite(v: boolean) {
      this.aiQueryRewrite = v
      this.persist()
    },
    setEditorAiTools(v: boolean) {
      this.editorAiTools = v
      this.persist()
    },
    setBlogView(v: BlogView) {
      this.blogView = v
      this.persist()
    },
    // 首页项目卡 → 展示页定位（就地切换 + 选中该项目）
    openShowcase(pickId: string) {
      this.showcasePick = pickId
      this.blogView = 'showcase'
      this.persist()
    },
    setBgImage(url: string) {
      this.bgImage = url
      this.persist()
    },
    setBgImageOpacity(v: number) {
      this.bgImageOpacity = Math.max(0, Math.min(100, Math.round(v)))
      this.persist()
    },
    setBgBlur(v: number) {
      this.bgBlur = Math.max(0, Math.min(30, Math.round(v)))
      this.persist()
    },
    setHomeProject(id: string, on: boolean) {
      this.homeProject = id
      this.showHomeProject = on
      this.persist()
    },
    setDocLines(on: boolean, step: number) {
      this.docLineNos = on
      this.docLineStep = step
      this.persist()
    },
    setBlogCap(v: number) {
      this.blogCap = v
      this.persist()
    },
    setShowCats(v: boolean) {
      this.showCats = v
      this.persist()
    },
    setShowTags(v: boolean) {
      this.showTags = v
      this.persist()
    },
    // ---- API Key 列表（作者层；经 /api/settings/ai 同步到后端，供 Agent 真实使用）----
    addApiKey(item: Omit<ApiKeyItem, 'id'>) {
      this.apiKeys.push({ ...item, id: `ak-${Date.now().toString(36)}` })
      this.persist()
      this.pushApiKeys()
    },
    updateApiKey(id: string, patch: Partial<ApiKeyItem>) {
      const k = this.apiKeys.find((x) => x.id === id)
      if (k) Object.assign(k, patch)
      this.persist()
      this.pushApiKeys()
    },
    removeApiKey(id: string) {
      this.apiKeys = this.apiKeys.filter((x) => x.id !== id)
      this.persist()
      this.pushApiKeys()
    },
    // 把已启用 Key 推送到后端 runtime_settings（作者写入接口；匿名/离线时静默失败）
    async pushApiKeys() {
      try {
        const { settingsApi } = await import('@/api/settings')
        await settingsApi.putLlmKeys({ llm_keys: this.apiKeys.map((k) => ({ ...k })) })
        this.llmActive = null
      } catch { /* 未登录/离线：仅本地保存 */ }
    },
    // 从后端拉取 LLM 账号（作者视角；后端有数据即视为权威，覆盖本地）
    async pullApiKeys() {
      try {
        const { settingsApi } = await import('@/api/settings')
        const r = await settingsApi.getLlmKeys()
        if (r.active) this.llmActive = r.active
        if (Array.isArray(r.llm_keys) && r.llm_keys.length) {
          const local = this.apiKeys
          // 后端为空值 key（脱敏）不回写本地已有的明文 key，避免覆盖真实密钥
          this.apiKeys = r.llm_keys.map((b) => {
            const prev = local.find((x) => x.id === b.id)
            if (prev && !b.key) return { ...prev, ...b, key: prev.key }
            return { ...b }
          })
          this.persist()
        }
      } catch { /* 未登录/离线：保持本地 */ }
    },
    // ---- 侧栏组件（作者层，按页面方案分套；会话层仅 enabled 覆盖）----
    setWidgetPage(p: WidgetPage) {
      this.widgetPage = p
      this.ensurePageWidgets(p)
    },
    // 确保某页面方案存在组件（缺失时用默认清单生成）
    ensurePageWidgets(page: WidgetPage) {
      if (!this.widgets.some((w) => w.page === page)) {
        this.widgets.push(...defaultWidgetsFor(page))
        this.persist()
      }
    },
    saveWidgets(list: WidgetItem[]) {
      // 替换当前页面方案的组件，保留其他页方案
      const others = this.widgets.filter((w) => w.page !== this.widgetPage)
      this.widgets = [...others, ...list]
      this.persist()
    },
    toggleWidget(id: string, on?: boolean) {
      const w = this.widgets.find((x) => x.id === id && x.page === this.widgetPage)
      if (w) w.enabled = on !== undefined ? on : !w.enabled
      this.persist()
    },
    // 添加组件：从注册表补齐，或新建自定义（plugin）组件
    addWidget(def: { id?: string; type: 'system' | 'plugin'; title: string; slot: 'left' | 'right'; defaultConfig?: Record<string, unknown> }) {
      const order = this.widgets.reduce((m, w) => Math.max(m, w.order), -1) + 1
      this.widgets.push({
        id: def.id || `wg-${Date.now().toString(36)}`,
        type: def.type, title: def.title, slot: def.slot, enabled: true, order,
        page: this.widgetPage,
        config: def.defaultConfig ? { ...def.defaultConfig } : {},
      })
      this.persist()
    },
    removeWidget(id: string) {
      this.widgets = this.widgets.filter((w) => !(w.id === id && w.page === this.widgetPage))
      this.persist()
    },
    // 在当前页面方案内拖拽/按钮排序：from/to 为「启用组件」数组下标（对应右侧/中间的可视顺序）
    reorderColumn(slot: 'left' | 'right', from: number, to: number) {
      const col = this.widgets.filter((w) => w.page === this.widgetPage && w.slot === slot && w.enabled).sort((a, b) => a.order - b.order)
      if (from < 0 || from >= col.length || to < 0 || to >= col.length || from === to) return
      const [m] = col.splice(from, 1)
      col.splice(to, 0, m)
      const en = new Set(col)
      const norm = (s: 'left' | 'right') => {
        const arr = this.widgets.filter((w) => w.page === this.widgetPage && w.slot === s).sort((a, b) => a.order - b.order)
        const enabled = s === slot ? col : arr.filter((w) => w.enabled)
        const disabled = arr.filter((w) => !enabled.includes(w))
        enabled.concat(disabled).forEach((w, k) => { w.order = k })
      }
      norm('left')
      norm('right')
      this.persist()
    },
    // 会话层临时开关组件（写 sessionOverrides，key 含页面方案，不污染作者层）
    toggleWidgetSession(id: string, on: boolean, page?: WidgetPage) {
      const p = page || this.widgetPage
      const ov = (this.sessionOverrides.widgetsEnabled as Record<string, boolean> | undefined) || {}
      ov[`${p}:${id}`] = on
      this.sessionOverrides = { ...this.sessionOverrides, widgetsEnabled: ov }
      const w = this.widgets.find((x) => x.id === id && x.page === p)
      if (w) w.enabled = on
      this.persistSession()
    },
    setCol(key: keyof typeof this.cols, val: number) {
      this.cols[key] = val
      try { localStorage.setItem(LS_COLS, JSON.stringify({ version: 2, cols: this.cols })) } catch { /* ignore */ }
    },
    setLayout(l: Layout) {
      this.layout = l
    },
    toast(msg: string) {
      this.toastText = msg
      this.toastOn = true
      clearTimeout(this._toastTimer)
      this._toastTimer = setTimeout(() => { this.toastOn = false }, 2200)
    },
    persistSession() {
      try {
        sessionStorage.setItem(LS_SESSION, JSON.stringify(this.sessionOverrides))
      } catch { /* ignore */ }
    },
    persist() {
      if (this.layer === 'session') {
        // 访客（未登录）：仅写会话覆盖（退出即删，不污染偏好桶，见 ui.spec 的会话层隔离测试）
        if (!useAuthStore().user) {
          this.sessionOverrides = {
            ...this.sessionOverrides,
            theme: this.theme, fs: this.fs, fsV: FS_PERSIST_V, accent: this.accent, accentCustom: this.accentCustom,
            blogCap: this.blogCap, showCats: this.showCats, showTags: this.showTags,
            heroMusic: this.heroMusic,
            // 初始页动效强度 / 滚轮灵敏度属 Hero 自身维度，随会话覆盖一起留存
            heroFx: this.heroFx,
            heroWheelSens: this.heroWheelSens,
          }
          this.persistSession()
          return
        }
        // 已登录用户（author/reader）在博客（会话层）改的核心偏好，直接并入个人偏好桶：
        // 否则刷新/新开标签页会回落到旧默认（如残留的暗色）→ 修复「选亮色后背景变暗」的主题冲突。
        try {
          const key = userBucket()
          const prev = JSON.parse(localStorage.getItem(key) || 'null') || {}
          localStorage.setItem(key, JSON.stringify({
            ...prev,
            theme: this.theme, fs: this.fs, fsV: FS_PERSIST_V, accent: this.accent, accentCustom: this.accentCustom,
            blogCap: this.blogCap, showCats: this.showCats, showTags: this.showTags,
            savedThemes: this.savedThemes,
            heroMusic: this.heroMusic,
            heroFx: this.heroFx,
            heroWheelSens: this.heroWheelSens,
          }))
        } catch { /* ignore */ }
        return
      }
      try {
        localStorage.setItem(userBucket(), JSON.stringify({
          theme: this.theme, fs: this.fs, fsV: FS_PERSIST_V,
          accent: this.accent, accentCustom: this.accentCustom, radius: this.radius, density: this.density,
          stylePreset: this.stylePreset,
          textColors: this.textColors,
          savedThemes: this.savedThemes,
          bgStrength: this.bgStrength, bgEffect: this.bgEffect, pad: this.pad,
          mainGap: this.mainGap,
          l2Opacity: this.l2Opacity, l2Tint: this.l2Tint, l3Opacity: this.l3Opacity, l4Opacity: this.l4Opacity,
          bgImage: this.bgImage, bgImageOpacity: this.bgImageOpacity, bgBlur: this.bgBlur,
          aiDefault: this.aiDefault,
          heroFx: this.heroFx,
          heroWheelSens: this.heroWheelSens,
          heroMusic: this.heroMusic,
          aiHarnessUrl: this.aiHarnessUrl, aiWebUrl: this.aiWebUrl, aiShowTools: this.aiShowTools,
          aiRetrievalMode: this.aiRetrievalMode, aiTopK: this.aiTopK, aiMinScore: this.aiMinScore,
          aiAllowWrite: this.aiAllowWrite,
          aiZone: this.aiZone, aiTemperature: this.aiTemperature, aiChunkSize: this.aiChunkSize,
          aiChunkOverlap: this.aiChunkOverlap, aiEmbedModel: this.aiEmbedModel, aiSchema: this.aiSchema,
          aiQueryRewrite: this.aiQueryRewrite,
          editorAiTools: this.editorAiTools,
          blogCap: this.blogCap, showCats: this.showCats, showTags: this.showTags,
          showcaseGithub: this.showcaseGithub, showcaseDownload: this.showcaseDownload,
          showHomeProject: this.showHomeProject, homeProject: this.homeProject,
          docLineNos: this.docLineNos, docLineStep: this.docLineStep,
          widgets: this.widgets, apiKeys: this.apiKeys,
          fx: this.fx,
        }))
      } catch { /* ignore */ }
    },
    restore() {
      try {
        // heroOnce 不做持久化恢复：仅内存态，刷新/新开页面后回到初始页（默认 false → 封面重现）
        const c = JSON.parse(localStorage.getItem(LS_COLS) || 'null')
        // 仅采纳新 schema(v2)。旧 schema 落空 → 保证「左右默认对称 300px」生效
        if (c && c.version === 2 && c.cols) this.cols = { ...this.cols, ...c.cols }
        // 按身份读偏好桶：登录用户 boke-ui.<username>，访客 boke-ui
        const u = JSON.parse(localStorage.getItem(userBucket()) || 'null')
        if (u) {
          if (u.theme) this.theme = u.theme
          if (u.fs) this.fs = normalizeFs(u.fs, u.fsV === FS_PERSIST_V)
          if (u.accent) this.accent = u.accent
          if (typeof u.accentCustom === 'string') this.accentCustom = u.accentCustom
          if (u.radius) this.radius = u.radius
          if (u.density) this.density = u.density
          if (u.stylePreset === 'apple' || u.stylePreset === 'mono' || u.stylePreset === 'graphite' || u.stylePreset === 'pearl') this.stylePreset = u.stylePreset
          if (u.textColors) this.textColors = normalizeTextColors(u.textColors)
          if (Array.isArray(u.savedThemes)) this.savedThemes = normalizeSavedThemes(u.savedThemes)
          if (typeof u.bgStrength === 'number') this.bgStrength = u.bgStrength
          if (u.bgEffect) this.bgEffect = u.bgEffect
          if (typeof u.l2Opacity === 'number') this.l2Opacity = u.l2Opacity
          if (typeof u.l2Tint === 'number') this.l2Tint = u.l2Tint
          // 第45轮迁移：旧三层模型的 l3Opacity 实际控制「浮层」，迁到新的 l4Opacity；
          // 新 l3（容器面）从 100 起，避免老用户把容器面一并压透。
          if (typeof u.l4Opacity === 'number') this.l4Opacity = u.l4Opacity
          else if (typeof u.l3Opacity === 'number') {
            this.l4Opacity = u.l3Opacity
            this.l3Opacity = 100
          }
          if (typeof u.l3Opacity === 'number' && typeof u.l4Opacity === 'number') this.l3Opacity = u.l3Opacity
          if (typeof u.bgImage === 'string') this.bgImage = u.bgImage
          if (typeof u.bgImageOpacity === 'number') this.bgImageOpacity = u.bgImageOpacity
          if (typeof u.bgBlur === 'number') this.bgBlur = u.bgBlur
          if (typeof u.heroFx === 'number') this.heroFx = u.heroFx
          if (typeof u.heroWheelSens === 'number') this.heroWheelSens = Math.max(200, Math.min(2000, u.heroWheelSens))
          if (u.heroMusic && typeof u.heroMusic === 'object') {
            const m = u.heroMusic as Partial<HeroMusic>
            this.heroMusic = {
              enabled: m.enabled !== false,
              volume: typeof m.volume === 'number' ? Math.max(0, Math.min(100, Math.round(m.volume))) : 60,
              track: typeof m.track === 'string' ? m.track : '',
              loop: m.loop === 'one' ? 'one' : 'all',
            }
          }
          if (u.aiDefault === 'boke' || u.aiDefault === 'dsh' || u.aiDefault === 'deepseek-web') this.aiDefault = u.aiDefault
          if (typeof u.aiHarnessUrl === 'string') this.aiHarnessUrl = u.aiHarnessUrl
          if (typeof u.aiWebUrl === 'string') this.aiWebUrl = u.aiWebUrl
          if (typeof u.aiShowTools === 'boolean') this.aiShowTools = u.aiShowTools
          if (u.aiRetrievalMode === 'fast' || u.aiRetrievalMode === 'balanced' || u.aiRetrievalMode === 'quality') this.aiRetrievalMode = u.aiRetrievalMode
          if (typeof u.aiTopK === 'number') this.aiTopK = u.aiTopK
          if (typeof u.aiMinScore === 'number') this.aiMinScore = u.aiMinScore
          if (typeof u.aiAllowWrite === 'boolean') this.aiAllowWrite = u.aiAllowWrite
          if (u.aiZone === 'boke' || u.aiZone === 'ops' || u.aiZone === 'website' || u.aiZone === 'harness') this.aiZone = u.aiZone
          if (typeof u.aiTemperature === 'number') this.aiTemperature = u.aiTemperature
          if (typeof u.aiChunkSize === 'number') this.aiChunkSize = u.aiChunkSize
          if (typeof u.aiChunkOverlap === 'number') this.aiChunkOverlap = u.aiChunkOverlap
          if (typeof u.aiEmbedModel === 'string') this.aiEmbedModel = u.aiEmbedModel
          if (u.aiSchema && typeof u.aiSchema === 'object') this.aiSchema = { ...this.aiSchema, ...u.aiSchema }
          if (typeof u.aiQueryRewrite === 'boolean') this.aiQueryRewrite = u.aiQueryRewrite
          if (typeof u.editorAiTools === 'boolean') this.editorAiTools = u.editorAiTools
          if (typeof u.pad === 'number') this.pad = u.pad
          if (typeof u.mainGap === 'number') this.mainGap = Math.max(0.4, Math.min(1.9, u.mainGap))
          if (typeof u.blogCap === 'number') this.blogCap = u.blogCap
          if (typeof u.showCats === 'boolean') this.showCats = u.showCats
          if (typeof u.showTags === 'boolean') this.showTags = u.showTags
          if (typeof u.showcaseGithub === 'boolean') this.showcaseGithub = u.showcaseGithub
          if (typeof u.showcaseDownload === 'boolean') this.showcaseDownload = u.showcaseDownload
          if (typeof u.showHomeProject === 'boolean') this.showHomeProject = u.showHomeProject
          if (typeof u.homeProject === 'string') this.homeProject = u.homeProject
          if (typeof u.docLineNos === 'boolean') this.docLineNos = u.docLineNos
          if (typeof u.docLineStep === 'number') this.docLineStep = u.docLineStep
          if (Array.isArray(u.widgets)) {
            // 迁移：老配置无 page → 归入首页方案
            this.widgets = (u.widgets as WidgetItem[]).map((w) => ({ ...w, page: (w.page || 'home') as WidgetPage }))
          }
          if (Array.isArray(u.apiKeys)) this.apiKeys = u.apiKeys
          if (u.fx && typeof u.fx === 'object') {
            this.fx = { ...this.fx, ...clampFx(u.fx as Partial<FxPrefs>) }
            setFxQualityModule(this.fx.quality)   // 恢复后同步质量档到特效引擎
          }
          // 迁移：目录组件仅属于「详情」方案（首页/关于不再显示目录）
          this.widgets = this.widgets.filter((w) => !(w.id === 'toc' && w.page === 'home'))
        }
        // 迁移（第49轮）：舞台底色默认改墨黑。老桶里可能存着旧的 'theme'（上一版默认值），
        // 只强制迁移一次；迁移后再手动切回「跟随主题」不会被覆盖（标记写在独立 key，不污染偏好桶）。
        const STAGE_ENV_KEY = 'boke-stage-env-ink-v1'
        if (!localStorage.getItem(STAGE_ENV_KEY)) {
          this.fx.stageEnv = 'ink'
          try { localStorage.setItem(STAGE_ENV_KEY, '1') } catch { /* 隐私模式：本次会话仍生效 */ }
        }
        // 三套页面方案兜底：缺失的用默认清单补齐（含首次使用）
        for (const p of ['home', 'detail', 'about'] as WidgetPage[]) {
          const has = this.widgets.some((w) => w.page === p)
          // 详情方案：若为空或仅剩目录（迁移自首页）→ 用含目录的完整默认方案
          if (p === 'detail' && this.widgets.filter((w) => w.page === p).length <= 1) {
            this.widgets = this.widgets.filter((w) => w.page !== p)
            this.widgets.push(...defaultWidgetsFor(p))
          } else if (!has) {
            this.widgets.push(...defaultWidgetsFor(p))
          }
        }
        this._widgetsInited = true
        this.persist()
        // 访客会话覆盖（仅博客相关键；登录用户走个人偏好桶，不叠加访客会话）
        if (!useAuthStore().user) {
          const s = JSON.parse(sessionStorage.getItem(LS_SESSION) || 'null')
          if (s) {
            this.sessionOverrides = s
            if (s.theme) this.theme = s.theme
            if (s.fs) this.fs = normalizeFs(s.fs, s.fsV === FS_PERSIST_V)
            if (s.accent) this.accent = s.accent
            if (typeof s.blogCap === 'number') this.blogCap = s.blogCap
            if (typeof s.showCats === 'boolean') this.showCats = s.showCats
            if (typeof s.showTags === 'boolean') this.showTags = s.showTags
            if (s.heroMusic && typeof s.heroMusic === 'object') this.heroMusic = { ...this.heroMusic, ...s.heroMusic }
            // 访客在博客层调整的初始页动效强度（同 persist 的会话覆盖写入）
            if (typeof s.heroFx === 'number') this.heroFx = s.heroFx
            if (typeof s.heroWheelSens === 'number') this.heroWheelSens = Math.max(200, Math.min(2000, s.heroWheelSens))
            const we = s.widgetsEnabled as Record<string, boolean> | undefined
            if (we && Array.isArray(this.widgets)) {
              for (const w of this.widgets) {
                const k = `${w.page}:${w.id}`
                // 兼容旧 key（无页面前缀 → 视为首页方案）
                if (typeof we[k] === 'boolean') w.enabled = we[k]
                else if (w.page === 'home' && typeof we[w.id] === 'boolean') w.enabled = we[w.id]
              }
            }
          }
        }
      } catch { /* ignore */ }
    },
  },
})
