<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useUiStore, type Accent, type ApiKeyItem, type BgEffect, type Density, type Fs, type Radius, type SettingsTab, type StylePreset } from '@/stores/ui'
import { useAccountStore } from '@/stores/account'
import { useAuthStore } from '@/stores/auth'
import { http, ApiError } from '@/api/client'
import { authApi, type ManagedUser } from '@/api/auth'
import type { AccountLink, AccountStyle } from '@/api/types'
import { settingsApi } from '@/api/settings'
import Icon from '@/components/Ui/Icon'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'
import SettingsBlog from '@/components/Ui/SettingsBlog.vue'
import InfraSettings from '@/components/Ui/InfraSettings.vue'
import EvalDashboard from '@/components/Ui/EvalDashboard.vue'
import RetrieveLab from '@/components/Ui/RetrieveLab.vue'
import HarnessZone from '@/components/Ui/HarnessZone.vue'
import CompileSchema from '@/components/Ui/CompileSchema.vue'

const ui = useUiStore()
const account = useAccountStore()
const auth = useAuthStore()

// 空 tab 视为「个性化」，保证进入设置后有可展示的面板；
// 读者（非作者）误入作者专属 tab 时矫正为「个性化」（在呈现层矫正，不改 store 语义：
// ui.spec 要求未登录时 setSettingsTab('infra') 原样保留；作者流程不受影响）
const AUTHOR_ONLY_TABS: ReadonlySet<string> = new Set(['ai', 'retrieve', 'compile', 'blog', 'infra', 'eval'])
const tab = computed(() => {
  const t = ui.settingsTab === '' ? 'personal' : ui.settingsTab
  return !auth.isAuthor && AUTHOR_ONLY_TABS.has(t) ? 'personal' : t
})

const accents: { k: Accent; c: string }[] = [
  { k: 'violet', c: '#5E5CE6' },
  { k: 'sky', c: '#0A84FF' },
  { k: 'emerald', c: '#30D158' },
  { k: 'rose', c: '#FF375F' },
  { k: 'amber', c: '#FF9F0A' },
]
const radii: { k: Radius; t: string }[] = [
  { k: 'sm', t: '圆润' }, { k: 'md', t: '标准' }, { k: 'lg', t: '饱满' },
]
const densities: { k: Density; t: string }[] = [
  { k: 'cozy', t: '紧凑' }, { k: 'comfy', t: '舒适' }, { k: 'loose', t: '宽松' },
]
// 界面字号档位（基准 px，见 App.vue FS_BASE）：影响全站文字，标题/导航/正文按比例联动
const fonts: { k: Fs; t: string }[] = [
  { k: 'xs', t: '紧凑 12' }, { k: 'sm', t: '偏小 13' }, { k: 'md', t: '标准 14' },
  { k: 'lg', t: '偏大 16' }, { k: 'xl', t: '放大 18' },
]
// 当前字号基准 px（与 App.vue FS_BASE 对齐，用于字号块实时预览）
const FS_PX: Record<Fs, number> = { xs: 12, sm: 13, md: 14, lg: 16, xl: 18 }
const glassTypes: { k: 'glass' | 'liquid' | 'solid'; t: string; d: string }[] = [
  { k: 'glass', t: '玻璃', d: '磨砂通透' },
  { k: 'liquid', t: '液态玻璃', d: '圆润+描边' },
  { k: 'solid', t: '实底', d: '不透明' },
]
// 预设风格：控制黑白灰主色调与整体质感（纸面/墨色/描边/阴影），强调色仍独立可调
const stylePresets: { k: StylePreset; t: string; d: string }[] = [
  { k: 'apple', t: '苹果', d: '纯白凝练' },
  { k: 'mono', t: '单色', d: '纯黑白灰' },
  { k: 'graphite', t: '石墨', d: '暖灰哑光' },
  { k: 'pearl', t: '珍珠', d: '暖白柔和' },
]
// 记录侧「AI 对话」可切换的外部服务（仅 DeepSeek Harness 与 DeepSeek 官网；Boke Agent 为 LLMwiki 的 AI 管理员，不作为对话服务）
// 三服务统一为品牌系：Boke Agent=紫品牌 / Harness=蓝 brand-2 / 官网=青 brand-3
const aiSvcList: { id: 'dsh' | 'deepseek-web'; name: string; kindLabel: string }[] = [
  { id: 'dsh', name: 'DeepSeek Harness', kindLabel: '本地服务' },
  { id: 'deepseek-web', name: 'DeepSeek 官网', kindLabel: '网页' },
]
// ---- 智能体与检索：检索模式 / Top-K / 写回权限（后端运行时配置）----
const retrievalModes: { k: 'fast' | 'balanced' | 'quality'; t: string; d: string }[] = [
  { k: 'fast', t: '极速', d: '仅 Wiki · 快' },
  { k: 'balanced', t: '平衡', d: '级联 · 推荐' },
  { k: 'quality', t: '严谨', d: '全量 · 准' },
]
// 进入检索/编译/AI 设置分类时从后端拉取运行时配置（覆盖本地缓存）；
// immediate：博客层读者弹窗每次打开都会重新挂载本组件（kb 层为常驻挂载），
// 首帧即需按当前 tab 初始化（读者资料回填 / 音乐曲目拉取），故对初始值也执行一次
watch(tab, (t) => {
  // immediate 首次回调发生在 setup 同步阶段，而 rp/managedUsers 等在下方才声明（TDZ），
  // 故统一推迟到微任务执行：既保证弹窗首帧即初始化，又不打断 setup 完整求值
  queueMicrotask(() => runTabInit(t))
}, { immediate: true })
async function runTabInit(t: SettingsTab) {
  if (t === 'ai') ui.pullApiKeys()
  if (t === 'account') { initReaderProfile(); loadUsers() }
  if (t === 'personal') loadMusicTracks()
  if (t !== 'retrieve' && t !== 'compile' && t !== 'ai') return
  try {
    const s = await settingsApi.getAgent()
    ui.aiRetrievalMode = s.retrieval_mode
    ui.aiTopK = s.top_k
    ui.aiMinScore = s.min_score
    ui.aiAllowWrite = s.agent_allow_write
    ui.aiTemperature = s.temperature
    ui.aiChunkSize = s.chunk_size
    ui.aiChunkOverlap = s.chunk_overlap
    ui.aiEmbedModel = s.embedding_model
    ui.setAiSchema({ ...s.schema })
  } catch { /* 后端离线时保持本地缓存 */ }
}
// 变更即推送到后端（即改即生效）；失败仅提示，不阻塞本地显示
async function pushAgent() {
  try {
    await settingsApi.putAgent({
      retrieval_mode: ui.aiRetrievalMode,
      top_k: ui.aiTopK,
      min_score: ui.aiMinScore,
      agent_allow_write: ui.aiAllowWrite,
      temperature: ui.aiTemperature,
      chunk_size: ui.aiChunkSize,
      chunk_overlap: ui.aiChunkOverlap,
      embedding_model: ui.aiEmbedModel,
      schema: { ...ui.aiSchema },
    })
  } catch { ui.toast('智能体设置保存失败（后端离线？）') }
}
function pickRetrieval(m: 'fast' | 'balanced' | 'quality') {
  ui.setAiRetrievalMode(m)
  pushAgent()
}
function pickTopK(v: number) {
  ui.setAiTopK(v)
  pushAgent()
}
function pickMinScore(v: number) {
  ui.setAiMinScore(v)
  pushAgent()
}
function toggleAllowWrite(v: boolean) {
  ui.setAiAllowWrite(v)
  pushAgent()
}
// —— BokeAgent 全链路配置：改即推送后端 ——
function pickTemperature(v: number) { ui.setAiTemperature(v); pushAgent() }
function pickChunkSize(v: number) { ui.setAiChunkSize(v); pushAgent() }
function pickChunkOverlap(v: number) { ui.setAiChunkOverlap(v); pushAgent() }
function setEmbedModel(v: string) { ui.setAiEmbedModel(v); pushAgent() }
function setSchema(patch: Parameters<typeof ui.setAiSchema>[0]) { ui.setAiSchema(patch); pushAgent() }
// AI 设置三子块页签
const aiZones: { k: 'boke' | 'website' | 'harness'; t: string; d: string; ic: 'chat' | 'link' | 'kb' }[] = [
  { k: 'boke', t: 'Boke Agent', d: '温度/工具/Skill/API · 全链路', ic: 'chat' },
  { k: 'website', t: 'DeepSeek 官网', d: '内嵌 · 扫码登录', ic: 'link' },
  { k: 'harness', t: 'DeepSeek Harness', d: '连通性 · 插件桥后续', ic: 'kb' },
]
// 检索与生成：全流程流水线梗概
const pipelineStages: { key: string; t: string; done: boolean }[] = [
  { key: 'chunk', t: '切分', done: true },
  { key: 'embed', t: '向量化', done: true },
  { key: 'query', t: 'Query 预处理', done: true },
  { key: 'retrieve', t: '检索', done: true },
  { key: 'enhance', t: '增强/兜底', done: false },
  { key: 'post', t: '后处理', done: false },
]
function pipeSub(key: string): string {
  return { chunk: '分块+重叠', embed: '哈希/远程', query: '改写', retrieve: '模式+TopK', enhance: '置信度/HyDE', post: '引用/风格' }[key] || ''
}
const linkKeys = ['github', 'rss', 'mail']
function linkIconFor(id: string): string {
  return linkKeys.includes(id) ? id : 'link'
}
function addLink() {
  if (!account.data) return
  const links = account.data.links || (account.data.links = [])
  links.push({ id: `custom-${Date.now().toString(36)}`, label: '', url: '', show: true })
}
function removeLink(id: string) {
  if (!account.data) return
  const links = account.data.links || []
  const i = links.findIndex((l) => l.id === id)
  if (i >= 0) links.splice(i, 1)
}
const avatarStyles: { k: AccountStyle; t: string; d: string }[] = [
  { k: 'none', t: '无边框', d: '纯直角' },
  { k: 'ring', t: '圆环', d: '同心渐变' },
  { k: 'accent', t: '强调色', d: '品牌描边' },
  { k: 'gradient', t: '渐变', d: '线性渐变' },
]
// 修改密码（即时生效，其余会话退出）
// pwOpen：默认折叠，点击「修改密码」标题展开表单，避免平铺三行密码框
const pw = reactive({ old: '', next: '', confirm: '' })
const pwOpen = ref(false)
const pwBusy = ref(false)
async function changePassword() {
  if (pwBusy.value) return
  if (!pw.old || !pw.next) { ui.toast('请填写旧密码与新密码'); return }
  if (pw.next.length < 6) { ui.toast('新密码至少 6 位'); return }
  if (pw.next !== pw.confirm) { ui.toast('两次输入的新密码不一致'); return }
  pwBusy.value = true
  try {
    await authApi.changePassword(pw.old, pw.next)
    pw.old = pw.next = pw.confirm = ''
    ui.toast('密码已修改，其它会话已退出')
  } catch (e) {
    ui.toast((e as Error)?.message || '修改失败')
  } finally { pwBusy.value = false }
}
const providers = [
  { k: 'demo', t: '演示模式（内置回答）' },
  { k: 'doubao', t: '豆包（火山方舟）' },
  { k: 'openai', t: 'OpenAI 兼容' },
]

// ---- 读者资料编辑（PUT /auth/me/profile；作者名片走 account.md，不在此列）----
const rp = reactive({ display_name: '', bio: '', avatar_style: 'ring' as AccountStyle })
const rpLinks = ref<AccountLink[]>([])
const rpBusy = ref(false)
function initReaderProfile() {
  if (!auth.loggedIn || auth.isAuthor) return
  const p = auth.user?.profile
  if (!p) return
  rp.display_name = p.display_name || ''
  rp.bio = p.bio || ''
  rp.avatar_style = p.avatar_style || 'ring'
  rpLinks.value = (p.links || []).map((l) => ({ ...l }))
}
async function saveReaderProfile() {
  if (rpBusy.value) return
  rpBusy.value = true
  try {
    await auth.updateProfile({
      display_name: rp.display_name.trim(),
      bio: rp.bio,
      avatar_style: rp.avatar_style,
      links: rpLinks.value,
    })
    ui.toast('资料已保存')
  } catch (e) {
    ui.toast((e as Error)?.message || '保存失败')
  } finally { rpBusy.value = false }
}
function addReaderLink() {
  rpLinks.value.push({ id: `custom-${Date.now().toString(36)}`, label: '', url: '', show: true })
}
function removeReaderLink(id: string) {
  const i = rpLinks.value.findIndex((l) => l.id === id)
  if (i >= 0) rpLinks.value.splice(i, 1)
}

// ---- 用户管理（仅作者）：列表 / 重置密码（内联输入）/ 删除（二次确认）----
const managedUsers = ref<ManagedUser[]>([])
const usersLoading = ref(false)
const pwdTarget = ref<ManagedUser | null>(null)
const newPwd = ref('')
const pwdBusy = ref(false)
async function loadUsers() {
  if (!auth.isAuthor) return
  usersLoading.value = true
  try { managedUsers.value = await authApi.listUsers() }
  catch { /* 后端离线时保留旧列表 */ }
  finally { usersLoading.value = false }
}
async function submitResetPwd() {
  const u = pwdTarget.value
  if (!u || pwdBusy.value) return
  if (newPwd.value.length < 6) { ui.toast('新密码至少 6 位'); return }
  pwdBusy.value = true
  try {
    await authApi.resetUserPassword(u.id, newPwd.value)
    pwdTarget.value = null
    newPwd.value = ''
    ui.toast(`已重置 ${u.username} 的密码`)
  } catch (e) {
    ui.toast((e as Error)?.message || '重置失败')
  } finally { pwdBusy.value = false }
}
// 轻量二次确认弹层（与 KbMid 同款模式）：删除用户用
const cnf = ref<{ t: string; m: string; danger?: boolean; busy?: boolean; run: () => Promise<void> } | null>(null)
async function runConfirm() {
  const c = cnf.value
  if (!c) return
  c.busy = true
  try { await c.run() } finally { cnf.value = null }
}
function confirmDeleteUser(u: ManagedUser) {
  cnf.value = {
    t: '删除用户',
    m: `确定删除用户「${u.username}」？该操作不可恢复。`,
    danger: true,
    run: async () => {
      try {
        await authApi.deleteUser(u.id)
        managedUsers.value = managedUsers.value.filter((x) => x.id !== u.id)
        ui.toast(`已删除 ${u.username}`)
      } catch (e) {
        ui.toast((e as Error)?.message || '删除失败')
      }
    },
  }
}

// ---- 初始页音乐（个人偏好随 ui store 分桶持久化）----
const musicTracks = ref<{ id: string | number; name: string }[]>([])
async function loadMusicTracks() {
  try {
    const r = await http.get<{ tracks: { id: string | number; name: string }[] }>('/music')
    musicTracks.value = r.tracks || []
  } catch { /* 后端离线时仅保留当前选择 */ }
}

// 音乐库管理（上传/编辑/删除）已迁至侧边栏管理「音乐播放器」卡片左侧配置区
// （web/src/components/widgets/MusicLibraryConfig.vue，组件隔离）。
// 此处仅保留 musicTracks：供「初始页音乐」曲目下拉选择（只读列表，来自 /music）。

const avatarInput = ref<HTMLInputElement | null>(null)
// 自选强调色：色块 → 打开系统取色器 → 即时应用
const customAccentInput = ref<HTMLInputElement | null>(null)
function onPickCustomAccent() {
  if (ui.accent !== 'custom') ui.setAccent('custom')
  customAccentInput.value?.click()
}
function onCustomAccentInput(ev: Event) {
  ui.setAccentCustom((ev.target as HTMLInputElement).value)
}
// 图层1壁纸：上传图片（复用 /api/upload/image），存 URL 到 ui.bgImage
const wallpaperInput = ref<HTMLInputElement | null>(null)
async function onWallpaperChange(ev: Event) {
  const el = ev.target as HTMLInputElement
  const f = el.files?.[0]
  if (!f) return
  try {
    const r = await http.upload<{ url: string }>('/upload/image', f, 'file')
    ui.setBgImage(r.url)
    ui.toast('壁纸已应用')
  } catch (e) {
    // 401 由全局钩子引导登录；其它错误给出可读提示
    if (!(e instanceof ApiError && e.status === 401)) ui.toast('壁纸上传失败')
  }
  el.value = ''
}
// 关于页编辑
// 关于页内容由 SettingsBlog 管理（设置 → 博客 → 关于）

// API Key 列表表单
const apiEditing = ref(false)
const apiKeyShown = ref(false)
const apiForm = reactive<ApiKeyItem & { id: string }>({
  id: '', name: '', provider: 'demo', baseUrl: '', key: '', model: '', enabled: true,
})
function apiEdit(item?: ApiKeyItem) {
  apiEditing.value = true
  apiKeyShown.value = false
  if (item) { Object.assign(apiForm, item) }
  else {
    apiForm.id = ''; apiForm.name = ''; apiForm.provider = 'demo'
    apiForm.baseUrl = ''; apiForm.key = ''; apiForm.model = ''; apiForm.enabled = true
  }
}
function apiSave() {
  if (!apiForm.name.trim()) { ui.toast('请填写名称'); return }
  const payload = {
    name: apiForm.name.trim(), provider: apiForm.provider, baseUrl: apiForm.baseUrl.trim(),
    key: apiForm.key.trim(), model: apiForm.model.trim(), enabled: apiForm.enabled,
  }
  if (apiForm.id) ui.updateApiKey(apiForm.id, payload)
  else ui.addApiKey(payload)
  apiEditing.value = false
  ui.pushApiKeys().then(() => ui.toast('API 配置已保存到后端'))
}
const providerLabel = (p: string) => providers.find((x) => x.k === p)?.t || p

function onPickAvatar() { avatarInput.value?.click() }
async function onAvatarChange(ev: Event) {
  const el = ev.target as HTMLInputElement
  const f = el.files?.[0]
  if (!f) return
  const ok = await account.uploadAvatar(f)
  if (ok) ui.toast('头像已更新')
  el.value = ''
}
function nameInitial() {
  const n = (account.data?.name || '?').trim()
  return n ? n[0] : '?'
}
// 边框样式：即改即存（无需再点「保存账号」）
async function setAvatarStyle(k: AccountStyle) {
  if (!account.data || account.data.avatar_style === k) return
  account.data.avatar_style = k
  const ok = await account.save()
  if (ok) ui.toast('边框样式已保存')
}
// 初始页「透明度」滑杆回显：未手动调整(-1)时按当前上下文回显默认观感——
// 有壁纸时玻璃面全透(=100)；无壁纸时按主题默认遮罩浓度（浅色 28% / 深色 26%）
const heroTransparencyShown = computed(() =>
  ui.heroTransparency >= 0 ? ui.heroTransparency : (ui.bgImage ? 100 : (ui.theme === 'dark' ? 26 : 28))
)
// 滑杆填充比例：让自定义轨道按当前值着色（按 min~max 区间线性计算）
function rangeStyle(v: number, max = 100, min = 0) {
  const p = ((v - min) / (max - min)) * 100
  return { '--p': Math.max(0, Math.min(100, p)).toFixed(1) + '%' } as Record<string, string>
}
function applyKbSide(side: 'bl' | 'br', v: number) {
  ui.setCol(side, v)
}
// 侧栏组件管理（首页/详情/关于 + 展示页 + 关于页）已拆到 SettingsBlog
</script>

<template>
  <div class="set-panel-embed">
    <!-- ============ 个性化 ============ -->
    <template v-if="tab === 'personal'">
      <div class="sp-title">个性化</div>
      <div class="sp-desc">外观、分层玻璃与布局，即改即存。初始页与全局配色联动。</div>

      <div class="sp-block sp-block-grp">
        <div class="spb-grp">初始页</div>
        <div class="set-hint">仅作用于博客初始页 Hero 的动效呈现。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">初始页</div>
        <div class="set-row"><span class="set-t">动效强度</span><span class="set-v">{{ ui.heroFx }}%</span></div>
        <input class="set-range" type="range" min="0" max="100" :value="ui.heroFx" :style="rangeStyle(ui.heroFx)"
          @input="ui.setHeroFx(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">初始页「数字星球→银河系」的粒子密度。越高越绚烂；深色主题同步增强星轨浓度。</div>
        <div class="set-row"><span class="set-t">透明度</span><span class="set-v">{{ heroTransparencyShown }}%</span></div>
        <input class="set-range" type="range" min="0" max="100" :value="heroTransparencyShown"
          :style="rangeStyle(heroTransparencyShown)"
          @input="ui.setHeroTransparency(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">初始页玻璃面的浓淡：越高越透（露出身后的壁纸/页面底色），越低越接近纯色面。此项与图层1/2/3 的调节完全独立。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">初始页音乐</div>
        <div class="set-row">
          <span class="set-t">播放音乐</span>
          <button class="switch" :class="{ on: ui.heroMusic.enabled }"
            @click="ui.setHeroMusic({ enabled: !ui.heroMusic.enabled })"><i></i></button>
        </div>
        <template v-if="ui.heroMusic.enabled">
          <div class="set-row"><span class="set-t">音量</span><span class="set-v">{{ ui.heroMusic.volume }}%</span></div>
          <input class="set-range" type="range" min="0" max="100" :value="ui.heroMusic.volume"
            :style="rangeStyle(ui.heroMusic.volume)"
            @input="ui.setHeroMusic({ volume: Number(($event.target as HTMLInputElement).value) })" />
          <label class="fld"><span>曲目</span>
            <select :value="ui.heroMusic.track"
              @change="ui.setHeroMusic({ track: ($event.target as HTMLSelectElement).value })">
              <option value="">默认（列表第一首）</option>
              <option v-for="t in musicTracks" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
            </select>
          </label>
          <div class="set-row"><span class="set-t">循环方式</span>
            <span class="set-v">{{ ui.heroMusic.loop === 'one' ? '单曲循环' : '列表循环' }}</span></div>
          <div class="seg">
            <button class="seg-btn" :class="{ active: ui.heroMusic.loop === 'all' }"
              @click="ui.setHeroMusic({ loop: 'all' })">
              <span class="seg-t">列表循环</span><small class="seg-d">播完整个列表</small>
            </button>
            <button class="seg-btn" :class="{ active: ui.heroMusic.loop === 'one' }"
              @click="ui.setHeroMusic({ loop: 'one' })">
              <span class="seg-t">单曲循环</span><small class="seg-d">重复当前曲目</small>
            </button>
          </div>
        </template>
        <div class="set-hint">按身份分别记忆；进入初始页自动播放，侧栏播放器同步生效。</div>
      </div>

      <div class="sp-block sp-block-grp">
        <div class="spb-grp">外观与质感</div>
        <div class="set-hint">配色、字形与背景氛围：作用于博客与知识库的全局观感。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">强调色</div>
        <div class="swatches">
          <button v-for="a in accents" :key="a.k" class="sw" :class="{ active: ui.accent === a.k }"
            :style="{ background: a.c }" :title="a.k" @click="ui.setAccent(a.k)">
            <Icon v-if="ui.accent === a.k" name="check" :size="11" stroke="2.6" />
          </button>
          <button class="sw sw-custom" :class="{ active: ui.accent === 'custom' }"
            :style="{ background: ui.accentCustom }" title="自选颜色" @click="onPickCustomAccent">
            <Icon v-if="ui.accent === 'custom'" name="check" :size="11" stroke="2.6" />
          </button>
          <input ref="customAccentInput" type="color" :value="ui.accentCustom" style="display:none"
            @input="onCustomAccentInput" />
        </div>
        <div v-if="ui.accent === 'custom'" class="set-hint" style="margin-top:8px">
          已切换到自选颜色 <b style="color:var(--brand)">{{ ui.accentCustom }}</b>，点击色块即可更换。
        </div>
      </div>

      <div class="sp-block">
        <div class="spb-t">风格预设</div>
        <div class="seg">
          <button v-for="p in stylePresets" :key="p.k" class="seg-btn" :class="{ active: ui.stylePreset === p.k }"
            @click="ui.setStylePreset(p.k)">
            <span class="seg-t">{{ p.t }}</span>
            <small class="seg-d">{{ p.d }}</small>
          </button>
        </div>
        <div class="set-hint">控制黑白灰主色调与质感（纸面/墨色/描边/阴影）；强调色独立可调。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">圆角 / 密度 / 字号</div>
        <div class="set-row"><span class="set-t">圆角</span><span class="set-v">{{ radii.find(r => r.k === ui.radius)?.t }}</span></div>
        <div class="seg">
          <button v-for="r in radii" :key="r.k" class="seg-btn" :class="{ active: ui.radius === r.k }"
            @click="ui.setRadius(r.k)">{{ r.t }}</button>
        </div>
        <div class="set-row"><span class="set-t">布局密度</span><span class="set-v">{{ densities.find(d => d.k === ui.density)?.t }}</span></div>
        <div class="seg">
          <button v-for="d in densities" :key="d.k" class="seg-btn" :class="{ active: ui.density === d.k }"
            @click="ui.setDensity(d.k)">{{ d.t }}</button>
        </div>
        <div class="set-row"><span class="set-t">界面字号</span><span class="set-v">{{ fonts.find(f => f.k === ui.fs)?.t }}</span></div>
        <div class="seg">
          <button v-for="f in fonts" :key="f.k" class="seg-btn" :class="{ active: ui.fs === f.k }"
            @click="ui.setFs(f.k)">{{ f.t }}</button>
        </div>
        <div class="set-prev" :style="{ fontSize: FS_PX[ui.fs] + 'px' }">
          示例文字 — 标题、导航、正文将按 {{ FS_PX[ui.fs] }}px 基准等比缩放
        </div>
      </div>

      <div class="sp-block">
        <div class="spb-t">主区间距</div>
        <div class="set-row"><span class="set-t">区域间距</span><span class="set-v">{{ Math.round(ui.mainGap * 100) }}%</span></div>
        <input class="set-range" type="range" min="40" max="190" step="5" :value="Math.round(ui.mainGap * 100)"
          :style="rangeStyle(Math.round(ui.mainGap * 100), 190, 40)"
          @input="ui.setMainGap(Number(($event.target as HTMLInputElement).value) / 100)" />
        <div class="set-hint">统一调节主要大区域之间的间隔：博客/知识库三栏之间、三栏与顶部区域、展示页左右。100% 为默认比例，可调 40%~190%；仅改区域间隔，不影响卡片内部留白。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">背景氛围</div>
        <div class="set-row"><span class="set-t">背景风格强弱</span><span class="set-v">{{ ui.bgStrength }}%</span></div>
        <input class="set-range" type="range" min="0" max="100" :value="ui.bgStrength" :style="rangeStyle(ui.bgStrength)"
          @input="ui.setBgStrength(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">控制背景光斑与网格的浓淡。拉到 0 可得到更素净的底色。</div>
        <div class="set-row">
          <span class="set-t">背景动效</span>
          <button class="switch" :class="{ on: ui.bgEffect === 'on' }"
            @click="ui.setBgEffect(ui.bgEffect === 'on' ? 'off' as BgEffect : 'on' as BgEffect)">
            <i></i>
          </button>
        </div>
        <div class="set-hint">开启后背景光斑缓慢漂移；关闭后光斑静止。完全素净请将背景风格强弱拉到 0。</div>
      </div>

      <div class="sp-block sp-block-grp">
        <div class="spb-grp">分层玻璃</div>
        <div class="set-hint">三层通透度体系：背景壁纸（图层1）→ 内容面（图层2）→ 顶栏（图层3），层级越低越靠后。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">图层1 · 背景壁纸</div>
        <div class="set-row">
          <span class="set-t">壁纸图片</span>
          <span style="display:flex;gap:6px">
            <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" @click="wallpaperInput?.click()">
              <Icon name="image" :size="13" />{{ ui.bgImage ? '更换' : '上传' }}
            </button>
            <button v-if="ui.bgImage" class="btn btn-ghost" style="padding:5px 12px;font-size:12px" @click="ui.setBgImage('')">
              <Icon name="close" :size="13" />清除
            </button>
          </span>
        </div>
        <input ref="wallpaperInput" type="file" accept="image/*" style="display:none" @change="onWallpaperChange" />
        <div v-if="ui.bgImage" class="wall-prev" :style="{ backgroundImage: `url(${ui.bgImage})` }"></div>
        <div class="set-row"><span class="set-t">壁纸不透明度</span><span class="set-v">{{ ui.bgImage ? ui.bgImageOpacity + '%' : '—' }}</span></div>
        <input class="set-range" type="range" min="0" max="100" :value="ui.bgImageOpacity" :disabled="!ui.bgImage"
          :style="rangeStyle(ui.bgImageOpacity)"
          @input="ui.setBgImageOpacity(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-row"><span class="set-t">玻璃模糊</span><span class="set-v">{{ ui.bgImage ? ui.bgBlur + 'px' : '—' }}</span></div>
        <input class="set-range" type="range" min="0" max="30" :value="ui.bgBlur" :disabled="!ui.bgImage"
          :style="rangeStyle(ui.bgBlur, 30)"
          @input="ui.setBgBlur(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">图层1 = 背景。上传后即可调节不透明度与玻璃模糊；未上传时使用默认渐变底色。网格/知识库即时可见，博客初始页 Hero 亦透出此壁纸。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">图层 · 玻璃效果</div>
        <div class="seg">
          <button v-for="g in glassTypes" :key="g.k" class="seg-btn" :class="{ active: ui.glassType === g.k }"
            @click="ui.setGlassType(g.k)">
            <span class="seg-t">{{ g.t }}</span>
            <small class="seg-d">{{ g.d }}</small>
          </button>
        </div>
        <div class="set-hint">玻璃=磨砂通透 / 液态玻璃=更圆润 / 实底=大容器不透明。细节按钮与文字恒为实底。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">图层 · 内容面通透度（图层2）</div>
        <div class="set-row"><span class="set-t">内容面通透度</span><span class="set-v">{{ ui.l2Opacity }}%</span></div>
        <input class="set-range" type="range" min="40" max="100" :value="ui.l2Opacity" :style="rangeStyle(ui.l2Opacity, 100, 40)"
          @input="ui.setL2Opacity(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-row"><span class="set-t">淡色相</span><span class="set-v">{{ ui.l2Tint }}%</span></div>
        <input class="set-range" type="range" min="0" max="30" :value="ui.l2Tint" :style="rangeStyle(ui.l2Tint, 30)"
          @input="ui.setL2Tint(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">内容面（三栏/顶栏等）通透度 + 淡色相；细节恒实底。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">图层 · 顶栏通透度（图层3）</div>
        <div class="set-row"><span class="set-t">顶栏 / 重点容器通透度</span><span class="set-v">{{ ui.glass }}%</span></div>
        <input class="set-range" type="range" min="0" max="80" :value="ui.glass" :style="rangeStyle(ui.glass, 80)" :disabled="ui.glassType === 'solid'"
          @input="ui.setGlass(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">浮于内容之上、需优先辨识的层（顶栏）；0=全不透明。</div>
      </div>

      <div class="sp-block sp-block-grp">
        <div class="spb-grp">知识库布局</div>
        <div class="set-hint">作者默认，访客不可见。控制知识库三栏舞台的留白与左右栏宽度。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">两侧留白</div>
        <div class="set-row"><span class="set-t">留白宽度</span><span class="set-v">{{ ui.pad }}px</span></div>
        <input class="set-range" type="range" min="10" max="190" :value="ui.pad" :style="rangeStyle(ui.pad, 190, 10)"
          @input="ui.setPad(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">知识库舞台左右留白（默认 100px）。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">左右栏宽度</div>
        <div class="set-row"><span class="set-t">左栏宽度</span><span class="set-v">{{ ui.cols.bl }}px</span></div>
        <input class="set-range" type="range" min="200" max="420" step="4" :value="ui.cols.bl" :style="rangeStyle(ui.cols.bl, 420, 200)"
          @input="applyKbSide('bl', Number(($event.target as HTMLInputElement).value))" />
        <div class="set-row"><span class="set-t">右栏宽度</span><span class="set-v">{{ ui.cols.br }}px</span></div>
        <input class="set-range" type="range" min="200" max="420" step="4" :value="ui.cols.br" :style="rangeStyle(ui.cols.br, 420, 200)"
          @input="applyKbSide('br', Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">左栏（记录/收集/LLMwiki 树）与右栏（目录/AI）默认对称 300px，也可在界面直接拖拽调整。</div>
      </div>
    </template>

    <!-- ============ 账号 ============ -->
    <template v-else-if="tab === 'account'">
      <div class="sp-title">账号</div>
      <div class="sp-desc">作者编辑名片与用户管理，读者编辑个人资料；密码即时生效。</div>

      <!-- 作者：沿用 account.md 名片表单 -->
      <template v-if="auth.isAuthor">
      <template v-if="account.data">
        <div class="sp-block">
          <div class="spb-t">头像</div>
          <div class="set-row" style="justify-content:flex-start">
            <div class="ava-prev" :data-style="account.data.avatar_style" style="width:64px;height:64px">
              <img v-if="account.hasAvatar" :src="account.avatarUrl" alt="avatar" />
              <span v-else class="ava-ph">{{ nameInitial() }}</span>
            </div>
            <div class="ava-ctls" style="display:flex;flex-direction:column;gap:5px;align-items:flex-start">
              <button class="btn btn-ghost" style="padding:6px 12px;font-size:12px" @click="onPickAvatar">
                <Icon name="image" :size="13" />上传头像
              </button>
              <input ref="avatarInput" type="file" accept="image/*" style="display:none" @change="onAvatarChange" />
              <div class="set-hint">支持 png/jpg/webp/gif，≤5MB</div>
            </div>
          </div>
          <div class="set-row"><span class="set-t">边框样式</span>
            <span class="set-v">{{ avatarStyles.find(a => a.k === account.data?.avatar_style)?.t || '圆环' }}</span></div>
          <div class="seg">
            <button v-for="a in avatarStyles" :key="a.k" class="seg-btn"
              :class="{ active: account.data.avatar_style === a.k }" @click="setAvatarStyle(a.k)">
              <span class="seg-t">{{ a.t }}</span>
              <small class="seg-d">{{ a.d }}</small>
            </button>
          </div>
        </div>

        <div class="sp-block">
          <div class="spb-t">基本信息</div>
          <label class="fld"><span>登录用户名</span>
            <input :value="account.username || '未登录'" disabled />
          </label>
          <div class="set-hint">登录用户名用于认证、不可改（可在 data 目录 auth.md 调整）。「账号名」即博客展示昵称。</div>
          <label class="fld"><span>账号名</span>
            <input v-model="account.data.name" maxlength="80" placeholder="你的名字" />
          </label>
          <label class="fld"><span>简介</span>
            <textarea v-model="account.data.bio" maxlength="500" rows="3" placeholder="一句话介绍自己"></textarea>
          </label>
        </div>

        <div class="sp-block">
          <button class="spb-t spb-toggle" type="button" @click="pwOpen = !pwOpen">
            <Icon name="arrow-r" :size="13" :class="{ 'rot-90': pwOpen }" />修改密码
          </button>
          <template v-if="pwOpen">
            <label class="fld"><span>旧密码</span>
              <input type="password" v-model="pw.old" autocomplete="current-password" />
            </label>
            <label class="fld"><span>新密码</span>
              <input type="password" v-model="pw.next" minlength="6" autocomplete="new-password" />
            </label>
            <label class="fld"><span>确认新密码</span>
              <input type="password" v-model="pw.confirm" autocomplete="new-password" />
            </label>
            <button class="btn btn-ghost" :disabled="pwBusy" @click="changePassword">
              <Icon name="check" :size="13" />{{ pwBusy ? '修改中…' : '修改密码' }}
            </button>
            <div class="set-hint">修改成功后其它登录会话将退出，当前保持登录。</div>
          </template>
        </div>

        <div class="sp-block">
          <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
            <span>社交链接（{{ account.data.links.length }}）</span>
            <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" @click="addLink">
              <Icon name="plus" :size="13" />新增
            </button>
          </div>
          <div v-if="account.data.links.length === 0" class="set-hint" style="padding:8px 2px">
            暂无链接，点击「新增」添加；保存后可在博客名片展示。
          </div>
          <div v-for="l in account.data.links" :key="l.id" class="link-item">
            <span class="link-icon"><Icon :name="linkIconFor(l.id)" :size="14" /></span>
            <label class="fld link-fld"><span>名称</span>
              <input v-model="l.label" placeholder="如：GitHub" />
            </label>
            <label class="fld link-fld"><span>地址</span>
              <input v-model="l.url" placeholder="https://…" />
            </label>
            <button class="icon-btn" :title="l.show ? '在博客展示（点击隐藏）' : '已隐藏（点击展示）'"
              :class="{ ghost: !l.show }" @click="l.show = !l.show">
              <Icon name="eye" :size="14" />
            </button>
            <button class="icon-btn danger" title="删除" @click="removeLink(l.id)">
              <Icon name="close" :size="14" />
            </button>
          </div>
          <div class="set-hint">每条可编辑名称 / 地址，眼睛按钮控制是否在博客名片展示。协议支持 https / http / mailto / tel。</div>
        </div>

        <div class="sp-block" style="border-bottom:none;padding-bottom:0">
          <button class="btn btn-primary save-btn" :disabled="account.saving"
            @click="account.save().then(ok => ok && ui.toast('账号已保存'))">
            <Icon name="check" :size="14" />{{ account.saving ? '保存中…' : '保存账号' }}
          </button>
          <div class="set-hint">昵称/简介/链接点「保存账号」写入 account.md；头像与边框即改即存。</div>
        </div>
      </template>
      <div v-else class="set-hint">账号信息加载中…</div>

      <!-- 作者专属：用户管理（列表 / 重置密码 / 删除） -->
      <div class="sp-block">
        <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
          <span>用户管理（{{ managedUsers.length }}）</span>
          <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" :disabled="usersLoading" @click="loadUsers">
            <Icon name="undo" :size="13" />刷新
          </button>
        </div>
        <div v-if="usersLoading" class="set-hint" style="padding:8px 2px">加载中…</div>
        <div v-for="u in managedUsers" :key="u.id" class="ak-item">
          <div class="ak-bd">
            <div class="ak-nm">
              <Icon name="user" :size="13" />{{ u.display_name || u.username }}
              <span class="ak-prov">{{ u.role === 'author' ? '作者' : '读者' }}</span>
            </div>
            <div class="ak-mt">@{{ u.username }}</div>
          </div>
          <div class="ak-ops">
            <button class="icon-btn" title="重置密码" @click="pwdTarget = u; newPwd = ''">
              <Icon name="key" :size="13" />
            </button>
            <button v-if="u.role !== 'author'" class="icon-btn danger" title="删除用户" @click="confirmDeleteUser(u)">
              <Icon name="close" :size="13" />
            </button>
          </div>
        </div>
        <div v-if="pwdTarget" style="display:flex;gap:6px;margin-top:8px;align-items:center">
          <input v-model="newPwd" type="password" style="flex:1"
            :placeholder="`为 ${pwdTarget.username} 设置新密码（至少 6 位）`" @keyup.enter="submitResetPwd" />
          <button class="btn btn-primary" style="padding:6px 12px" :disabled="pwdBusy" @click="submitResetPwd">确定</button>
          <button class="btn btn-ghost" style="padding:6px 12px" @click="pwdTarget = null">取消</button>
        </div>
        <div class="set-hint">作者账号不可删除（删除按钮仅对读者显示）；重置密码后该用户原会话退出。</div>
      </div>
      </template>

      <!-- 读者：编辑个人资料（头像上传仅作者可用，读者接口 403 故不提供） -->
      <template v-else-if="auth.loggedIn">
        <div class="sp-block">
          <div class="spb-t">个人资料</div>
          <label class="fld"><span>登录用户名</span>
            <input :value="auth.user?.username || ''" disabled />
          </label>
          <div class="set-hint">登录用户名用于认证、不可改。资料保存在后端个人档案中。</div>
          <label class="fld"><span>昵称</span>
            <input v-model="rp.display_name" maxlength="80" placeholder="你的名字" />
          </label>
          <label class="fld"><span>简介</span>
            <textarea v-model="rp.bio" maxlength="500" rows="3" placeholder="一句话介绍自己"></textarea>
          </label>
          <div class="set-row"><span class="set-t">头像边框</span>
            <span class="set-v">{{ avatarStyles.find(a => a.k === rp.avatar_style)?.t || '圆环' }}</span></div>
          <div class="seg">
            <button v-for="a in avatarStyles" :key="a.k" class="seg-btn"
              :class="{ active: rp.avatar_style === a.k }" @click="rp.avatar_style = a.k">
              <span class="seg-t">{{ a.t }}</span>
              <small class="seg-d">{{ a.d }}</small>
            </button>
          </div>
        </div>

        <div class="sp-block">
          <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
            <span>社交链接（{{ rpLinks.length }}）</span>
            <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" @click="addReaderLink">
              <Icon name="plus" :size="13" />新增
            </button>
          </div>
          <div v-if="rpLinks.length === 0" class="set-hint" style="padding:8px 2px">
            暂无链接，点击「新增」添加；保存后可在博客名片展示。
          </div>
          <div v-for="l in rpLinks" :key="l.id" class="link-item">
            <span class="link-icon"><Icon :name="linkIconFor(l.id)" :size="14" /></span>
            <label class="fld link-fld"><span>名称</span>
              <input v-model="l.label" placeholder="如：GitHub" />
            </label>
            <label class="fld link-fld"><span>地址</span>
              <input v-model="l.url" placeholder="https://…" />
            </label>
            <button class="icon-btn" :title="l.show ? '在博客展示（点击隐藏）' : '已隐藏（点击展示）'"
              :class="{ ghost: !l.show }" @click="l.show = !l.show">
              <Icon name="eye" :size="14" />
            </button>
            <button class="icon-btn danger" title="删除" @click="removeReaderLink(l.id)">
              <Icon name="close" :size="14" />
            </button>
          </div>
          <div class="set-hint">每条可编辑名称 / 地址，眼睛按钮控制是否在博客名片展示。</div>
        </div>

        <div class="sp-block" style="border-bottom:none;padding-bottom:0">
          <button class="btn btn-primary save-btn" :disabled="rpBusy" @click="saveReaderProfile">
            <Icon name="check" :size="14" />{{ rpBusy ? '保存中…' : '保存资料' }}
          </button>
          <div class="set-hint">保存后昵称 / 简介 / 链接写入个人档案，博客名片同步展示。</div>
        </div>

        <div class="sp-block">
          <button class="spb-t spb-toggle" type="button" @click="pwOpen = !pwOpen">
            <Icon name="arrow-r" :size="13" :class="{ 'rot-90': pwOpen }" />修改密码
          </button>
          <template v-if="pwOpen">
            <label class="fld"><span>旧密码</span>
              <input type="password" v-model="pw.old" autocomplete="current-password" />
            </label>
            <label class="fld"><span>新密码</span>
              <input type="password" v-model="pw.next" minlength="6" autocomplete="new-password" />
            </label>
            <label class="fld"><span>确认新密码</span>
              <input type="password" v-model="pw.confirm" autocomplete="new-password" />
            </label>
            <button class="btn btn-ghost" :disabled="pwBusy" @click="changePassword">
              <Icon name="check" :size="13" />{{ pwBusy ? '修改中…' : '修改密码' }}
            </button>
            <div class="set-hint">修改成功后其它登录会话将退出，当前保持登录。</div>
          </template>
        </div>
      </template>

      <!-- 访客：未登录 -->
      <div v-else class="set-hint">未登录。登录后可在此编辑个人资料与修改密码。</div>

      <ConfirmDialog v-if="cnf" :title="cnf.t" :message="cnf.m" :danger="cnf.danger" :busy="cnf.busy"
        @confirm="runConfirm" @cancel="cnf = null" />
    </template>

    <!-- ============ AI 设置（三块竖切：Boke Agent / DeepSeek 官网 / Harness）============ -->
    <template v-else-if="tab === 'ai'">
      <div class="sp-title">AI 设置</div>
      <div class="sp-desc">BokeAgent · 官网 · Harness 三块。</div>

      <!-- 记录右栏「AI 对话」默认服务（原「知识编译」中的默认对话服务，归并至此避免重复） -->
      <div class="sp-block">
        <div class="spb-t">记录侧默认对话服务</div>
        <div class="seg">
          <button v-for="cg in aiSvcList" :key="cg.id" class="seg-btn"
            :class="{ active: ui.aiDefault === cg.id }" @click="ui.setAiDefault(cg.id)">
            <span class="seg-t">{{ cg.name }}</span>
            <small class="seg-d">{{ cg.kindLabel }}</small>
          </button>
        </div>
        <div class="set-hint">记录右栏「AI 对话」打开时默认使用的服务；随时可在对话内通过左上角功能菜单切换。</div>
      </div>

      <div class="set-subtabs">
        <button v-for="z in aiZones" :key="z.k" class="set-subtab" :class="{ active: ui.aiZone === z.k }"
          @click="ui.setAiZone(z.k)">
          <Icon :name="z.ic" :size="13" /><span class="seg-t">{{ z.t }}</span>
          <small class="seg-d" style="display:none">{{ z.d }}</small>
        </button>
      </div>

      <!-- ---- Boke Agent ---- -->
      <template v-if="ui.aiZone === 'boke'">
        <div class="sp-block">
          <div class="spb-t">采样温度 Temperature</div>
          <div class="set-row"><span class="set-t">温度</span><span class="set-v">{{ ui.aiTemperature.toFixed(1) }}</span></div>
          <input class="set-range" type="range" min="0" max="2" step="0.1" :value="ui.aiTemperature" :style="rangeStyle(ui.aiTemperature, 2)"
            @input="pickTemperature(Number(($event.target as HTMLInputElement).value))" />
          <div class="set-hint">控制回答随机性与创造力：0=严谨，0.7=均衡，≥1.3=发散。即改即生效。</div>
        </div>

        <div class="sp-block">
          <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
            <span>API 设置 · Key 列表（{{ ui.apiKeys.length }}）</span>
            <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" @click="apiEdit()">
              <Icon name="plus" :size="13" />新增
            </button>
          </div>
          <div class="hp-status" v-if="ui.llmActive">
            <span class="h-dot" :class="{ ok: ui.llmActive.has_key }"></span>
            <span class="hp-txt">
              当前<span v-if="ui.llmActive.source === 'runtime'">使用后端 Key</span><span v-else>读取环境变量</span>
              · {{ ui.llmActive.model || '未填模型' }}
              <template v-if="ui.llmActive.has_key">（已启用）</template><template v-else>（未配置 → 离线演示）</template>
            </span>
          </div>
          <div v-if="ui.apiKeys.length === 0 && !apiEditing" class="set-hint" style="padding:8px 2px">
            暂无配置，点击「新增」添加第一条。未配置 Key 时 Boke Agent 进入离线演示模式。
          </div>
          <div v-for="k in ui.apiKeys" :key="k.id" class="ak-item">
            <div class="ak-bd">
              <div class="ak-nm">
                <span class="ak-dot" :class="{ on: k.enabled }"></span>{{ k.name }}
                <span class="ak-prov">{{ providerLabel(k.provider) }}</span>
              </div>
              <div class="ak-mt">{{ k.model || '未填模型' }}</div>
            </div>
            <div class="ak-ops">
              <button class="icon-btn" title="编辑" @click="apiEdit(k)"><Icon name="pencil" :size="13" /></button>
              <button class="icon-btn" title="删除" @click="ui.removeApiKey(k.id)"><Icon name="close" :size="13" /></button>
            </div>
          </div>
        </div>

        <div v-if="apiEditing" class="sp-block">
          <div class="spb-t">{{ apiForm.id ? '编辑 Key' : '新增 Key' }}</div>
          <label class="fld"><span>名称</span>
            <input v-model="apiForm.name" placeholder="如：豆包主号" />
          </label>
          <label class="fld"><span>服务商</span>
            <select v-model="apiForm.provider">
              <option v-for="p in providers" :key="p.k" :value="p.k">{{ p.t }}</option>
            </select>
          </label>
          <label class="fld"><span>Base URL</span>
            <input v-model="apiForm.baseUrl" placeholder="https://ark.cn-beijing.volces.com/api/v3" />
          </label>
          <label class="fld"><span>API Key</span>
            <div style="display:flex;gap:6px">
              <input v-model="apiForm.key" :type="apiKeyShown ? 'text' : 'password'" placeholder="sk-…" style="flex:1" />
              <button class="btn btn-ghost" style="padding:6px 10px" @click="apiKeyShown = !apiKeyShown">
                <Icon :name="apiKeyShown ? 'eye' : 'link'" :size="13" />
              </button>
            </div>
          </label>
          <label class="fld"><span>模型名</span>
            <input v-model="apiForm.model" placeholder="deepseek-chat / doubao-seed-1-6-250615" />
          </label>
          <div class="set-row">
            <span class="set-t">启用</span>
            <button class="switch" :class="{ on: apiForm.enabled }" @click="apiForm.enabled = !apiForm.enabled"><i></i></button>
          </div>
          <div style="display:flex;gap:8px">
            <button class="btn btn-primary save-btn" style="flex:1" @click="apiSave">
              <Icon name="check" :size="14" />保存
            </button>
            <button class="btn btn-ghost" style="flex:1" @click="apiEditing = false">取消</button>
          </div>
          <div class="set-hint">Key 保存到后端 settings.json，即改即用；未启用时走离线演示。</div>
        </div>

        <div class="sp-block">
          <div class="spb-t">工具与 Skill（扩展位）</div>
          <div class="set-hint">内置 4 个 Skill（问答/知识库维护/摘要/写作）与 8 个原子工具，由后端统一编排。</div>
        </div>
      </template>

      <!-- ---- DeepSeek 官网 ---- -->
      <template v-else-if="ui.aiZone === 'website'">
        <div class="sp-block">
          <div class="spb-t">网页地址</div>
          <label class="fld"><span>网页地址</span>
            <input :value="ui.aiWebUrl" placeholder="https://chat.deepseek.com"
              @change="ui.setAiWebUrl(($event.target as HTMLInputElement).value)" /></label>
          <div class="set-hint">官网受 Cloudflare 保护无法内嵌；在 Electron 中以独立浏览器上下文承载，可扫码登录。</div>
        </div>

        <div class="sp-block">
          <div class="spb-t">连通性与扫码登录</div>
          <div class="ai-svc">
            <span class="ai-svc-dot" style="background:linear-gradient(135deg,var(--brand-3),color-mix(in srgb, var(--brand-3) 70%, var(--brand-2)))"></span>
            <div class="ai-svc-bd">
              <div class="ai-svc-t">DeepSeek 官网 <span class="ak-prov">网页</span></div>
              <div class="ai-svc-d">在右栏「AI 对话 → DeepSeek 官网」中以原生浏览器视图打开；登录态保留在独立 Electron 会话，可随时清理。</div>
            </div>
          </div>
          <div class="set-row">
            <span class="set-t">本轮支持</span>
            <span class="set-v" style="color:var(--mint)">扫码登录打通（Electron）</span>
          </div>
          <div class="set-hint">在 Electron 中选中该服务即进入官网，扫码即可登录；无需切到浏览器网页。</div>
        </div>
      </template>

      <!-- ---- DeepSeek Harness ---- -->
      <template v-else>
        <div class="sp-block">
          <div class="spb-t">本机服务地址</div>
          <label class="fld"><span>Harness 地址</span>
            <input :value="ui.aiHarnessUrl" placeholder="http://localhost:8001"
              @change="ui.setAiHarnessUrl(($event.target as HTMLInputElement).value)" /></label>
        </div>

        <!-- G4：连通检测 + 调用记录（后端 /ai/connectivity 带 SSRF 防护） -->
        <HarnessZone />

        <div class="sp-block">
          <div class="spb-t">未来 · 插件联通</div>
          <div class="ai-svc">
            <span class="ai-svc-dot" style="background:linear-gradient(135deg,var(--brand-2),color-mix(in srgb, var(--brand-2) 68%, var(--brand-3)))"></span>
            <div class="ai-svc-bd">
              <div class="ai-svc-t">DSH 插件桥 <span class="ak-prov">后续迭代</span></div>
              <div class="ai-svc-d">开发插件让 Harness 与 Boke 知识库双向联通（Electron 可直接承载 harness 本地 WebUI）。本轮仅做连通性检测。</div>
            </div>
          </div>
        </div>
      </template>
    </template>

    <!-- ============ 检索与生成 ============ -->
    <template v-else-if="tab === 'retrieve'">
      <div class="sp-title">检索与生成</div>
      <div class="sp-desc">切分→向量化→Query→检索→增强→后处理全流程。绿=已接线。</div>

      <!-- 全流程流水线示意图 -->
      <div class="pipe">
        <div v-for="(s, i) in pipelineStages" :key="s.key" class="pipe-node" :class="{ on: s.done }">
          <span class="pipe-idx">{{ i + 1 }}</span>
          <span class="pipe-name">{{ s.t }}</span>
          <small class="pipe-sub">{{ pipeSub(s.key) }}</small>
          <span class="pipe-tag">{{ s.done ? '已接线' : '扩展位' }}</span>
        </div>
      </div>

      <!-- G5/G6：切分策略框架 + 向量化自检 + 向量库统计 -->
      <RetrieveLab />

      <div class="sp-block">
        <div class="spb-t">切分策略</div>
        <div class="set-row"><span class="set-t">切片大小</span><span class="set-v">{{ ui.aiChunkSize }} 字符</span></div>
        <input class="set-range" type="range" min="100" max="2000" step="50" :value="ui.aiChunkSize" :style="rangeStyle(ui.aiChunkSize, 2000, 100)"
          @input="pickChunkSize(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-row"><span class="set-t">切片重叠</span><span class="set-v">{{ ui.aiChunkOverlap }} 字符</span></div>
        <input class="set-range" type="range" min="0" max="400" step="10" :value="ui.aiChunkOverlap" :style="rangeStyle(ui.aiChunkOverlap, 400)"
          @input="pickChunkOverlap(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">按此大小分块并保留重叠；即改即生效。已编译词条需重编译后按新参数重建向量。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">向量化模型</div>
        <label class="fld"><span>Embedding 模型</span>
          <input :value="ui.aiEmbedModel" placeholder="text-embedding-v1"
            @change="setEmbedModel(($event.target as HTMLInputElement).value)" /></label>
        <div class="set-hint">未配置 Key 时用内置哈希向量（离线）；配置后切换为真实远程 embedding，即改即生效。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">检索策略</div>
        <div class="seg">
          <button v-for="m in retrievalModes" :key="m.k" class="seg-btn"
            :class="{ active: ui.aiRetrievalMode === m.k }" @click="pickRetrieval(m.k)">
            <span class="seg-t">{{ m.t }}</span>
            <small class="seg-d">{{ m.d }}</small>
          </button>
        </div>
        <div class="set-row"><span class="set-t">检索数量 Top-K</span><span class="set-v">{{ ui.aiTopK }} 条</span></div>
        <input class="set-range" type="range" min="1" max="20" :value="ui.aiTopK" :style="rangeStyle(ui.aiTopK, 20, 1)"
          @input="ui.setAiTopK(Number(($event.target as HTMLInputElement).value))"
          @change="pickTopK(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-row"><span class="set-t">相似度阈值</span><span class="set-v">{{ ui.aiMinScore ? ui.aiMinScore.toFixed(2) : '不过滤' }}</span></div>
        <input class="set-range" type="range" min="0" max="0.95" step="0.05" :value="ui.aiMinScore" :style="rangeStyle(ui.aiMinScore, 0.95)"
          @input="pickMinScore(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-hint">「极速」取 3 条（快）、「严谨」取 8 条（准）、「平衡」为默认。阈值过滤掉低相关度片段（0=不过滤）。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">Query 预处理</div>
        <div class="set-row"><span class="set-t">查询改写</span>
          <button class="switch" :class="{ on: ui.aiQueryRewrite }"
            @click="ui.setAiQueryRewrite(!ui.aiQueryRewrite)"><i></i></button></div>
        <div class="set-hint">开启后检索前用同义词与口语化改写增强召回，提高长尾查询命中率。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">生成与呈现（后处理）</div>
        <div class="set-row"><span class="set-t">采样温度</span><span class="set-v">{{ ui.aiTemperature.toFixed(1) }}</span></div>
        <input class="set-range" type="range" min="0" max="2" step="0.1" :value="ui.aiTemperature" :style="rangeStyle(ui.aiTemperature, 2)"
          @input="pickTemperature(Number(($event.target as HTMLInputElement).value))" />
        <div class="set-row"><span class="set-t">显示工具调用记录</span>
          <button class="switch" :class="{ on: ui.aiShowTools }" @click="ui.setAiShowTools(!ui.aiShowTools)"><i></i></button></div>
        <div class="set-hint">温度越高越发散（默认 0.7），与 AI 设置中的同一参数联动；开启工具记录后回答附来源分块。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">增强 / 兜底</div>
        <div class="set-hint">词条详情已展示基础置信度与原始依据；置信度阈值、低分兜底、HyDE 假说文档等后续接入，暂为扩展位。</div>
      </div>
    </template>

    <!-- ============ 知识编译 ============ -->
    <template v-else-if="tab === 'compile'">
      <div class="sp-title">知识编译</div>
      <div class="sp-desc">素材编译进 LLMwiki 的权限、Schema 与切片。</div>

      <div class="sp-block">
        <div class="spb-t">写回权限</div>
        <div class="set-row"><span class="set-t">允许 Agent 写回 LLMwiki</span>
          <button class="switch" :class="{ on: ui.aiAllowWrite }"
            @click="toggleAllowWrite(!ui.aiAllowWrite)"><i></i></button></div>
        <div class="set-hint">开启后 Agent 才可挑记录/收集进入或移出 LLMwiki；关闭时写回工具只提示不修改，防越权写库。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">编译 Schema（Raw→Wiki→Schema）</div>
        <div class="set-row"><span class="set-t">摘要长度上限</span><span class="set-v">{{ ui.aiSchema.summary_len }} 字符</span></div>
        <input class="set-range" type="range" min="60" max="600" step="10" :value="ui.aiSchema.summary_len" :style="rangeStyle(ui.aiSchema.summary_len, 600, 60)"
          @input="setSchema({ summary_len: Number(($event.target as HTMLInputElement).value) })" />
        <div class="set-row"><span class="set-t">标签方式</span><span class="set-v">{{ ui.aiSchema.tags }}</span></div>
        <div class="seg">
          <button v-for="t in (['auto','frontmatter','none'] as const)" :key="t" class="seg-btn"
            :class="{ active: ui.aiSchema.tags === t }" @click="setSchema({ tags: t })">{{ t }}</button>
        </div>
        <div class="set-row"><span class="set-t">关联规则</span><span class="set-v">{{ ui.aiSchema.links }}</span></div>
        <div class="seg">
          <button v-for="l in (['auto','off'] as const)" :key="l" class="seg-btn"
            :class="{ active: ui.aiSchema.links === l }" @click="setSchema({ links: l })">{{ l }}</button>
        </div>
        <div class="set-hint">编译词条时的规则：auto=由智能体生成 / frontmatter=取自文档元数据 / none=不生成；links: auto=自动建立词条关联 / off=关闭。即改即生效。</div>
      </div>

      <!-- G5：Schema 完整字段规则 + 高级约束编辑（/settings/compile + /llmwiki/schema） -->
      <CompileSchema />

      <div class="sp-block">
        <div class="spb-t">编译时机</div>
        <div class="set-hint">发布记录时可选「同时编译进 LLMwiki」；AI 管理员「整理日志」中可随时增删。定时/事件编译为后续扩展位。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">编辑器 AI 工具</div>
        <div class="set-row"><span class="set-t">选中文本 AI 写作 / 引用</span>
          <button class="switch" :class="{ on: ui.editorAiTools }"
            @click="ui.setEditorAiTools(!ui.editorAiTools)"><i></i></button></div>
        <div class="set-hint">开启后，记录编辑器选中文本时浮现浮动工具栏（润色 / 续写 / 翻译 / 纠错 / 引用）。关闭可减少编辑干扰。</div>
      </div>
    </template>

    <template v-else-if="tab === 'blog'">
      <SettingsBlog />
    </template>

      <template v-else-if="tab === 'infra'">
        <InfraSettings />
      </template>
      <template v-else-if="tab === 'eval'">
        <EvalDashboard />
      </template>

  </div>
</template>

<style scoped>
.set-panel-embed{flex:1;min-width:0;overflow:auto;padding:22px 26px 40px}
.set-subtabs{display:flex;gap:3px;margin-bottom:16px;padding:4px;border-radius:13px;background:rgba(30,32,50,.05);border:1px solid rgba(30,32,50,.06)}
.set-subtab{flex:1;display:inline-flex;align-items:center;justify-content:center;gap:5px;padding:9px 4px;border-radius:10px;font-size:12.5px;font-weight:700;color:var(--ink-2);background:transparent;border:1px solid transparent;cursor:pointer;transition:all var(--dur-fast);white-space:nowrap}
.set-subtab svg{width:13px;height:13px}
.set-subtab:hover{color:var(--ink);background:rgba(30,32,50,.05)}
.set-subtab.active{background:var(--paper);color:var(--brand);border-color:rgba(94,92,230,.16);box-shadow:0 3px 10px -3px rgba(31,35,60,.25)}
.ava-prev{width:64px;height:64px;border-radius:16px;overflow:hidden;flex-shrink:0;background:conic-gradient(from 210deg,#FF9F0A,#FF375F,#8E7BFF,#5AC8FA,#FF9F0A);padding:3px}
.ava-prev[data-style="none"]{background:transparent;padding:0}
.ava-prev[data-style="none"] img,.ava-prev[data-style="none"] .ava-ph{border-radius:16px}
.ava-prev[data-style="accent"]{background:var(--brand)}
.ava-prev[data-style="gradient"]{background:linear-gradient(135deg,var(--brand),#FF375F)}
.ava-prev img,.ava-prev .ava-ph{width:100%;height:100%;border-radius:13px;display:block;object-fit:cover}
.ava-prev .ava-ph{background:var(--paper);display:grid;place-items:center;font-size:24px;font-weight:800;color:var(--brand)}
.link-item{display:flex;align-items:flex-start;gap:8px;padding:9px 10px;border:1px solid var(--line);border-radius:10px;background:var(--paper);margin-bottom:8px}
.link-item .fld{margin:0;min-width:0}
.link-fld{flex:1}
.link-fld input{width:100%}
.link-icon{width:28px;height:28px;border-radius:9px;background:rgba(30,32,50,.06);color:var(--ink-2);display:grid;place-items:center;flex-shrink:0;margin-top:18px}
.icon-btn.ghost{opacity:.45}
.icon-btn.ghost:hover{opacity:1}
.ak-item{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--paper);transition:border-color var(--dur-fast)}
.ak-item:hover{border-color:rgba(94,92,230,.3)}
.ak-bd{flex:1;min-width:0}
.ak-nm{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;color:var(--ink)}
.ak-dot{width:8px;height:8px;border-radius:50%;background:rgba(30,32,50,.18);flex-shrink:0}
.ak-dot.on{background:var(--mint);box-shadow:0 0 0 3px rgba(48,209,88,.18)}
.ak-prov{font-size:10.5px;font-weight:600;color:var(--ink-3);background:rgba(30,32,50,.06);padding:2px 8px;border-radius:99px}
.ak-mt{font-size:11px;color:var(--ink-3);margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ak-ops{display:flex;gap:2px;flex-shrink:0}
.wgt-item{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--paper)}
.wgt-info{flex:1;min-width:0}
.wgt-nm{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;color:var(--ink)}
.wgt-desc{font-size:11px;color:var(--ink-3);margin-top:3px;line-height:1.5}
.wgt-ops{display:flex;align-items:center;gap:2px;flex-shrink:0}
.wgt-slot{border:1px solid rgba(30,32,50,.13);border-radius:7px;font-size:11px;padding:4px 6px;outline:none;background:var(--paper);color:var(--ink-2);margin-right:2px}
.wgt-slot:focus{border-color:var(--brand)}
.switch.sm{width:34px;height:19px}
.switch.sm i{width:15px;height:15px}
.switch.sm.on i{left:17px}
.wprev-mask{position:fixed;inset:0;background:rgba(15,17,28,.45);z-index:60;display:grid;place-items:center}
.wprev{background:var(--paper);border:1px solid var(--line);border-radius:14px;box-shadow:0 24px 60px -18px rgba(0,0,0,.45);padding:16px;min-width:340px;max-width:520px}
.wprev-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}
.wprev-head b{font-size:13.5px}
.wprev-body.left{width:300px}
.wprev-body.right{width:320px}
.sp-about{border:1px solid rgba(30,32,50,.13);border-radius:12px;padding:12px 14px;font-size:13px;line-height:1.7;outline:none;background:var(--paper);color:var(--ink);resize:vertical;font-family:var(--mono);min-height:150px}
.sp-about:focus{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.12)}
/* 图层1壁纸预览 */
.wall-prev{height:90px;border-radius:12px;background-size:cover;background-position:center;border:1px solid var(--line);box-shadow:var(--paper-shadow);margin-top:4px}
/* 首页精选项目选择 */
.hp-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.hp-card{display:flex;align-items:center;gap:8px;padding:9px 11px;border:1px solid var(--line);border-radius:10px;background:var(--paper);cursor:pointer;transition:all var(--dur-fast);text-align:left}
.hp-card:hover{border-color:rgba(94,92,230,.35)}
.hp-card.active{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.12)}
.hp-emo{font-size:17px}
.hp-nm{font-size:12.5px;font-weight:700;color:var(--ink)}
/* 展示页项目管理 */
.sc-project{border:1px solid var(--line);border-radius:13px;background:var(--paper);box-shadow:var(--sh-card);padding:12px 14px;margin-bottom:12px;display:flex;flex-direction:column;gap:12px}
.scp-head{display:flex;align-items:center;gap:10px}
.scp-idx{width:22px;height:22px;border-radius:7px;background:rgba(94,92,230,.12);color:var(--brand);display:grid;place-items:center;font-size:11px;font-weight:800;flex-shrink:0}
.scp-name{flex:1;min-width:0}
.scp-t{font-size:13px;font-weight:800;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scp-mt{font-size:11px;color:var(--ink-3);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scp-ops{display:flex;gap:2px;flex-shrink:0}
.icon-btn.danger:hover:not(:disabled){color:#FF375F}
.scp-files{display:flex;flex-direction:column;gap:8px}
.scp-file{display:flex;align-items:center;gap:10px;background:rgba(30,32,50,.03);border-radius:9px;padding:8px 10px}
.scp-f-l{font-size:12px;font-weight:700;color:var(--ink-2);flex-shrink:0;width:74px}
.scp-f-bd{display:flex;align-items:center;gap:6px;flex-wrap:wrap;flex:1}
.scp-f-open{font-size:11.5px;font-weight:700;color:var(--brand);text-decoration:none}
.scp-f-open:hover{text-decoration:underline}
.scp-f-dl{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--ink-2);background:var(--paper);border:1px solid var(--line);border-radius:7px;padding:3px 8px;text-decoration:none;max-width:180px}
.scp-f-dl:hover{border-color:var(--brand);color:var(--brand)}
.dl-nm{max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dl-x{font-style:normal;color:#FF375F;font-size:13px;line-height:1;cursor:pointer;margin-left:2px}
/* 分段按钮：主标签 + 小副注 */
.seg-btn .seg-t{display:block;font-size:12px;font-weight:700;color:inherit;line-height:1.2}
.seg-btn .seg-d{display:block;font-size:9.5px;font-weight:500;color:var(--ink-3);line-height:1.3;margin-top:2px}
/* AI 设置：服务一览 */
.ai-svc{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--paper);margin-bottom:8px}
.ai-svc-dot{width:26px;height:26px;border-radius:8px;flex-shrink:0}
.ai-svc-bd{min-width:0}
.ai-svc-t{font-size:13px;font-weight:800;color:var(--ink);display:flex;align-items:center;gap:6px}
.ai-svc-t .ak-prov{font-size:9.5px;font-weight:800;padding:1px 7px;border-radius:99px;background:rgba(94,92,230,.12);color:var(--brand);margin-left:2px}
.ai-svc-d{font-size:11px;color:var(--ink-3);margin-top:3px;line-height:1.5}
/* 检索全流程流水线 */
.pipe{display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin-bottom:14px}
.pipe-node{position:relative;display:flex;flex-direction:column;gap:3px;align-items:center;text-align:center;padding:10px 6px;border:1px solid var(--line);border-radius:12px;background:rgba(30,32,50,.03);opacity:.72;transition:all var(--dur-fast)}
.pipe-node.on{opacity:1;border-color:rgba(48,209,88,.35);background:rgba(48,209,88,.05)}
.pipe-idx{position:absolute;top:6px;right:8px;font-size:9px;font-weight:800;color:var(--ink-3)}
.pipe-node.on .pipe-idx{color:var(--mint)}
.pipe-name{font-size:12px;font-weight:800;color:var(--ink)}
.pipe-sub{font-size:9.5px;color:var(--ink-3)}
.pipe-tag{font-size:9px;font-weight:700;padding:2px 7px;border-radius:99px;background:rgba(30,32,50,.08);color:var(--ink-3)}
.pipe-node.on .pipe-tag{background:var(--mint);color:#fff}
@media (max-width:1000px){.pipe{grid-template-columns:repeat(3,1fr)}}
/* DeepSeek Harness 连通性状态 */
.h-status{display:flex;align-items:center;gap:8px;padding:11px 12px;border:1px solid var(--line);border-radius:10px;background:var(--paper);margin-bottom:8px}
.h-dot{width:9px;height:9px;border-radius:50%;background:rgba(30,32,50,.16);flex-shrink:0}
.h-status[data-state="online"]{border-color:rgba(48,209,88,.4)}
.h-status[data-state="online"] .h-dot{background:var(--mint);box-shadow:0 0 0 3px rgba(48,209,88,.18)}
.h-status[data-state="offline"]{border-color:rgba(255,55,95,.4)}
.h-status[data-state="offline"] .h-dot{background:#FF375F}
.h-status[data-state="checking"] .h-dot{background:#FF9F0A;animation:pulse 1s infinite}
.h-txt{font-size:12.5px;font-weight:700;color:var(--ink)}
.hp-status{display:flex;align-items:center;gap:8px;padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:var(--paper);margin-bottom:8px}
.hp-txt{font-size:12px;font-weight:600;color:var(--ink-2);line-height:1.4}
.h-dot.ok{background:var(--mint);box-shadow:0 0 0 3px rgba(48,209,88,.18)}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
/* 自选强调色：色块带渐变描边 + 本地取色器提示 */
.sw-custom{background:conic-gradient(from 210deg,#5E5CE6,#FF375F,#FF9F0A,#30D158,#0A84FF,#5E5CE6);background-size:200% 200%;border:1px solid var(--line)}
.sw-custom.active{border-color:var(--ink);box-shadow:0 0 0 2px var(--paper),0 0 0 4px var(--brand)}
.sw-custom::after{content:'+';position:absolute;font-size:12px;font-weight:800;color:#fff;text-shadow:0 1px 2px rgba(0,0,0,.4)}
/* 音乐库管理样式已随组件迁至 MusicLibraryConfig.vue（第24轮） */
</style>
