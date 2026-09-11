import { defineStore } from 'pinia'
import { defaultWidgetsFor } from '@/components/widgets/registry'
import { authApi } from '@/api/auth'
import { useAuthStore } from './auth'

export type Mode = 'blog' | 'kb'
export type Theme = 'light' | 'dark'
// 界面字号档位（基准 px 见 App.vue FS_BASE）：xs 紧凑 12 / sm 偏小 13 / md 标准 14 / lg 偏大 16 / xl 放大 18
export type Fs = 'xs' | 'sm' | 'md' | 'lg' | 'xl'
export type Layout = 'cols-1' | 'cols-2'
export type Accent = 'violet' | 'sky' | 'emerald' | 'rose' | 'amber' | 'custom'
export type Radius = 'sm' | 'md' | 'lg'
export type Density = 'cozy' | 'comfy' | 'loose'
export type BgEffect = 'on' | 'off'
export type GlassType = 'glass' | 'liquid' | 'solid'
// 预设风格：控制中性色（纸面/墨色/描边/阴影）与整体质感；强调色仍独立可调
export type StylePreset = 'apple' | 'mono' | 'graphite' | 'pearl'
export type SettingsTab = '' | 'personal' | 'account' | 'ai' | 'retrieve' | 'compile' | 'blog' | 'infra' | 'eval'
export type AiZone = 'boke' | 'website' | 'harness'   // AI 设置三子块
export type BlogTab = 'blog' | 'sidebar' | 'showcase' | 'about'
export type BlogView = 'home' | 'about' | 'showcase'   // 博客顶栏三视图（就地切换，不走路由）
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
    accent: 'violet' as Accent,
    accentCustom: '#5E5CE6',            // 自选强调色（hex），仅 accent==='custom' 时生效
    radius: 'md' as Radius,
    density: 'comfy' as Density,
    stylePreset: 'apple' as StylePreset,   // 预设风格：控制中性色与质感；强调色仍独立可调
    bgStrength: 55,
    bgEffect: 'on' as BgEffect,
    // 玻璃通透度：0~80，统一驱动顶栏(--tb-a/图层3)与博客卡片(--surf-a/图层2)的透明度
    glass: 22,
    // 图层2（内容面卡片）通透度：0~100，独立于顶栏，默认 96
    l2Opacity: 96,
    // 图层2 淡色相：0~30，内容面背景混入很淡的品牌色，区分白色之间
    l2Tint: 8,
    // 图层1（背景壁纸）：图片 URL（经 /api/upload/image 上传）+ 不透明度 + 玻璃模糊
    bgImage: '',
    bgImageOpacity: 70,
    bgBlur: 12,
    // 玻璃效果类型：玻璃 / 液态玻璃 / 实底（默认实底无玻璃，仅作用于大容器，细节仍实底）
    glassType: 'solid' as GlassType,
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
    // 读者设置弹窗（博客层）：读者在博客打开「账号与个性化」设置（瞬态，不进持久化）
    readerSettings: false,
    // 组件统一弹窗（第29轮需求②）：当前弹出大面板的 widget id（''=关闭；瞬态，不进持久化）
    widgetPopup: '' as string,
    // —— 初始页场景（访客层，瞬态不进持久化）——
    hero: 0,                             // 初始页滚动进度 0..1（滚轮驱动，联动顶栏/背景）
    heroFx: 60,                          // 初始页动效强度 0~100（粒子密度/光轨浓度，持久化）
    // 初始页「玻璃模糊」强度 0~30(px)（持久化）：只作用于背景底层的磨砂（backdrop 模糊），
    // 文字/播放器等前景始终保持清晰；与 heroFx 分属「清晰度」与「粒子密度」两个维度，可分别调节
    heroBlur: 14,
    // 初始页「玻璃面透明度」0~100（持久化）：-1 = 未手动调整（跟随默认观感）。
    // 需求：初始页玻璃底色的浓淡必须与图层1/2/3 的调节完全解耦——它只作用于 Hero 自己的玻璃面，
    // 不改壁纸、不改内容面、不改顶栏；数值越高越透（露出身后壁纸/页面底色），越低越接近不透明纯色面。
    heroTransparency: -1,
    heroOn: false,                       // 初始页是否在线（驱动顶栏隐藏/淡入，离开时复位）
    heroOnce: false,                     // 初始页是否已看过（仅内存态：刷新/新开页面即重现初始页，登录后也会复位）
    // —— 初始页音乐个性化（随偏好桶持久化；BlogHero/GalaxyPlayer 消费）——
    heroMusic: { enabled: true, volume: 60, track: '', loop: 'all' } as HeroMusic,
    // 门禁意图标：用户点击「知识库」但尚未登录时置位，登录成功后自动进入
    _pendingKb: false,
    toastText: '',
    toastOn: false,
    _toastTimer: 0 as unknown as ReturnType<typeof setTimeout>,
    // 列宽（可拖拽，作者层持久化）
    cols: { bl: 300, br: 300, b_l: 300, b_r: 300 },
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
    // 组件统一弹窗（第29轮需求②）：每个 widget 均可弹出的大面板，同一时刻仅一个
    openWidgetPopup(id: string) { this.widgetPopup = id },
    closeWidgetPopup() { this.widgetPopup = '' },
    // 初始页滚动进度（瞬态）：驱动顶栏/背景/文案联动；离开初始页时归零
    setHero(v: number) {
      this.hero = Math.max(0, Math.min(1, v))
      if (this.hero <= 0.001) this.hero = 0
    },
    setHeroFx(v: number) {
      this.heroFx = Math.max(0, Math.min(100, Math.round(v)))
      this.persist()
    },
    setHeroBlur(v: number) {
      // 钳制到 0~30px：0 = 背景不磨砂（仅保留玻璃底色），值越大越接近毛玻璃质感
      this.heroBlur = Math.max(0, Math.min(30, Math.round(v)))
      this.persist()
    },
    setHeroTransparency(v: number) {
      // 钳制 0~100：越高越透（露出身后的壁纸/页面底色），越低越接近不透明纯色玻璃面。
      // 该维度只驱动初始页玻璃面自身（--hero-face-a），与图层1/2/3 的调节完全解耦
      this.heroTransparency = Math.max(0, Math.min(100, Math.round(v)))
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
    toggleTheme() {
      this.theme = this.theme === 'dark' ? 'light' : 'dark'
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
    setBgStrength(v: number) {
      this.bgStrength = v
      this.persist()
    },
    setBgEffect(e: BgEffect) {
      this.bgEffect = e
      this.persist()
    },
    setGlass(v: number) {
      this.glass = Math.max(0, Math.min(80, Math.round(v)))
      this.persist()
    },
    setL2Opacity(v: number) {
      // 口径与 UI 滑杆一致（40~100）：低于 40 内容面难以辨认
      this.l2Opacity = Math.max(40, Math.min(100, Math.round(v)))
      this.persist()
    },
    setL2Tint(v: number) {
      this.l2Tint = Math.max(0, Math.min(30, Math.round(v)))
      this.persist()
    },
    setGlassType(t: GlassType) {
      this.glassType = t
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
            // 初始页三项（动效/模糊/玻璃面透明度）同属 Hero 自身维度，随会话覆盖一起留存
            heroFx: this.heroFx, heroBlur: this.heroBlur, heroTransparency: this.heroTransparency,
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
            heroMusic: this.heroMusic,
            heroFx: this.heroFx, heroBlur: this.heroBlur, heroTransparency: this.heroTransparency,
          }))
        } catch { /* ignore */ }
        return
      }
      try {
        localStorage.setItem(userBucket(), JSON.stringify({
          theme: this.theme, fs: this.fs, fsV: FS_PERSIST_V,
          accent: this.accent, accentCustom: this.accentCustom, radius: this.radius, density: this.density,
          stylePreset: this.stylePreset,
          bgStrength: this.bgStrength, bgEffect: this.bgEffect, pad: this.pad, glass: this.glass,
          mainGap: this.mainGap,
          l2Opacity: this.l2Opacity, l2Tint: this.l2Tint,
          bgImage: this.bgImage, bgImageOpacity: this.bgImageOpacity, bgBlur: this.bgBlur,
          glassType: this.glassType, aiDefault: this.aiDefault,
          heroFx: this.heroFx, heroBlur: this.heroBlur, heroTransparency: this.heroTransparency,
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
          if (typeof u.bgStrength === 'number') this.bgStrength = u.bgStrength
          if (u.bgEffect) this.bgEffect = u.bgEffect
          if (typeof u.glass === 'number') this.glass = u.glass
          if (typeof u.l2Opacity === 'number') this.l2Opacity = u.l2Opacity
          if (typeof u.l2Tint === 'number') this.l2Tint = u.l2Tint
          if (typeof u.bgImage === 'string') this.bgImage = u.bgImage
          if (typeof u.bgImageOpacity === 'number') this.bgImageOpacity = u.bgImageOpacity
          if (typeof u.bgBlur === 'number') this.bgBlur = u.bgBlur
          if (u.glassType === 'glass' || u.glassType === 'liquid' || u.glassType === 'solid') this.glassType = u.glassType
          if (typeof u.heroFx === 'number') this.heroFx = u.heroFx
          if (typeof u.heroBlur === 'number') this.heroBlur = Math.max(0, Math.min(30, Math.round(u.heroBlur)))
          // -1 = 未手动调整（沿用默认观感），故下限取 -1
          if (typeof u.heroTransparency === 'number') this.heroTransparency = Math.max(-1, Math.min(100, Math.round(u.heroTransparency)))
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
          if (u.aiZone === 'boke' || u.aiZone === 'website' || u.aiZone === 'harness') this.aiZone = u.aiZone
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
          // 迁移：目录组件仅属于「详情」方案（首页/关于不再显示目录）
          this.widgets = this.widgets.filter((w) => !(w.id === 'toc' && w.page === 'home'))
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
            // 访客在博客层调整的初始页三项（同 persist 的会话覆盖写入）
            if (typeof s.heroFx === 'number') this.heroFx = s.heroFx
            if (typeof s.heroBlur === 'number') this.heroBlur = Math.max(0, Math.min(30, Math.round(s.heroBlur)))
            if (typeof s.heroTransparency === 'number') this.heroTransparency = Math.max(-1, Math.min(100, Math.round(s.heroTransparency)))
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
