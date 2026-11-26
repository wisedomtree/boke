<script setup lang="ts">
// 音乐库管理（仅作者）：上传音频建曲目 / 编辑信息与歌词 / 删除。
// 第24轮自 SettingsPanel「个性化」迁入：挂在侧边栏管理「音乐播放器」卡片左侧配置区，
// 与其他组件配置面板同级、独立成文件（组件隔离原则）。
// 曲目数据是前台 MusicWidget 与初始页播放的单一来源；管理操作即时保存，不走组件草稿。
import { computed, reactive, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { usePlayerStore } from '@/stores/player'
import { http, ApiError } from '@/api/client'
import { musicAccountApi } from '@/api/musicAccount'
import type { AccountPlaylist, AccountSong, ProviderState } from '@/api/musicAccount'
import type { MusicVisualPref } from '@/stores/ui'
import AccountBindModal from './AccountBindModal.vue'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const auth = useAuthStore()
const player = usePlayerStore()

interface MusicItem {
  id: string | number
  name: string
  url: string
  artist?: string | null
  album?: string | null
  lrc?: string | null
  sort: number
  visible: boolean
}
const musicList = ref<MusicItem[]>([])
const mgUploading = ref(false)
const mgName = ref('')
const mgFile = ref<File | null>(null)
const mgEditingId = ref<string | number | null>(null)
const mgForm = reactive({ name: '', artist: '', album: '', lrc: '', visible: true })
// 从链接添加（第 30 轮）：音源链接 / 缺省歌名 / 歌词链接 / 是否下载落盘
const mlBusy = ref(false)
const mlUrl = ref('')
const mlName = ref('')
const mlLrcUrl = ref('')
const mlDownload = ref(true)             // 默认下载落盘：频谱律动/离线全兼容
const mlVisible = ref(true)
// 导入歌单（第 41 轮）：E1 本地歌单文件 / E2 平台公开歌单（优先酷狗）
// 两档都走同一个端点：commit=false 先预览（零副作用），确认后再 commit=true 入库。
interface PlRow { name: string; artist?: string | null; album?: string | null; url?: string | null; playable: boolean }
interface PlResult { provider: string; total: number; playable: number; created: number; rows: PlRow[] }
const plTab = ref<'file' | 'url'>('file')
const plBusy = ref(false)
const plContent = ref('')
const plFilename = ref('')
const plUrl = ref('')
const plResult = ref<PlResult | null>(null)

// ---- 账号歌单（第 42 轮）：扫码绑定第三方音乐账号 → 读取账号歌单 → 作为播放来源 ----
const PROVIDER = 'kugou'
const acct = ref<ProviderState | null>(null)      // 当前平台绑定状态（含账号展示信息）
const showBind = ref(false)
const aBusy = ref(false)                          // 绑定状态读写中
const aPlaylists = ref<AccountPlaylist[]>([])
const aSongsCache = ref<Record<string, AccountSong[]>>({})   // 歌单歌曲预览缓存（按歌单 id）
const aPreviewId = ref('')                        // 当前展开预览的歌单 id

// ---- 配置视图切换（第 43 轮 / 第 45 轮扩展）----
// 本地曲目 / 账号歌单 / 视觉特效 各成一页：选中某一页只展示该来源相关配置，避免两类设置混在一张长列表里互相干扰。
// tab 只切换「配置视图」，真正的播放来源仍由各页内的显式按钮设置——点 tab 不静默改播放来源，行为可预期。
const tab = ref<'local' | 'account' | 'fx'>(player.source.kind === 'account' ? 'account' : 'local')
const srcLabel = computed(() =>
  player.source.kind === 'account'
    ? `账号歌单 · ${player.source.playlistName || '未选歌单'}`
    : '本地曲目')

// ---- 视觉特效（第45轮从「个性化 → 图层」迁入）：音乐相关设置只在本组件出现 ----
const fxQualities: { k: 'auto' | 'high' | 'medium' | 'low'; t: string; d: string }[] = [
  { k: 'auto', t: '自动', d: '按设备裁决' }, { k: 'high', t: '高', d: '最绚' },
  { k: 'medium', t: '中', d: '均衡' }, { k: 'low', t: '低', d: '最省' },
]
const visualOptions: { k: MusicVisualPref; t: string; d: string }[] = [
  { k: 'sonic', t: '3D 地形', d: '声场地形 · 默认' },
  { k: 'star', t: '仅星河', d: '关闭地形' },
  { k: 'reverb', t: '回响', d: '频谱环形' },
]
const reverbStyles: { k: 'ring' | 'bars' | 'wave' | 'off'; t: string }[] = [
  { k: 'ring', t: '环状' }, { k: 'bars', t: '柱状' }, { k: 'wave', t: '波形' }, { k: 'off', t: '关闭' },
]
const lyricRowOptions = [3, 5, 7]
// 滑杆填充比例：与 SettingsPanel 的 rangeStyle 同一口径
function rangeStyle(v: number, max = 100, min = 0) {
  const p = ((v - min) / (max - min)) * 100
  return { '--p': Math.max(0, Math.min(100, p)).toFixed(1) + '%' } as Record<string, string>
}

function isCurrentPlaylist(p: AccountPlaylist) {
  return player.source.kind === 'account' && player.source.playlistId === p.id
}

async function loadAccount() {
  try {
    const r = await musicAccountApi.providers()
    acct.value = r.providers.find((p) => p.id === PROVIDER) || null
    if (acct.value?.bound) await loadPlaylists()
  } catch { acct.value = null }
}
async function loadPlaylists() {
  if (!acct.value?.bound) return
  aBusy.value = true
  try {
    const r = await musicAccountApi.playlists(PROVIDER)
    aPlaylists.value = r.playlists || []
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '读取账号歌单失败') }
  finally { aBusy.value = false }
}
function onBound() {
  showBind.value = false
  ui.toast('账号绑定成功')
  void loadAccount()
}
async function unbindAccount() {
  if (!window.confirm('解绑后需重新扫码才能读取账号歌单，确定解绑？')) return
  aBusy.value = true
  try {
    await musicAccountApi.unbind(PROVIDER)
    acct.value = acct.value ? { ...acct.value, bound: false, account: undefined } : null
    aPlaylists.value = []
    aSongsCache.value = {}
    aPreviewId.value = ''
    await player.setSource({ kind: 'local' })     // 解绑后回落本地来源，避免播放失效队列
    ui.toast('已解绑')
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '解绑失败') }
  finally { aBusy.value = false }
}
async function useLocalSource() {
  await player.setSource({ kind: 'local' })
  ui.toast('已切换为本地曲目来源')
}
async function useAccountPlaylist(p: AccountPlaylist) {
  await player.setSource({ kind: 'account', provider: PROVIDER, playlistId: p.id, playlistName: p.name })
  const n = player.tracks.length
  ui.toast(n ? `已启用歌单「${p.name}」（${n} 首）` : `歌单「${p.name}」暂无可播放曲目`)
}
async function togglePreview(p: AccountPlaylist) {
  if (aPreviewId.value === p.id) { aPreviewId.value = ''; return }
  aPreviewId.value = p.id
  if (aSongsCache.value[p.id]) return
  aBusy.value = true
  try {
    const r = await musicAccountApi.playlistSongs(PROVIDER, p.id)
    aSongsCache.value = { ...aSongsCache.value, [p.id]: r.songs || [] }
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '读取歌单歌曲失败') }
  finally { aBusy.value = false }
}

async function plPickFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  plContent.value = await f.text()
  plFilename.value = f.name
  plResult.value = null
  await plPreview()                      // 选文件即预览，少一次点击
}
function plBody(): Record<string, unknown> {
  return plTab.value === 'file'
    ? { content: plContent.value, filename: plFilename.value || undefined }
    : { url: plUrl.value.trim() }
}
async function plPreview() {
  if (plTab.value === 'file' ? !plContent.value.trim() : !plUrl.value.trim()) {
    ui.toast(plTab.value === 'file' ? '请先选择歌单文件' : '请填写歌单链接')
    return
  }
  plBusy.value = true
  try {
    plResult.value = await http.post<PlResult>('/music/import-playlist', plBody())
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '读取歌单失败') }
  finally { plBusy.value = false }
}
async function plCommit() {
  if (!plResult.value) return
  plBusy.value = true
  try {
    const r = await http.post<PlResult>('/music/import-playlist', { ...plBody(), commit: true })
    await loadMusicList()
    ui.toast(r.created ? `已导入 ${r.created} 首曲目` : '没有可导入的音源（平台歌单仅元数据）')
    plResult.value = null
    plContent.value = ''; plFilename.value = ''; plUrl.value = ''
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '导入失败') }
  finally { plBusy.value = false }
}

async function loadMusicList() {
  if (!auth.isAuthor) return
  try {
    const r = await http.get<{ tracks: MusicItem[] }>('/music' + http.qs({ all: 1 }))
    musicList.value = r.tracks || []
  } catch { /* 后端离线忽略 */ }
}
function mgPickFile(e: Event) {
  mgFile.value = (e.target as HTMLInputElement).files?.[0] || null
}
async function mgCreate() {
  if (!mgFile.value) { ui.toast('请先选择音频文件'); return }
  if (!mgName.value.trim()) { ui.toast('请填写歌名'); return }
  mgUploading.value = true
  try {
    const { filename } = await http.upload<{ filename: string }>('/music/upload', mgFile.value, 'file')
    const created = await http.post<MusicItem>('/music', { name: mgName.value.trim(), audio_path: filename })
    musicList.value.push(created)
    mgFile.value = null; mgName.value = ''
    ui.toast('已添加曲目')
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '添加失败') }
  finally { mgUploading.value = false }
}
async function mlAddFromUrl() {
  if (!mlUrl.value.trim()) { ui.toast('请填写音源链接'); return }
  mlBusy.value = true
  try {
    const created = await http.post<MusicItem>('/music/from-url', {
      url: mlUrl.value.trim(),
      name: mlName.value.trim() || undefined,
      lrc_url: mlLrcUrl.value.trim() || undefined,
      download: mlDownload.value,
      visible: mlVisible.value,
    })
    musicList.value.push(created)
    mlUrl.value = ''; mlName.value = ''; mlLrcUrl.value = ''
    ui.toast(mlDownload.value ? '已下载并添加曲目' : '已添加外链曲目')
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '添加失败') }
  finally { mlBusy.value = false }
}
function mgOpenEdit(t: MusicItem) {
  mgEditingId.value = t.id
  Object.assign(mgForm, { name: t.name, artist: t.artist || '', album: t.album || '', lrc: t.lrc || '', visible: t.visible })
}
async function mgSaveEdit() {
  if (mgEditingId.value == null) return
  try {
    const updated = await http.put<MusicItem>(`/music/${mgEditingId.value}`, {
      name: mgForm.name.trim(),
      artist: mgForm.artist || null,
      album: mgForm.album || null,
      lrc_text: mgForm.lrc || null,
      visible: mgForm.visible,
    })
    const i = musicList.value.findIndex((x) => String(x.id) === String(mgEditingId.value))
    if (i >= 0) musicList.value[i] = { ...musicList.value[i], ...updated }
    mgEditingId.value = null
    ui.toast('已保存')
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '保存失败') }
}
async function mgDelete(t: MusicItem) {
  if (!window.confirm(`删除曲目「${t.name}」？音频文件保留在服务器，可再次引用。`)) return
  try {
    await http.del(`/music/${t.id}`)
    musicList.value = musicList.value.filter((x) => String(x.id) !== String(t.id))
    ui.toast('已删除')
  } catch (e) { ui.toast(e instanceof ApiError ? e.message : '删除失败') }
}

loadMusicList()
void loadAccount()
</script>

<template>
  <div v-if="auth.isAuthor" class="mlc">
    <div class="wc-t">音乐库</div>
    <div class="wc-hint">上传音频 或 填直链音源 → 建曲目；也可绑定第三方账号，直接把账号歌单作为播放队列。前台与初始页从此库取曲播放，不做管理。</div>

    <!-- 配置视图切换（第 43 轮）：本地曲目 / 账号歌单 各成一页，只展示该来源相关配置 -->
    <div class="mtab">
      <button class="mtab-btn" type="button" :class="{ active: tab === 'local' }" @click="tab = 'local'">本地曲目</button>
      <button class="mtab-btn" type="button" :class="{ active: tab === 'account' }" @click="tab = 'account'">账号歌单</button>
      <button class="mtab-btn" type="button" :class="{ active: tab === 'fx' }" @click="tab = 'fx'">视觉特效</button>
    </div>
    <div v-if="tab !== 'fx'" class="src-now">当前播放来源：<b>{{ srcLabel }}</b></div>

    <!-- ===== 账号歌单 ===== -->
    <template v-if="tab === 'account'">
    <template v-if="acct">
      <div class="acct-row">
        <template v-if="acct.bound">
          <img v-if="acct.account?.avatar" class="acct-av" :src="acct.account.avatar" alt="" />
          <span v-else class="acct-av acct-av-ph">{{ (acct.account?.nickname || acct.account?.userid || '?').slice(0, 1) }}</span>
          <span class="acct-name" :title="acct.account?.nickname || acct.account?.userid">
            {{ acct.account?.nickname || '已绑定账号' }}
          </span>
          <span class="acct-badge">已绑定</span>
          <button class="mg-ic" type="button" title="刷新歌单" :disabled="aBusy" @click="loadPlaylists">⟳</button>
          <button class="acct-lnk" type="button" :disabled="aBusy" @click="unbindAccount">解绑</button>
        </template>
        <template v-else>
          <span class="acct-name">未绑定{{ acct.name }}账号</span>
          <button class="sp-btn" style="margin:0 0 0 auto" type="button" @click="showBind = true">扫码绑定</button>
        </template>
      </div>
      <div v-if="!acct.bound" class="wc-hint">绑定后即可读取该账号的歌单作为播放队列；登录态仅本机加密保存，仅作者可见。</div>

      <template v-if="acct.bound">
        <div v-if="aBusy && !aPlaylists.length" class="wc-hint">正在读取账号歌单…</div>
        <div v-else-if="!aPlaylists.length" class="wc-hint">该账号暂无歌单，或歌单为空。</div>
        <div v-else class="pl-list">
          <div v-for="p in aPlaylists" :key="p.id" class="pl-item" :class="{ on: isCurrentPlaylist(p) }">
            <img v-if="p.cover" class="pl-cv" :src="p.cover" alt="" />
            <span v-else class="pl-cv pl-cv-ph">♪</span>
            <div class="pl-main">
              <div class="pl-name" :title="p.name">{{ p.name }}</div>
              <div class="pl-meta">{{ p.song_count }} 首<span v-if="p.creator"> · {{ p.creator }}</span></div>
            </div>
            <button class="acct-lnk" type="button" @click="togglePreview(p)">
              {{ aPreviewId === p.id ? '收起' : '预览' }}
            </button>
            <button class="sp-btn pl-use" type="button" :disabled="isCurrentPlaylist(p)" @click="useAccountPlaylist(p)">
              {{ isCurrentPlaylist(p) ? '使用中' : '设为队列' }}
            </button>
            <div v-if="aPreviewId === p.id" class="pl-songs">
              <div v-for="(s, i) in (aSongsCache[p.id] || [])" :key="i" class="pl-song">
                <span class="pl-song-n" :title="s.name">{{ s.name }}</span>
                <span v-if="s.artist" class="pl-song-a" :title="s.artist">{{ s.artist }}</span>
                <span class="pl-song-t" :class="{ no: !s.hash }">{{ s.hash ? '可播放' : '无音源' }}</span>
              </div>
              <div v-if="!(aSongsCache[p.id] || []).length" class="wc-hint">歌单暂无歌曲</div>
            </div>
          </div>
        </div>
        <div class="wc-hint">「设为队列」后，前台播放该歌单；VIP / 加密音源曲目取不到直链，将自动跳过。</div>
      </template>
    </template>
    <div v-else class="wc-hint">账号服务不可用（后端离线或未登录作者）。</div>
    </template>

    <!-- ===== 视觉特效（第45轮迁入）：弹窗舞台的可视化形态 + 歌词 + 队列浮层 ===== -->
    <template v-else-if="tab === 'fx'">
    <div class="wc-t" style="margin-top:2px">舞台可视化</div>
    <div class="wc-hint">星河与地形并存（第47轮）：默认「3D 地形」+ 星河开关可同时开启；选「仅星河」只关地形，星河保留。侧栏小组件始终用圆盘 + 歌词，不受此项影响。</div>
    <div class="seg">
      <button v-for="v in visualOptions" :key="v.k" class="seg-btn" :class="{ active: ui.fx.musicVisual === v.k }"
        @click="ui.setFx({ musicVisual: v.k })">
        <span class="seg-t">{{ v.t }}</span><small class="seg-d">{{ v.d }}</small>
      </button>
    </div>

    <!-- 舞台环境（第48轮用户第6点）：与 DIY 面板同源；墨黑压掉浅色晕染，更适合沉浸听歌 -->
    <div class="wc-t" style="margin-top:10px">舞台环境</div>
    <div class="seg">
      <button class="seg-btn" :class="{ active: ui.fx.stageEnv === 'theme' }"
        @click="ui.setFx({ stageEnv: 'theme' })">
        <span class="seg-t">跟随主题</span><small class="seg-d">与卡片同材质</small>
      </button>
      <button class="seg-btn" :class="{ active: ui.fx.stageEnv === 'ink' }"
        @click="ui.setFx({ stageEnv: 'ink' })">
        <span class="seg-t">墨黑</span><small class="seg-d">纯黑沉浸</small>
      </button>
    </div>
    <div class="set-row"><span class="set-t">地形取色</span>
      <span class="set-v">{{ ui.fx.coverColor === 'on' ? '封面' : '主题' }}</span></div>
    <div class="seg">
      <button class="seg-btn" :class="{ active: ui.fx.coverColor === 'on' }"
        @click="ui.setFx({ coverColor: 'on' })">
        <span class="seg-t">封面</span><small class="seg-d">随曲目变色</small>
      </button>
      <button class="seg-btn" :class="{ active: ui.fx.coverColor === 'off' }"
        @click="ui.setFx({ coverColor: 'off' })">
        <span class="seg-t">主题</span><small class="seg-d">品牌色</small>
      </button>
    </div>
    <div class="wc-hint">取色为封面异步采样（跨域取不到时静默回落品牌色）；墨黑只改舞台内部，不改弹窗卡片材质。</div>

    <template v-if="ui.fx.musicVisual === 'sonic'">
      <div class="set-row"><span class="set-t">视角倾斜</span><span class="set-v">{{ Math.round(ui.fx.sonicTilt) }}</span></div>
      <input class="set-range" type="range" min="0" max="100" step="1" :value="ui.fx.sonicTilt"
        :style="rangeStyle(ui.fx.sonicTilt, 100)"
        @input="ui.setFx({ sonicTilt: Number(($event.target as HTMLInputElement).value) })" />
      <div class="set-row"><span class="set-t">视距</span><span class="set-v">{{ Math.round(ui.fx.sonicDist) }}%</span></div>
      <input class="set-range" type="range" min="60" max="160" step="1" :value="ui.fx.sonicDist"
        :style="rangeStyle(ui.fx.sonicDist, 160, 60)"
        @input="ui.setFx({ sonicDist: Number(($event.target as HTMLInputElement).value) })" />
      <div class="set-row"><span class="set-t">地形密度</span><span class="set-v">{{ ui.fx.sonicDensity.toFixed(2) }}×</span></div>
      <input class="set-range" type="range" min="0.5" max="1.6" step="0.05" :value="ui.fx.sonicDensity"
        :style="rangeStyle(ui.fx.sonicDensity, 1.6, 0.5)"
        @input="ui.setFx({ sonicDensity: Number(($event.target as HTMLInputElement).value) })" />
      <div class="set-row"><span class="set-t">振幅</span><span class="set-v">{{ ui.fx.sonicAmplitude.toFixed(2) }}×</span></div>
      <input class="set-range" type="range" min="0.4" max="2" step="0.05" :value="ui.fx.sonicAmplitude"
        :style="rangeStyle(ui.fx.sonicAmplitude, 2, 0.4)"
        @input="ui.setFx({ sonicAmplitude: Number(($event.target as HTMLInputElement).value) })" />
      <div class="set-row"><span class="set-t">自转速度</span><span class="set-v">{{ ui.fx.sonicRotate.toFixed(2) }}×</span></div>
      <input class="set-range" type="range" min="0" max="2" step="0.05" :value="ui.fx.sonicRotate"
        :style="rangeStyle(ui.fx.sonicRotate, 2)"
        @input="ui.setFx({ sonicRotate: Number(($event.target as HTMLInputElement).value) })" />
      <div class="set-row"><span class="set-t">辉光</span><span class="set-v">{{ ui.fx.sonicGlow.toFixed(2) }}×</span></div>
      <input class="set-range" type="range" min="0" max="2" step="0.05" :value="ui.fx.sonicGlow"
        :style="rangeStyle(ui.fx.sonicGlow, 2)"
        @input="ui.setFx({ sonicGlow: Number(($event.target as HTMLInputElement).value) })" />
      <div class="wc-hint">自转 0 即静止；振幅/辉光拉低可得到更克制的观感。WebGL 不可用时自动只保留歌词。</div>
    </template>

    <template v-else>
      <div class="set-row"><span class="set-t">回响形态</span>
        <span class="set-v">{{ reverbStyles.find(s => s.k === ui.fx.reverbStyle)?.t }}</span></div>
      <div class="seg">
        <button v-for="s in reverbStyles" :key="s.k" class="seg-btn" :class="{ active: ui.fx.reverbStyle === s.k }"
          @click="ui.setFx({ reverbStyle: s.k })">{{ s.t }}</button>
      </div>
      <div class="set-row"><span class="set-t">灵敏度</span><span class="set-v">{{ ui.fx.reverbGain.toFixed(2) }}×</span></div>
      <input class="set-range" type="range" min="0.4" max="2" step="0.05" :value="ui.fx.reverbGain"
        :style="rangeStyle(ui.fx.reverbGain, 2, 0.4)"
        @input="ui.setFx({ reverbGain: Number(($event.target as HTMLInputElement).value) })" />
    </template>

    <!-- 星河（第47轮）：与地形并存，不再只在「星河」模式下出现 -->
    <div class="wc-t" style="margin-top:10px">星河</div>
    <div class="set-row">
      <span class="set-t">启用星河</span>
      <button class="switch" :class="{ on: ui.fx.starRiver === 'on' }"
        @click="ui.setFx({ starRiver: (ui.fx.starRiver === 'on' ? 'off' : 'on') as 'on' | 'off' })"><i></i></button>
    </div>
    <div class="set-row"><span class="set-t">星河密度</span><span class="set-v">{{ ui.fx.starDensity.toFixed(2) }}×</span></div>
    <input class="set-range" type="range" min="0.4" max="1.6" step="0.05" :value="ui.fx.starDensity"
      :style="rangeStyle(ui.fx.starDensity, 1.6, 0.4)"
      @input="ui.setFx({ starDensity: Number(($event.target as HTMLInputElement).value) })" />
    <div class="wc-hint">「仅星河」模式下星河始终显示，此开关只影响地形模式。</div>

    <div class="wc-t" style="margin-top:10px">歌词</div>
    <div class="set-row"><span class="set-t">行数</span><span class="set-v">{{ ui.fx.lyricRows }} 行</span></div>
    <div class="seg">
      <button v-for="n in lyricRowOptions" :key="n" class="seg-btn" :class="{ active: ui.fx.lyricRows === n }"
        @click="ui.setFx({ lyricRows: n })">{{ n }} 行</button>
    </div>
    <div class="set-row"><span class="set-t">舞台字号</span><span class="set-v">{{ ui.fx.lyricSize.toFixed(2) }}×</span></div>
    <input class="set-range" type="range" min="0.7" max="1.8" step="0.02" :value="ui.fx.lyricSize"
      :style="rangeStyle(ui.fx.lyricSize, 1.8, 0.7)"
      @input="ui.setFx({ lyricSize: Number(($event.target as HTMLInputElement).value) })" />
    <div class="set-row"><span class="set-t">舞台上下位置</span><span class="set-v">{{ Math.round(ui.fx.lyricY) }}px</span></div>
    <input class="set-range" type="range" min="-140" max="140" step="1" :value="ui.fx.lyricY"
      :style="rangeStyle(ui.fx.lyricY, 140, -140)"
      @input="ui.setFx({ lyricY: Number(($event.target as HTMLInputElement).value) })" />
    <!-- 组件歌词（第48轮用户第7点）：侧栏小卡与整块舞台尺寸差一个数量级，必须各自独立调节 -->
    <div class="set-row"><span class="set-t">组件字号</span><span class="set-v">{{ ui.fx.lyricMiniSize.toFixed(2) }}×</span></div>
    <input class="set-range" type="range" min="0.7" max="1.8" step="0.02" :value="ui.fx.lyricMiniSize"
      :style="rangeStyle(ui.fx.lyricMiniSize, 1.8, 0.7)"
      @input="ui.setFx({ lyricMiniSize: Number(($event.target as HTMLInputElement).value) })" />
    <div class="set-row"><span class="set-t">组件上下位置</span><span class="set-v">{{ Math.round(ui.fx.lyricMiniY) }}px</span></div>
    <input class="set-range" type="range" min="-80" max="80" step="1" :value="ui.fx.lyricMiniY"
      :style="rangeStyle(ui.fx.lyricMiniY, 80, -80)"
      @input="ui.setFx({ lyricMiniY: Number(($event.target as HTMLInputElement).value) })" />
    <div class="wc-hint">舞台 / 组件两套字号与位置互不影响（舞台也可在播放器 DIY 抽屉里就地调）。</div>
    <div class="set-row">
      <span class="set-t">卡拉 OK 填充</span>
      <button class="switch" :class="{ on: ui.fx.lyricKaraoke }"
        @click="ui.setFx({ lyricKaraoke: !ui.fx.lyricKaraoke })"><i></i></button>
    </div>
    <div class="set-row">
      <span class="set-t">自带译文</span>
      <button class="switch" :class="{ on: ui.fx.lyricTrans === 'auto' }"
        @click="ui.setFx({ lyricTrans: (ui.fx.lyricTrans === 'auto' ? 'off' : 'auto') })"><i></i></button>
    </div>
    <div class="wc-hint">仅显示 LRC 自带的双语行；无自带译文只显示原文（不做 AI 翻译、不请求网络）。</div>
    <div class="set-row"><span class="set-t">歌词发光</span><span class="set-v">{{ ui.fx.lyricGlow.toFixed(2) }}</span></div>
    <input class="set-range" type="range" min="0" max="2" step="0.05" :value="ui.fx.lyricGlow"
      :style="rangeStyle(ui.fx.lyricGlow, 2)"
      @input="ui.setFx({ lyricGlow: Number(($event.target as HTMLInputElement).value) })" />

    <div class="wc-t" style="margin-top:10px">性能质量档</div>
    <div class="seg">
      <button v-for="q in fxQualities" :key="q.k" class="seg-btn" :class="{ active: ui.fx.quality === q.k }"
        @click="ui.setFx({ quality: q.k })">
        <span class="seg-t">{{ q.t }}</span><small class="seg-d">{{ q.d }}</small>
      </button>
    </div>
    <div class="wc-hint">统一裁决地形网格 / 星河粒子数 / 音域刷新率 / 玻璃降级；auto 按设备探测，并在持续掉帧时自动降一档（只降不升）。</div>

    <div class="wc-t" style="margin-top:10px">左侧歌单浮层</div>
    <div class="set-row"><span class="set-t">进入阈值</span><span class="set-v">{{ ui.fx.peekEnter }}px</span></div>
    <input class="set-range" type="range" min="8" max="200" :value="ui.fx.peekEnter"
      :style="rangeStyle(ui.fx.peekEnter, 200, 8)"
      @input="ui.setFx({ peekEnter: Number(($event.target as HTMLInputElement).value) })" />
    <div class="set-row"><span class="set-t">离开阈值</span><span class="set-v">{{ ui.fx.peekLeave }}px</span></div>
    <input class="set-range" type="range" min="120" max="900" :value="ui.fx.peekLeave"
      :style="rangeStyle(ui.fx.peekLeave, 900, 120)"
      @input="ui.setFx({ peekLeave: Number(($event.target as HTMLInputElement).value) })" />
    <div class="set-row"><span class="set-t">收起延迟</span><span class="set-v">{{ ui.fx.peekDelay }}ms</span></div>
    <input class="set-range" type="range" min="0" max="2000" step="50" :value="ui.fx.peekDelay"
      :style="rangeStyle(ui.fx.peekDelay, 2000)"
      @input="ui.setFx({ peekDelay: Number(($event.target as HTMLInputElement).value) })" />
    <div class="wc-hint">播放中光标靠近屏幕左缘才滑出歌单队列（仅鼠标设备、宽屏 ≥768px）；进入 / 离开阈值形成滞回，避免阈值附近抖动。</div>
    </template>

    <!-- ===== 本地曲目 ===== -->
    <template v-else>
    <button class="sp-btn" type="button" :disabled="player.source.kind === 'local'" @click="useLocalSource">
      {{ player.source.kind === 'local' ? '本地曲目队列使用中' : '启用本地曲目队列' }}
    </button>
    <div class="set-row" style="margin-top:10px"><span class="set-t">上传音频建曲目</span></div>
    <input class="fld-f" type="file" accept="audio/*" @change="mgPickFile" />
    <label class="fld"><span>歌名</span>
      <input v-model="mgName" type="text" placeholder="曲目名称" />
    </label>
    <button class="sp-btn" type="button" :disabled="mgUploading" @click="mgCreate">
      {{ mgUploading ? '上传中…' : '上传并添加' }}
    </button>
    <div class="set-row" style="margin-top:10px"><span class="set-t">从链接添加</span></div>
    <label class="fld"><span>音源链接</span>
      <input v-model="mlUrl" type="url" placeholder="https://…（直链音频）" />
    </label>
    <label class="fld"><span>歌名（选填）</span>
      <input v-model="mlName" type="text" placeholder="留空自动取链接文件名" />
    </label>
    <label class="fld"><span>歌词链接（选填）</span>
      <input v-model="mlLrcUrl" type="url" placeholder="https://…/xxx.lrc" />
    </label>
    <label class="ck"><input type="checkbox" v-model="mlDownload" /> 下载到本地服务器
      <span class="mg-tip">（推荐：支持频谱律动与离线播放；不勾选则仅引用外链，音源无 CORS 头时律动静默）</span>
    </label>
    <label class="ck"><input type="checkbox" v-model="mlVisible" /> 公开可见</label>
    <button class="sp-btn" type="button" :disabled="mlBusy" @click="mlAddFromUrl">
      {{ mlBusy ? '添加中…' : '从链接添加' }}
    </button>
    <div class="set-row" style="margin-top:10px"><span class="set-t">导入歌单</span></div>
    <div class="seg">
      <button class="seg-btn" type="button" :class="{ active: plTab === 'file' }"
        @click="plTab = 'file'; plResult = null">本地歌单文件</button>
      <button class="seg-btn" type="button" :class="{ active: plTab === 'url' }"
        @click="plTab = 'url'; plResult = null">酷狗公开歌单</button>
    </div>
    <template v-if="plTab === 'file'">
      <input class="fld-f" type="file" accept=".m3u,.m3u8,.txt,.csv,.json" @change="plPickFile" />
      <div class="wc-hint">支持 m3u / m3u8 / txt / csv / json。引用本地文件名需已存在于音乐目录；外链直接引用。</div>
    </template>
    <template v-else>
      <label class="fld"><span>歌单链接 / ID</span>
        <input v-model="plUrl" type="url" placeholder="https://www.kugou.com/yy/special/single/…" />
      </label>
      <div class="wc-hint">仅支持酷狗公开歌单（只取歌名/歌手/专辑元数据，不含音源）；需登录的歌单暂不支持。</div>
    </template>
    <button class="sp-btn" type="button" :disabled="plBusy" @click="plPreview">
      {{ plBusy ? '读取中…' : '读取并预览' }}
    </button>
    <div v-if="plResult" class="pl-res">
      <div class="pl-sum">
        共 {{ plResult.total }} 条 · 可导入 <b>{{ plResult.playable }}</b> 条
        <span class="pl-src">{{ plResult.provider === 'kugou' ? '酷狗' : '本地文件' }}</span>
      </div>
      <div class="mg-list">
        <div v-for="(r, i) in plResult.rows" :key="i" class="mg-row">
          <span class="mg-name" :title="r.name">{{ r.name }}</span>
          <span v-if="r.artist" class="mg-artist" :title="r.artist">{{ r.artist }}</span>
          <span class="mg-vis" :class="{ 'mg-no': !r.playable }">{{ r.playable ? '可导入' : '无音源' }}</span>
        </div>
      </div>
      <button class="sp-btn" type="button" :disabled="plBusy || !plResult.playable" @click="plCommit">
        导入可播放曲目
      </button>
      <div v-if="!plResult.playable" class="wc-hint">平台歌单只返回元数据、无可用音源；如需入库请改用上方「从链接添加」补充外链音源。</div>
    </div>
    <div class="set-row" style="margin-top:10px"><span class="set-t">曲目列表</span></div>
    <div class="mg-list">
      <div v-for="t in musicList" :key="t.id" class="mg-row">
        <span class="mg-name" :title="t.name">{{ t.name }}</span>
        <span class="mg-vis">{{ t.visible ? '公开' : '隐藏' }}</span>
        <button class="mg-ic" type="button" title="编辑" @click="mgOpenEdit(t)"><Icon name="pencil" :size="11" /></button>
        <button class="mg-ic mg-del" type="button" title="删除" @click="mgDelete(t)"><Icon name="close" :size="11" /></button>
      </div>
      <div v-if="!musicList.length" class="mg-empty">暂无曲目</div>
    </div>
    <template v-if="mgEditingId != null">
      <div class="wc-t" style="margin-top:10px">编辑曲目</div>
      <label class="fld"><span>歌名</span><input v-model="mgForm.name" type="text" /></label>
      <label class="fld"><span>歌手</span><input v-model="mgForm.artist" type="text" /></label>
      <label class="fld"><span>专辑</span><input v-model="mgForm.album" type="text" /></label>
      <label class="fld"><span>歌词（LRC）</span>
        <textarea v-model="mgForm.lrc" rows="4" placeholder="歌词（LRC 格式，留空视为纯音乐）"></textarea>
      </label>
      <label class="ck"><input type="checkbox" v-model="mgForm.visible" /> 公开可见（前台与访客可见）</label>
      <button class="sp-btn" type="button" @click="mgSaveEdit">保存</button>
    </template>
    </template>

    <AccountBindModal v-if="showBind" :provider="PROVIDER" :provider-name="acct?.name || '酷狗音乐'"
      @close="showBind = false" @bound="onBound" />
  </div>
</template>

<style scoped>
.mlc{display:flex;flex-direction:column;gap:8px}
.wc-t{font-size:13px;font-weight:800}
.wc-hint{font-size:11.5px;color:var(--ink-3);line-height:1.6}
/* 配置视图 tab（第 43 轮）：本地曲目 / 账号歌单 两页切换 */
.mtab{display:flex;gap:4px;margin-top:6px;padding:3px;border-radius:10px;background:rgba(30,32,50,.05)}
.mtab-btn{flex:1;border:none;background:transparent;cursor:pointer;font-size:12px;font-weight:700;color:var(--ink-3);
  padding:7px 2px;border-radius:8px;transition:all var(--dur-fast)}
.mtab-btn:hover{color:var(--ink)}
.mtab-btn.active{color:#fff;background:var(--brand);box-shadow:0 4px 12px -6px color-mix(in srgb,var(--brand) 60%,transparent)}
.src-now{font-size:11px;color:var(--ink-3);margin-top:2px}
.src-now b{color:var(--brand);font-weight:700}
/* 音乐库管理（自 SettingsPanel 第21轮迁入，样式随组件走） */
.fld-f{width:100%;box-sizing:border-box;font-size:12px;color:var(--ink-2);padding:7px 0}
.sp-btn{display:inline-block;margin-top:8px;padding:8px 16px;border:none;border-radius:9px;background:var(--brand);color:#fff;font-size:12px;font-weight:700;cursor:pointer;transition:opacity var(--dur-fast)}
.sp-btn:hover{opacity:.9}
.sp-btn:disabled{opacity:.5;cursor:default}
.ck{display:flex;align-items:center;gap:7px;font-size:12px;color:var(--ink-2);margin-top:8px}
.mg-tip{font-size:10.5px;color:var(--ink-3);line-height:1.5}
.mg-list{margin-top:2px;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.mg-row{display:flex;align-items:center;gap:8px;padding:7px 10px;border-bottom:1px solid rgba(30,32,50,.06)}
.mg-row:last-child{border-bottom:none}
.mg-name{flex:1;min-width:0;font-size:12px;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mg-vis{font-size:10px;font-weight:600;color:var(--ink-3);background:rgba(30,32,50,.06);padding:2px 7px;border-radius:99px;flex-shrink:0}
.mg-ic{flex:none;width:22px;height:22px;display:grid;place-items:center;border:none;border-radius:6px;background:transparent;color:var(--ink-3);cursor:pointer;transition:all var(--dur-fast)}
.mg-ic:hover{color:var(--brand);background:rgba(30,32,50,.06)}
.mg-del:hover{color:#FF375F;background:rgba(255,55,95,.08)}
.mg-empty{font-size:12px;color:var(--ink-3);padding:10px;text-align:center}
/* 歌单导入预览（第 41 轮） */
.pl-res{margin-top:10px;display:flex;flex-direction:column;gap:8px}
.pl-sum{display:flex;align-items:center;gap:6px;font-size:11.5px;color:var(--ink-2)}
.pl-sum b{color:var(--brand)}
.pl-src{margin-left:auto;font-size:10px;font-weight:700;color:var(--ink-3);background:rgba(30,32,50,.06);padding:2px 7px;border-radius:99px}
.mg-artist{flex-shrink:0;max-width:34%;font-size:11px;color:var(--ink-3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mg-no{color:#c2762a;background:rgba(255,159,10,.14)}
/* 账号歌单（第 42 轮） */
.acct-row{display:flex;align-items:center;gap:8px;padding:2px 0}
.acct-av{width:24px;height:24px;border-radius:50%;object-fit:cover;flex-shrink:0;border:1px solid var(--line)}
.acct-av-ph{display:grid;place-items:center;font-size:11px;font-weight:800;color:#fff;background:var(--brand)}
.acct-name{font-size:12px;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:40%}
.acct-badge{font-size:10px;font-weight:700;color:#2F9E66;background:rgba(47,158,102,.14);padding:2px 7px;border-radius:99px;flex-shrink:0}
.acct-lnk{border:none;background:transparent;color:var(--brand);font-size:11.5px;font-weight:600;cursor:pointer;padding:2px 4px;flex-shrink:0}
.acct-lnk:hover{opacity:.8}
.acct-lnk:disabled{opacity:.45;cursor:default}
.pl-list{margin-top:4px;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.pl-item{display:flex;align-items:center;gap:8px;padding:7px 10px;border-bottom:1px solid rgba(30,32,50,.06);flex-wrap:wrap}
.pl-item:last-child{border-bottom:none}
.pl-item.on{background:rgba(79,124,255,.06)}
.pl-cv{width:28px;height:28px;border-radius:6px;object-fit:cover;flex-shrink:0}
.pl-cv-ph{display:grid;place-items:center;font-size:12px;color:var(--ink-3);background:rgba(30,32,50,.06)}
.pl-main{flex:1;min-width:0}
.pl-name{font-size:12px;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pl-meta{font-size:10.5px;color:var(--ink-3);margin-top:1px}
.pl-use{margin:0;padding:5px 10px;font-size:11px;flex-shrink:0}
.pl-songs{flex:1 0 100%;margin-top:6px;border-top:1px dashed var(--line);padding-top:6px;display:flex;flex-direction:column;gap:4px}
.pl-song{display:flex;align-items:center;gap:8px;font-size:11px;color:var(--ink-2)}
.pl-song-n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pl-song-a{max-width:32%;color:var(--ink-3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex-shrink:0}
.pl-song-t{font-size:10px;font-weight:600;color:#2F9E66;flex-shrink:0}
.pl-song-t.no{color:#c2762a}
</style>
