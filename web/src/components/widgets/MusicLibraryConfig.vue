<script setup lang="ts">
// 音乐库管理（仅作者）：上传音频建曲目 / 编辑信息与歌词 / 删除。
// 第24轮自 SettingsPanel「个性化」迁入：挂在侧边栏管理「音乐播放器」卡片左侧配置区，
// 与其他组件配置面板同级、独立成文件（组件隔离原则）。
// 曲目数据是前台 MusicWidget 与初始页播放的单一来源；管理操作即时保存，不走组件草稿。
import { reactive, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { http, ApiError } from '@/api/client'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const auth = useAuthStore()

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
</script>

<template>
  <div v-if="auth.isAuthor" class="mlc">
    <div class="wc-t">音乐库</div>
    <div class="wc-hint">上传音频 或 填直链音源 → 建曲目（可编辑名称/歌手/专辑/歌词/可见）。前台与初始页从此库取曲播放，不做管理。</div>
    <div class="set-row"><span class="set-t">上传音频建曲目</span></div>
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
  </div>
</template>

<style scoped>
.mlc{display:flex;flex-direction:column;gap:8px}
.wc-t{font-size:13px;font-weight:800}
.wc-hint{font-size:11.5px;color:var(--ink-3);line-height:1.6}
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
</style>
