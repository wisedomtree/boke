<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { renderMarkdown, parseToc, wordCount } from '@/utils/markdown'
import Icon from '@/components/Ui/Icon'
import SettingsPanel from '@/components/Ui/SettingsPanel.vue'
import SettingsTopBar from '@/components/Ui/SettingsTopBar.vue'
import DualTrack from '@/components/Ui/DualTrack.vue'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'
import CollectPreview from './CollectPreview.vue'
import KbExplorer from './KbExplorer.vue'
import KbTopBar from './KbTopBar.vue'
import KbDetailBar from './KbDetailBar.vue'
import { collectApi } from '@/api/collect'
import { http } from '@/api/client'
import { wikiApi, type WikiDetail, type WikiLineage } from '@/api/llmwiki'
import { graphApi, type GraphOut } from '@/api/graph'
import type { CollectFile } from '@/api/types'
// 知识地图按需加载（路由懒加载思想）：仅在首次打开「知识地图」页时才拉取组件与图谱数据
const KnowledgeMap = defineAsyncComponent(() => import('@/kb/KnowledgeMap.vue'))

// 编辑器引擎开关（D-5）：milkdown 为默认，'vditor' 一行回退（迁移期双依赖共存，P3 后移除 vditor）
const EDITOR_ENGINE = 'milkdown' as const
const EditorVditor = defineAsyncComponent(
  () => EDITOR_ENGINE === 'milkdown'
    ? import('@/components/Editor/EditorMilkdown.vue')
    : import('@/components/Editor/EditorVditor.vue'),
)

const kb = useKbStore()
const ui = useUiStore()

const g = computed(() => kb.group)
const isNew = computed(() => kb.current && !kb.current.id)

const rendered = computed(() => (kb.current ? renderMarkdown(kb.current.content || '') : ''))
const wc = computed(() => (kb.current ? wordCount(kb.current.content || '') : 0))
const rm = computed(() => Math.max(1, Math.round(wc.value / 300)))
// 词条选择以 id 为键：真实子目录下同名文件可能出现在不同文件夹，name 不再唯一
const selWiki = computed(() => kb.wikiDocs.find((w) => w.id === kb.wikiSel) || null)
// 整理后词条：按 wiki_title 匹配真实正文（后端 /llmwiki/wiki 返回 title+content）
const selEntry = computed(() => {
  if (!selWiki.value) return null
  const t = selWiki.value.wiki_title || selWiki.value.name
  return kb.wikiEntries.find((e) => e.title === t) || null
})
const wikiRendered = computed(() => (selEntry.value ? renderMarkdown(selEntry.value.content) : ''))

// ---- LLMwiki：导入 / 重新摄入 / 删除 ----
const wikiUploadInput = ref<HTMLInputElement | null>(null)
const wikiBusy = ref('')
async function onWikiUpload(ev: Event) {
  const el = ev.target as HTMLInputElement
  const f = el.files?.[0]
  if (!f) return
  wikiBusy.value = 'import'
  try {
    // 导入落到当前打开的 LLMwiki 文件夹（未归类=raw 根目录）
    const r = await wikiApi.ingest(f, 'auto', kb.wikiFolder || '')
    await Promise.all([kb.loadWiki(), kb.loadWikiEntries()])
    const n = (r && (r as { accepted?: number }).accepted) || 0
    ui.toast(n > 0 ? `已导入 LLMwiki：${n} 个文件` : '没有可导入的文件（支持 md/txt/pdf）')
  } catch {
    ui.toast('导入失败')
  }
  wikiBusy.value = ''
  el.value = ''
}
async function reingestNow() {
  if (!selWiki.value) return
  wikiBusy.value = 'reingest'
  try {
    await kb.reingestWiki(selWiki.value.id)
    ui.toast(`已重新摄入「${selWiki.value.wiki_title || selWiki.value.name}」`)
  } catch {
    ui.toast('重新摄入失败')
  }
  wikiBusy.value = ''
}
async function removeWikiNow() {
  if (!selWiki.value) return
  cnf.value = {
    t: '删除词条',
    m: `删除「${selWiki.value.wiki_title || selWiki.value.name}」？原始文件与向量将一并移除，此操作不可恢复。`,
    danger: true,
    run: async () => {
      const w = selWiki.value
      if (!w) return
      try { await kb.removeWiki(w.id); ui.toast('词条已删除') }
      catch { ui.toast('删除失败') }
    },
  }
}

// ---- N11/N26/N27：轻量二次确认（替代 window.confirm）----
const cnf = ref<{ t: string; m: string; danger?: boolean; busy?: boolean; run: () => Promise<void> } | null>(null)
async function runConfirm() {
  const c = cnf.value
  if (!c) return
  c.busy = true
  try { await c.run() } finally { cnf.value = null }
}
function confirmPublicToggle() {
  if (!kb.current) return
  const pub = kb.current.public
  cnf.value = {
    t: pub ? '转为私密' : '发布到博客',
    m: pub
      ? '转为私密后，该文章将从博客隐藏，访客链接会提示「未公开」。'
      : '发布到博客后，该文章将面向所有访客公开可见。',
    run: async () => { await kb.togglePublic(); ui.toast(pub ? '已转为私密' : '已发布到博客') },
  }
}
function confirmPublishCompile() {
  if (!kb.current) return
  cnf.value = {
    t: '发布并编译',
    m: '该文章将「发布到博客」并「编译进 LLMwiki」词条库。继续？',
    run: publishAndCompile,
  }
}
function confirmDeleteCurrent() {
  if (!kb.current || !kb.current.id) return
  const t = kb.current.title || '未命名'
  cnf.value = {
    t: '删除记录',
    m: `删除「${t}」？此操作不可恢复，博客中同步移除。`,
    danger: true,
    run: async () => { await kb.removeCurrent(); ui.toast('记录已删除') },
  }
}
// 二级页 → 返回文件夹浏览器：有未保存修改时先确认，避免静默丢失
function backRec() {
  if (!kb.current) return
  if (kb.dirty) {
    cnf.value = {
      t: '放弃未保存的修改',
      m: '返回文件夹会丢弃当前未保存的修改。',
      danger: true,
      run: async () => { kb.closeDoc() },
    }
    return
  }
  kb.closeDoc()
}

// ---- 顶栏「新建」：落到当前打开的记录文件夹（总览/未归类 = 根目录）----
function newRecDoc() {
  kb.createDraft(kb.recFolderId)
}

// ---- LLMwiki 子视图：阅读 / 知识地图 ----
// 第58轮删除「时间线」：它只是把阅读列表按日重排，不产生新信息（用户判定无用），
// 站内也不再加「日志」（用户明确不需要）。
const wikiTab = ref<'read' | 'map'>('read')
const graphMode = ref<'entry' | 'domain'>('entry')
const mapData = ref<GraphOut | null>(null)
const mapBusy = ref(false)
// 入口可见性：只要还有词条或活跃域，就给「知识地图」页签（用户第58轮明确要图谱能力）。
// 数据不足时在页内给「重建图谱」引导——把页签藏起来等于告诉用户「没有这个功能」。
const hasDomains = computed(() => kb.domains.length > 0)
const mapAvailable = computed(() => kb.wikiDocs.length > 0 || hasDomains.value)
async function loadGraph(mode = graphMode.value) {
  try { mapData.value = mode === 'domain' ? await graphApi.domains() : await graphApi.get() }
  catch { mapData.value = null }
}
async function refreshGraph() {
  mapBusy.value = true
  // 域视图为派生投影，随域/成员变化自动反映，无需重建
  try { mapData.value = graphMode.value === 'domain' ? await graphApi.domains() : await graphApi.rebuild() }
  catch { /* 保持现状 */ }
  mapBusy.value = false
}
watch(graphMode, (m) => { void loadGraph(m) })
watch(wikiTab, (v) => { if (v === 'map' && !mapData.value) void loadGraph() })
watch(g, (v) => { if (v === 'wiki') wikiTab.value = 'read' })

// ---- 血缘（P5）：来源类型 + Raw→Wiki 阶段轨迹（随选中词条加载，只读派生）----
const lineage = ref<WikiLineage | null>(null)
const lineageBusy = ref(false)
async function loadLineage(id: string) {
  lineageBusy.value = true
  try { lineage.value = await wikiApi.lineage(id) } catch { lineage.value = null }
  lineageBusy.value = false
}
const originLabel: Record<string, string> = { record: '我的记录', collect: '收集文件', upload: '本地上传' }

// ---- 词条详情面板：原始依据 + 关联知识 + 置信度（编译轨数据） ----
const detail = ref<WikiDetail | null>(null)
const detailBusy = ref(false)
const detailOpen = ref(false)
watch(selWiki, async (w) => {
  detail.value = null
  detailOpen.value = false
  lineage.value = null
  if (!w) return
  // 血缘为派生投影（来源类型 + Raw→Wiki 阶段），与 status 无关，始终尝试加载
  void loadLineage(w.id)
  if (w.status !== 'ready') return
  detailBusy.value = true
  try { detail.value = await wikiApi.detail(w.id) } catch { detail.value = null }
  detailBusy.value = false
})
function toggleDetail() { detailOpen.value = !detailOpen.value }
function pickRelated(docId: string) {
  const w = kb.wikiDocs.find((x) => x.id === docId)
  if (w) kb.selectWiki(w.id)
}

// 标签输入（本地缓冲，失焦/回车写回）
const tagText = ref('')
watch(() => kb.current, (c) => {
  tagText.value = c ? c.tags.join(', ') : ''
})
function commitTags() {
  if (!kb.current) return
  const next = tagText.value.split(/[,，]/).map((t) => t.trim()).filter(Boolean)
  if (JSON.stringify(next) !== JSON.stringify(kb.current.tags)) {
    kb.current.tags = next
    kb.markDirty()
  }
}

// 非“我写的”时退出编辑态，避免误改
watch(g, (v) => { if (v !== 'mine') kb.editing = false })

// 格式图标统一为品牌色系（与 KbLeft 同表，沿品牌紫→蓝→青铺开，随主题切换）
const fmtDot: Record<string, string> = {
  pdf: 'var(--brand)',
  doc: 'var(--brand-2)',
  md: 'var(--brand-3)',
  txt: 'color-mix(in srgb, var(--brand-2) 55%, var(--ink-2))',
  ppt: 'color-mix(in srgb, var(--brand) 70%, var(--brand-2))',
  xls: 'color-mix(in srgb, var(--brand-3) 55%, var(--brand-2))',
  web: 'var(--teal)',
}
function statusLabel(s: string) {
  return { pending: '待索引', indexing: '索引中', ready: '就绪', failed: '失败' }[s] || s
}
function iconOf(pub: boolean) { return pub ? 'eye' : 'note' as const }

// ISO 时间 → 本地「YYYY-MM-DD HH:mm」
function fmtTime(iso: string) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

// ---- 发布联动编译：公开到博客 + 复用 wiki_ops 录入 LLMwiki（单一写回来源）----
const publishBusy = ref(false)
async function publishAndCompile() {
  if (!kb.current) return
  const title = (kb.current.title || '').trim()
  if (!title) { ui.toast('请先填写标题'); return }
  kb.current.public = true
  publishBusy.value = true
  try {
    if (kb.dirty) await kb.save()
    const r = await wikiApi.ingestSource('record', kb.current.id, '')
    await kb.loadWiki()
    ui.toast(r.chunk_count
      ? `已发布并编译进 LLMwiki：「${kb.current.title}」（${r.chunk_count} 分块）`
      : '已发布到博客（LLMwiki 未生成分块）')
  } catch {
    ui.toast('已发布到博客，但编译进 LLMwiki 失败')
  } finally {
    publishBusy.value = false
  }
}

// ---- 记录也是 LLMwiki 的原料：阅读页直接摄入，与收集共用同一条管线 ----
// 发布联动编译仍保留（发布即入库）；这个入口让「先攒原料、稍后统一入库」成立。
const recIngestBusy = ref(false)
async function ingestRecord() {
  if (!kb.current) return
  recIngestBusy.value = true
  try {
    const r = await wikiApi.ingestSource('record', kb.current.id, '')
    await kb.loadWiki()
    ui.toast(r.chunk_count ? `已摄入 LLMwiki（${r.chunk_count} 分块）` : '已摄入 LLMwiki')
  } catch {
    ui.toast('摄入失败，请稍后重试')
  } finally {
    recIngestBusy.value = false
  }
}

// ---- N21：Markdown 语法速查（弹出窗口）----
const mdHelp = ref(false)
const MD_SNIPPETS: { title: string; code: string; desc: string }[] = [
  { title: '标题', code: '## 二级标题', desc: '一到六级：## ~ ######' },
  { title: '粗体 / 斜体', code: '**重点** 与 *强调*', desc: '加粗、斜体' },
  { title: '列表', code: '- 项目一\n  以缩进嵌套\n1. 数字列表', desc: '无序 / 有序列表' },
  { title: '任务清单', code: '- [x] 已完成\n- [ ] 待办', desc: '勾选清单' },
  { title: '引用', code: '> 这是一段引用', desc: '引用他人的话' },
  { title: '行内代码', code: '`const a = 1`', desc: '行内代码片段' },
  { title: '高亮', code: '==重点句==', desc: '荧光底色标记' },
  { title: '文字颜色', code: '{rose|红字} {blue|蓝字} {green|绿字} {amber|橙字} {gray|灰字}',
    desc: '五色可选：rose / blue / green / amber / gray' },
  { title: '代码块', code: '```python\nprint("hi")\n```', desc: '支持多种语言高亮' },
  { title: '链接', code: '[文字](boke://doc/ID)', desc: '支持知识库内部跳转' },
  { title: '图片', code: '![描述](https://…/a.png)', desc: '插入图片' },
  { title: '表格', code: '| 列1 | 列2 |\n| --- | --- |\n| A | B |', desc: '管道符分隔' },
  { title: '分割线', code: '---', desc: '分隔区块' },
]
// 点击片段：复制此条 Markdown 语法到剪贴板
function copyMd(code: string) {
  try {
    navigator.clipboard?.writeText(code)
    ui.toast('已复制 Markdown 片段')
  } catch { /* 剪贴板不可用：静默 */ }
}
// 弹出窗口打开时监听 Esc 关闭（常驻监听，卸载时移除，避免泄漏）
function onDocKeyEsc(e: KeyboardEvent) {
  if (e.key === 'Escape' && mdHelp.value) mdHelp.value = false
}
onMounted(() => window.addEventListener('keydown', onDocKeyEsc))
onBeforeUnmount(() => window.removeEventListener('keydown', onDocKeyEsc))

// ---- 收集：选中 / 上传 / 转存 / 摄入（内容预览由 CollectPreview 组件自持） ----
// 选中收藏文件挂在 store（左栏/中栏共用），这里以计算属性驱动预览
const selCollect = computed(() => kb.selectedCollect)
const collectBusy = ref('')
const uploadInput = ref<HTMLInputElement | null>(null)

// ---- 归一化：原始文件 → LLM 可读 Markdown（首次打开详情时懒转换）----
// 收集的价值不在「存了文件」，而在「转成可被 RAG/图谱消费的 md」，
// 所以详情页把两种产物并列：原始预览保真，Markdown 页签给出模型实际读到的内容。
const cfTab = ref<'raw' | 'md'>('raw')
const cfMd = ref('')
const cfMdState = ref('')
const cfMdReason = ref('')
const cfMdBusy = ref(false)
const MD_TEXT: Record<string, string> = {
  native: '原文即 Markdown，无需转换',
  ready: '已生成 Markdown',
  missing: '尚未转换',
  unsupported: '该格式不转换',
  error: '转换失败',
}
async function loadCollectMd(force = false) {
  const c = selCollect.value
  if (!c || cfMdBusy.value) return
  cfMdBusy.value = true
  try {
    const r = await collectApi.normalize(c.path, force)
    cfMdState.value = r.status
    cfMdReason.value = r.reason
    cfMd.value = r.text || ''
  } catch (e) {
    cfMdState.value = 'error'
    cfMdReason.value = (e as Error)?.message || '转换失败'
  } finally {
    cfMdBusy.value = false
  }
}
watch(() => selCollect.value?.path, (p) => {
  cfTab.value = 'raw'
  cfMd.value = ''
  cfMdState.value = ''
  cfMdReason.value = ''
  if (p) void loadCollectMd()
}, { immediate: true })

function onPickUpload() { uploadInput.value?.click() }
const uploadBusy = ref(false)
async function onUploadChange(ev: Event) {
  const el = ev.target as HTMLInputElement
  const files = Array.from(el.files || [])
  el.value = ''
  if (!files.length) return
  uploadBusy.value = true
  try {
    // 上传落到当前打开的收集文件夹（未归类=collect 根目录）
    const r = await kb.uploadCollectFiles(files, kb.collectFolder || '')
    ui.toast(r.fail.length
      ? `上传 ${r.ok.length} 成功 / ${r.fail.length} 失败（${r.fail[0]}）`
      : `已上传 ${r.ok.length} 个文件到收集`)
  } catch {
    ui.toast('上传失败')
  }
  uploadBusy.value = false
}
// 拖拽多文件到收集区上传
function onDropUpload(ev: DragEvent) {
  ev.preventDefault()
  const files = Array.from(ev.dataTransfer?.files || [])
  if (files.length) { const e = { target: { files } } as unknown as Event; void onUploadChange(e) }
}
// URL 收藏：粘贴 url（可选标题）→ web 类型收集项
const showWebInput = ref(false)
const webUrl = ref('')
const webTitle = ref('')
const webBusy = ref(false)
function toggleWebInput() {
  showWebInput.value = !showWebInput.value
  if (showWebInput.value) webUrl.value = ''
}
async function addWebClip() {
  const u = webUrl.value.trim()
  if (!u) { ui.toast('请粘贴 URL'); return }
  webBusy.value = true
  try {
    await collectApi.addWebClip(u, webTitle.value.trim())
    await kb.loadCollects()
    ui.toast('已收藏到收集（web 类型）')
    showWebInput.value = false
    webUrl.value = ''
    webTitle.value = ''
  } catch {
    ui.toast('收藏失败：链接无效或格式不支持')
  }
  webBusy.value = false
}
function openWebLink(c: CollectFile) {
  const raw = (c.url || '').trim()
  const dest = (raw && (raw.startsWith('http://') || raw.startsWith('https://'))) ? raw : ''
  if (!dest) { ui.toast('该收藏缺少可打开的原链接'); return }
  window.open(dest, '_blank', 'noopener,noreferrer')
}
async function importToKb() {
  if (!selCollect.value) return
  collectBusy.value = 'kb'
  try {
    const r = await collectApi.importToKb(selCollect.value.path)
    ui.toast(`已转存为记录：「${r.title}」`)
    kb.setGroup('mine')
    kb.openDoc(r.id)
  } catch {
    ui.toast('转存失败（仅支持 md/txt）')
  }
  collectBusy.value = ''
}
async function importToWiki() {
  if (!selCollect.value) return
  collectBusy.value = 'wiki'
  const c = selCollect.value
  const r = await kb.ingestCollectFiles([c.path])
  collectBusy.value = ''
  if (r.ok.length) {
    ui.toast(`已摄入 LLMwiki：${r.ok[0].wiki_title}（${r.ok[0].chunk_count} 分块）`)
    kb.loadWiki()
  } else {
    ui.toast('摄入失败：该文件可能已存在或格式受限')
  }
}

// ---- 文章封面：上传到 /api/upload/image，写入 doc_meta.cover（博客卡片据此展示封面）----
const coverInput = ref<HTMLInputElement | null>(null)
const coverBusy = ref(false)
const coverSrc = computed(() => {
  const m = kb.current?.doc_meta
  return m && typeof m.cover === 'string' ? m.cover : ''
})
function onPickCover() { coverInput.value?.click() }
async function onCoverChange(ev: Event) {
  const el = ev.target as HTMLInputElement
  const f = el.files?.[0]
  if (!f) return
  coverBusy.value = true
  try {
    const r = await http.upload<{ url: string }>('/upload/image', f, 'file')
    if (r?.url && kb.current) {
      if (!kb.current.doc_meta) kb.current.doc_meta = {}
      kb.current.doc_meta.cover = r.url
      kb.markDirty()
      ui.toast('封面已更新')
    } else {
      ui.toast('封面上传失败')
    }
  } catch (e) {
    ui.toast((e as Error).message || '封面上传失败，请重试')
  }
  coverBusy.value = false
  el.value = ''
}
function clearCover() {
  if (!kb.current) return
  if (kb.current.doc_meta) delete kb.current.doc_meta.cover
  kb.markDirty()
  ui.toast('已移除封面')
}
</script>

<template>
  <!-- mid-body：知识库中栏是「统一中区」的内容层，只负责显隐；
       矩形（宽 + 高）由 .k-mid.mid-face 上的 useMidMorph 补间（见 KbView / app.css） -->
  <div class="kb-main mid-body">
    <!-- 设置：中栏显示配置表单（v-if 强互斥：任一时刻中栏仅存在一个视图，彻底消除阅读区残留） -->
    <div v-if="g === 'settings'" class="kb-view">
      <!-- 子页签上移到中栏顶栏（不再在内容区另起一块 + sticky），与知识库浏览器共用同一条功能顶栏 -->
      <SettingsTopBar />
      <SettingsPanel />
    </div>

    <!-- 记录：编辑器 / 阅读器 -->
    <div v-else-if="g === 'mine'" class="kb-view">
      <!-- 编辑器仅在「记录」分组激活时渲染，避免与设置视图并存（Vditor 全屏/图片预览等 fixed 层不会残留在设置页上） -->
      <template v-if="g === 'mine' && kb.current && kb.editing">
        <KbDetailBar
          :title="isNew ? '新建文档' : kb.current.title || '未命名'"
          :subtitle="kb.current.category || '未分类'"
          back-title="返回文件夹列表"
          @back="backRec">
          <!-- 命令顺序按使用频率：保存最左，其次发布并编译，最后才是状态切换 -->
          <template #actions>
            <button class="btn btn-ghost" :disabled="kb.saving || !kb.dirty" @click="kb.save()">
              <Icon name="check" :size="14" />{{ kb.saving ? '保存中…' : '保存' }}
            </button>
            <button class="btn btn-primary" :disabled="publishBusy || kb.saving" @click="confirmPublishCompile" title="公开到博客并编译进 LLMwiki">
              <Icon name="kb" :size="14" />{{ publishBusy ? '编译中…' : '发布并编译' }}
            </button>
            <button class="btn btn-ghost" @click="confirmPublicToggle">
              <Icon :name="iconOf(kb.current.public)" :size="14" />
              {{ kb.current.public ? '转为私密' : '发布到博客' }}
            </button>
          </template>
          <template #meta>
            <span class="k-st" :class="kb.current.public ? 'on' : 'off'">
              <span class="dot-pub" v-if="kb.current.public"></span>{{ kb.current.public ? '已发布' : '草稿' }}
            </span>
          </template>
        </KbDetailBar>
        <div class="ed-tool">
          <span class="ft-chip">{{ kb.current.content_type }}</span>
          <input v-model="kb.current.title" class="ed-mini" placeholder="标题" @input="kb.markDirty()" />
          <span class="sep"></span>
          <input v-model="kb.current.category" class="ed-mini" placeholder="分类，如：技术" @input="kb.markDirty()" />
          <input v-model="tagText" class="ed-mini ed-md" placeholder="标签，逗号分隔" @blur="commitTags()" @keydown.enter="commitTags()" />
          <span class="sep"></span>
          <div class="cover-box" :class="{ on: !!coverSrc }" :title="coverSrc ? '更换 / 移除封面' : '添加封面（博客卡片展示）'">
            <button class="cover-btn" :disabled="coverBusy" @click="onPickCover">
              <img v-if="coverSrc" :src="coverSrc" class="cover-thumb" />
              <template v-else><Icon name="image" :size="13" />{{ coverBusy ? '上传中' : '封面' }}</template>
            </button>
            <button v-if="coverSrc" class="cover-x" title="移除封面" @click="clearCover"><Icon name="close" :size="10" /></button>
            <input ref="coverInput" type="file" accept="image/*" style="display:none" @change="onCoverChange" />
          </div>
          <span class="sep"></span>
          <button class="mdhelp-btn" :class="{ on: mdHelp }" title="Markdown 语法速查" @click="mdHelp = !mdHelp">
            <Icon name="key" :size="13" />MD
          </button>
          <span class="sep"></span>
          <span class="ed-hint">{{ wc }} 字 · {{ rm }} 分钟</span>
        </div>
        <Teleport to="body">
          <Transition name="mdh">
            <div v-if="mdHelp" class="mdh-mask" @click.self="mdHelp = false">
              <div class="mdh-panel">
                <div class="mdh-head">
                  <b><Icon name="key" :size="13" />Markdown 语法速查</b>
                  <button class="icon-btn" title="关闭" @click="mdHelp = false"><Icon name="close" :size="13" /></button>
                </div>
                <div class="mdh-grid">
                  <div v-for="s in MD_SNIPPETS" :key="s.title" class="mdh-item" title="点击复制" @click="copyMd(s.code)">
                    <b>{{ s.title }}</b>
                    <pre><code>{{ s.code }}</code></pre>
                    <small>{{ s.desc }}</small>
                  </div>
                </div>
              </div>
            </div>
          </Transition>
        </Teleport>
        <EditorVditor :model-value="kb.current.content" @change="kb.markDirty" @update:model-value="kb.current.content = $event" />
      </template>

      <template v-else-if="kb.current">
        <div class="reader">
          <KbDetailBar
            :title="kb.current.title || '未命名'"
            :subtitle="`${kb.current.category || '未分类'} · ${wc} 字 · ${rm} 分钟`"
            back-title="返回文件夹列表"
            @back="backRec">
            <template #lead>
              <div class="reader-ic" :style="{ background: 'var(--brand)' }">
                <Icon :name="iconOf(kb.current.public)" :size="16" />
              </div>
            </template>
            <template #actions>
              <button class="btn btn-ghost" @click="kb.setEditing(true)"><Icon name="pencil" :size="14" />编辑</button>
              <button class="btn btn-ghost" :disabled="recIngestBusy" @click="ingestRecord">
                <Icon name="kb" :size="14" />{{ recIngestBusy ? '摄入中…' : '摄入 LLMwiki' }}
              </button>
            </template>
            <template #meta>
              <span class="pill" :class="kb.current.public ? 'pill-green' : 'pill-gray'">
                {{ kb.current.public ? '公开' : '私密' }}
              </span>
              <div class="rd-ops">
                <button class="icon-btn del" title="删除记录" @click="confirmDeleteCurrent"><Icon name="close" :size="15" /></button>
              </div>
            </template>
          </KbDetailBar>
          <div class="reader-pages"><div class="md-doc" v-html="rendered"></div></div>
        </div>
      </template>
      <!-- 浏览器：左栏选中文件夹后，中栏列出该文件夹下的记录（顶栏工具 + 列表/网格） -->
      <template v-else-if="kb.recFolder !== null">
        <KbTopBar group="mine" @new="newRecDoc" />
        <KbExplorer group="mine" />
      </template>
      <div v-else class="kb-view-empty">
        <div class="empty"><div class="big">📁</div>从左侧选择文件夹，查看其中的文档</div>
      </div>
    </div>

    <!-- 收集：不是我写的 -->
    <div v-else-if="g === 'other'" class="kb-view" @dragover.prevent @drop="onDropUpload">
      <!-- 选中文件后进入预览二级页：浏览顶栏让位给统一的 52px 详情栏 -->
      <KbTopBar v-if="!selCollect" group="other" @web="toggleWebInput" @upload="onPickUpload" />
      <input ref="uploadInput" type="file" multiple style="display:none" @change="onUploadChange" />

      <div v-if="showWebInput" class="web-input">
        <div class="web-head">
          <span class="web-t"><Icon name="link" :size="13" />收藏网页链接</span>
          <button class="icon-btn" style="width:22px;height:22px" @click="showWebInput = false"><Icon name="close" :size="13" /></button>
        </div>
        <div class="web-row">
          <input v-model="webUrl" class="ed-mini web-url" placeholder="粘贴 URL，如 https://example.com/article" @keydown.enter="addWebClip" @keydown.esc="showWebInput = false" />
          <input v-model="webTitle" class="ed-mini" placeholder="可选标题（留空自动抓取）" @keydown.enter="addWebClip" />
          <button class="btn btn-primary" :disabled="webBusy" @click="addWebClip">
            <Icon name="check" :size="13" />{{ webBusy ? '收藏中…' : '收藏' }}
          </button>
        </div>
        <div class="web-hint">仅保存链接与元信息（不抓取全文），离线或目标不可达时自动用主机名兜底。</div>
      </div>

      <!-- 预览二级页：文件身份、返回与操作全部收进同一条 52px 详情栏（不再自建两行头） -->
      <KbDetailBar v-if="selCollect"
        :title="selCollect.name"
        :subtitle="`${selCollect.path}${selCollect.size > 0 ? ' · ' + Math.max(1, Math.round(selCollect.size / 1024)) + ' KB' : ''}`"
        back-title="返回文件列表"
        @back="kb.selectCollect(null)">
        <template #lead>
          <span class="cf-ic" :style="{ background: fmtDot[selCollect.format] || '#5A5C6E' }">{{ selCollect.format.slice(0, 3).toUpperCase() }}</span>
        </template>
        <template #actions>
          <template v-if="selCollect.format === 'web'">
            <button class="btn btn-primary" @click="openWebLink(selCollect)">
              <Icon name="link" :size="14" />打开链接
            </button>
          </template>
          <template v-else>
            <button class="btn btn-ghost" :disabled="!!collectBusy || selCollect.md_status === 'unsupported'"
              :title="selCollect.md_status === 'unsupported' ? '该格式不支持转换，无法转存' : ''" @click="importToKb">
              <Icon name="note" :size="14" />{{ collectBusy === 'kb' ? '转存中…' : '转存为记录' }}
            </button>
            <button class="btn btn-primary" :disabled="!!collectBusy || selCollect.md_status === 'unsupported'"
              :title="selCollect.md_status === 'unsupported' ? '该格式不支持转换，无法摄入' : ''" @click="importToWiki">
              <Icon name="kb" :size="14" />{{ collectBusy === 'wiki' ? '摄入中…' : '摄入 LLMwiki' }}
            </button>
          </template>
        </template>
      </KbDetailBar>

      <!-- 两种产物并列：原始保真 vs 归一化 Markdown（模型实际读到的内容）。
           转换在首次打开时自动进行，这里只负责切换与状态提示。 -->
      <div v-if="selCollect" class="cf-tabsbar">
        <div class="cf-tabs">
          <button :class="{ on: cfTab === 'raw' }" @click="cfTab = 'raw'">原始预览</button>
          <button :class="{ on: cfTab === 'md' }" @click="cfTab = 'md'">
            Markdown
            <span v-if="cfMdBusy" class="spin cf-tab-spin"></span>
          </button>
        </div>
        <span class="cf-md-state" :class="cfMdState">
          {{ MD_TEXT[cfMdState] || (cfMdBusy ? '正在转换…' : '') }}
        </span>
      </div>

      <!-- 选中文件的内容预览：原始按类型分派渲染；Markdown 展示归一化后的模型可读文本 -->
      <CollectPreview v-if="selCollect && cfTab === 'raw'" :file="selCollect" />
      <div v-else-if="selCollect" class="cf-mdpane">
        <div v-if="cfMdBusy" class="cf-md-empty"><span class="spin"></span>正在转换为 Markdown…</div>
        <div v-else-if="cfMdState === 'unsupported' || cfMdState === 'error'" class="cf-md-empty">
          {{ cfMdReason || MD_TEXT[cfMdState] || '无法转换' }}
        </div>
        <div v-else-if="!cfMd" class="cf-md-empty">暂无 Markdown 内容</div>
        <div v-else class="md-doc cf-md" v-html="renderMarkdown(cfMd)"></div>
      </div>

      <!-- 浏览器：左栏文件夹 → 中栏文件列表（搜索 / 排序 / 列表-网格），点文件再进预览 -->
      <KbExplorer v-if="!selCollect" group="other" />
    </div>

    <!-- LLMwiki：词条列表在左栏，中栏为阅读区（全宽），展示真实整理正文 -->
    <div v-else-if="g === 'wiki'" class="kb-view">
      <!-- 顶栏收拢所有功能性内容：页签（阅读/知识地图）+ 面包屑/搜索/排序/视图 + 导入。
           browsable 只表示「是否在二级阅读页」：地图模式也保留面包屑，
           否则页签会因面包屑消失而整组左移（工具是否显示由 wikiTab==='map' 单独排除）。 -->
      <KbTopBar group="wiki" :wiki-tab="wikiTab" :browsable="!selWiki" :detail="!!selWiki"
        :map-available="mapAvailable" :map-nodes="mapData && graphMode === 'entry' ? mapData.nodes.length : undefined"
        @update:wiki-tab="wikiTab = $event" @import="wikiUploadInput?.click()" @back="kb.selectWiki('')" />
      <input ref="wikiUploadInput" type="file" style="display:none" @change="onWikiUpload" />
      <div class="wiki">
        <div class="wiki-read">
          <template v-if="wikiTab === 'map'">
            <div class="kmap-wrap">
              <!-- 域折叠：先聚合成域节点（规模可控），再展开条目级图谱 -->
              <div v-if="hasDomains" class="map-mode">
                <button class="mm-btn" :class="{ on: graphMode === 'entry' }" @click="graphMode = 'entry'">条目</button>
                <button class="mm-btn" :class="{ on: graphMode === 'domain' }" @click="graphMode = 'domain'">域</button>
              </div>
              <KnowledgeMap v-if="mapData" :graph="mapData" />
              <!-- 图谱数据为空时不再退回阅读列表（那会让用户以为页签点坏了），改为空态 + 重建引导 -->
              <div v-else class="kb-view-empty">
                <div class="empty">
                  <div class="big">🕸️</div>
                  {{ mapBusy ? '正在读取图谱…' : '暂无图谱数据：词条与关联积累后会在这里连成网络' }}
                  <button class="btn btn-ghost" style="margin-top:10px" :disabled="mapBusy" @click="refreshGraph">
                    <Icon name="undo" :size="13" />{{ mapBusy ? '处理中…' : '重建图谱' }}
                  </button>
                </div>
              </div>
              <button class="btn btn-ghost kmap-rebuild" :disabled="mapBusy" @click="refreshGraph">
                <Icon name="undo" :size="13" />{{ mapBusy ? '处理中…' : (graphMode === 'domain' ? '刷新' : '重建图谱') }}
              </button>
            </div>
          </template>
          <template v-else>
          <KbDetailBar v-if="selWiki" hide-back
            :title="selWiki.wiki_title || selWiki.name"
            :subtitle="`${selWiki.format.toUpperCase()} · ${selWiki.chunk_count} 个分块 · 来源 ${selWiki.name}`">
            <template #meta>
              <span class="pill" :class="selWiki.status === 'ready' ? 'pill-green' : 'pill-gray'">{{ statusLabel(selWiki.status) }}</span>
              <DualTrack :status="selWiki.status" :compiled="selWiki.compiled" />
              <div class="wr-ops">
                <button v-if="selWiki.status === 'ready'" class="icon-btn" :class="{ on: detailOpen }" title="详情"
                  @click="toggleDetail"><Icon :name="detailOpen ? 'close' : 'doc'" :size="15" /></button>
                <button class="icon-btn" title="重新摄入" :disabled="!!wikiBusy" @click="reingestNow"><Icon name="undo" :size="15" /></button>
                <button class="icon-btn del-wiki" title="删除词条" :disabled="!!wikiBusy" @click="removeWikiNow"><Icon name="close" :size="15" /></button>
              </div>
            </template>
          </KbDetailBar>

          <!-- 词条详情抽屉：置信度 + 原始依据(chunks) + 关联知识 -->
          <div v-if="selWiki && detailOpen" class="wr-detail">
            <div v-if="detailBusy" class="wr-det-empty"><div class="spin"></div></div>
            <template v-else>
              <div v-if="detail" class="wr-det-sec">
                <span class="wr-det-t"><Icon name="star" :size="12" />置信度</span>
                <div class="wr-conf">
                  <span class="wr-conf-n">{{ detail.confidence ?? '--' }}</span>
                  <span class="wr-conf-u">%</span>
                  <div class="wr-conf-bar"><i :style="{ width: (detail.confidence ?? 0) + '%' }"></i></div>
                  <span class="wr-conf-hint">P3 将升级为三层复合评估</span>
                </div>
              </div>

              <div v-if="detail && detail.chunks.length" class="wr-det-sec">
                <span class="wr-det-t"><Icon name="doc" :size="12" />原始依据 <em>({{ detail.chunks.length }})</em></span>
                <div class="wr-chunks">
                  <div v-for="(ch, i) in detail.chunks" :key="ch.chunk_id" class="wr-chunk">
                    <span class="wr-chk-idx">{{ i + 1 }}</span>
                    <div class="wr-chk-bd">
                      <div class="wr-chk-path"><Icon name="folder" :size="10" />{{ ch.source_path || '未命名来源' }}</div>
                      <div class="wr-chk-txt">{{ ch.content }}</div>
                    </div>
                  </div>
                </div>
              </div>

              <div v-if="detail && detail.related.length" class="wr-det-sec">
                <span class="wr-det-t"><Icon name="kb" :size="12" />关联知识</span>
                <div class="wr-rel">
                  <button v-for="(r, i) in detail.related" :key="r.doc_id" class="wr-rel-chip"
                    @click="pickRelated(r.doc_id)">
                    <span class="wr-rel-i">{{ i + 1 }}</span>{{ r.title }}
                  </button>
                </div>
              </div>

              <!-- 血缘（P5）：来源类型 + Raw→Wiki 阶段轨迹（由 superseded 派生，只读） -->
              <div v-if="lineage" class="wr-det-sec">
                <span class="wr-det-t"><Icon name="link" :size="12" />血缘</span>
                <div class="lin">
                  <div class="lin-origin">
                    <span class="lin-badge">{{ originLabel[lineage.origin] || lineage.origin }}</span>
                    <span class="lin-ref" :title="lineage.source_path">{{ lineage.origin_ref || lineage.source_path || '—' }}</span>
                  </div>
                  <div class="lin-flow">
                    <span class="lin-node">原文 <em>{{ lineage.stages.raw }}</em></span>
                    <span class="lin-arrow">→</span>
                    <span class="lin-node" :class="{ dim: lineage.stages.raw_superseded > 0 }">直切 <em>{{ lineage.stages.raw_superseded > 0 ? '已取代' : '有效' }}</em></span>
                    <span class="lin-arrow">→</span>
                    <span class="lin-node" :class="{ on: lineage.stages.compiled > 0, dim: !lineage.stages.compiled }">编译 <em>{{ lineage.stages.compiled }}</em></span>
                  </div>
                  <div class="lin-time">
                    <span v-if="lineage.created_at">录入 {{ fmtTime(lineage.created_at) }}</span>
                    <span v-if="lineage.compiled_at">· 编译 {{ fmtTime(lineage.compiled_at) }}</span>
                  </div>
                </div>
              </div>

              <div v-if="detail && detail.compiled_at" class="wr-det-foot">
                <Icon name="note" :size="11" />📝 更新记录：{{ fmtTime(detail.compiled_at) }} 由 AI 自动编译
              </div>

              <div v-if="detail && !detail.chunks.length && !detail.related.length" class="wr-det-empty">暂无详情数据（可重新摄入）</div>
            </template>
          </div>

          <div v-if="selWiki && selEntry" class="wr-scroll">
            <div class="wr-doc">
              <span class="src"><Icon name="kb" :size="11" />LLMwiki 整理词条</span>
              <div class="md-doc" v-html="wikiRendered"></div>
            </div>
          </div>
          <div v-else-if="selWiki" class="kb-view-empty">
            <div class="empty">
              <div class="big">🧩</div>
              暂无整理正文（可尝试重新摄入）
              <button class="btn btn-ghost" style="margin-top:10px" :disabled="!!wikiBusy" @click="reingestNow">
                <Icon name="undo" :size="13" />重新摄入
              </button>
            </div>
          </div>
          <!-- 浏览器：左栏文件夹 → 中栏词条原文列表，点词条再进阅读二级页 -->
          <KbExplorer v-else-if="wikiTab === 'read'" group="wiki" />
          </template>
        </div>
      </div>
    </div>

    <ConfirmDialog v-if="cnf" :title="cnf.t" :message="cnf.m" :danger="cnf.danger" :busy="cnf.busy"
      confirm-text="确认" @confirm="runConfirm()" @cancel="cnf = null" />
  </div>
</template>

<style scoped>
.k-st{font-size:11px;font-weight:700;display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:99px;flex-shrink:0}
.k-st.on{background:rgba(48,209,88,.16);color:#179a3b}
.k-st.off{background:rgba(30,32,50,.08);color:var(--ink-2)}
.ed-mini{flex:none;height:26px;padding:0 9px;border:1px solid var(--line);border-radius:8px;font-size:12px;max-width:150px;outline:none;background:var(--paper-sheen)}
.ed-mini:focus{border-color:var(--brand)}
.ed-mini.ed-md{max-width:190px}
.ed-hint{font-size:11px;color:var(--ink-3);white-space:nowrap}
/* MD 速查面板（N21） */
.mdhelp-btn{flex:none;height:24px;padding:0 9px;display:inline-flex;align-items:center;gap:4px;border-radius:8px;
  border:1px solid var(--line);background:var(--surface-3);color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;transition:all var(--dur-fast)}
.mdhelp-btn:hover{color:var(--brand);border-color:var(--brand)}
.mdhelp-btn.on{color:#fff;border-color:transparent;background:var(--brand)}
.mdhelp-btn svg{width:12px;height:12px}
/* 文章封面控件：无封面=图标按钮，有封面=缩略图 + 移除 */
.cover-box{flex:none;position:relative;display:inline-flex;align-items:center}
.cover-btn{flex:none;height:24px;padding:0 9px;display:inline-flex;align-items:center;gap:4px;border-radius:8px;
  border:1px solid var(--line);background:var(--surface-3);color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;transition:all var(--dur-fast)}
.cover-btn:hover{color:var(--brand);border-color:var(--brand)}
.cover-btn:disabled{opacity:.6;cursor:default}
.cover-btn svg{width:12px;height:12px}
.cover-thumb{width:20px;height:20px;border-radius:5px;object-fit:cover;display:block}
.cover-box.on .cover-btn{padding:0 26px 0 2px;border-color:var(--brand);color:var(--brand)}
.cover-x{position:absolute;right:3px;top:50%;transform:translateY(-50%);width:15px;height:15px;border-radius:50%;
  display:grid;place-items:center;color:#fff;background:rgba(255,55,95,.85);cursor:pointer;z-index:2}
.cover-x svg{width:9px;height:9px}
/* MD 速查弹出窗口（Teleport 到 body，居中弹窗 + 遮罩） */
.mdh-mask{position:fixed;inset:0;z-index:1000;display:grid;place-items:center;padding:24px;
  background:rgba(14,16,28,.4);backdrop-filter:blur(6px)}
.mdh-panel{width:min(680px,92vw);max-height:82vh;display:flex;flex-direction:column;border:1px solid var(--line);
  border-radius:16px;background:color-mix(in srgb,var(--paper) calc(var(--l4-a,1) * 100%),transparent);box-shadow:0 26px 70px -18px rgba(20,22,40,.5);overflow:hidden}
.mdh-head{flex:none;display:flex;align-items:center;justify-content:space-between;padding:12px 16px;font-size:13px;
  color:var(--ink);border-bottom:1px solid var(--line)}
.mdh-head b{display:inline-flex;align-items:center;gap:6px}
.mdh-head svg{width:13px;height:13px;color:var(--brand)}
.mdh-grid{flex:1;min-height:0;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:8px;padding:12px 14px}
.mdh-item{display:flex;flex-direction:column;gap:5px;padding:9px 10px;border:1px solid var(--line);border-radius:10px;
  background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);cursor:pointer;transition:border-color var(--dur-fast),transform var(--dur-fast)}
.mdh-item:hover{border-color:var(--brand);transform:translateY(-1px)}
.mdh-item b{font-size:11.5px;color:var(--ink)}
.mdh-item pre{margin:0;padding:6px 8px;border-radius:7px;background:rgba(30,32,50,.05);
  font-family:var(--mono);font-size:11px;color:var(--ink-2);overflow:auto;white-space:pre-wrap;word-break:break-word}
.mdh-item small{font-size:10px;color:var(--ink-3)}
.mdh-enter-active{transition:opacity var(--dur-mid) ease}
.mdh-enter-active .mdh-panel{transition:transform var(--dur-mid) var(--ease-out)}
.mdh-leave-active{transition:opacity var(--dur-fast) ease}
.mdh-enter-from,.mdh-leave-to{opacity:0}
.mdh-enter-from .mdh-panel{transform:translateY(14px) scale(.98)}
.mdh-leave-to .mdh-panel{transform:translateY(8px) scale(.99)}
.ed-tool input.ed-mini{color:var(--ink)}
.kb-view-empty{flex:1;min-height:0;display:grid;place-items:center}
.rd-ops{display:flex;align-items:center;gap:4px}
.rd-ops .icon-btn.del{opacity:.6}
.rd-ops .icon-btn.del:hover:not(:disabled){opacity:1;color:#FF375F;background:rgba(255,55,95,.1)}
.collect-grid{flex:1;min-height:0;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;padding:16px;align-content:start}
.cfile{display:flex;align-items:center;gap:9px;padding:11px 12px;background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);border:1px solid var(--line);border-radius:12px;box-shadow:var(--sh-card);cursor:pointer;transition:transform var(--dur-fast),box-shadow var(--dur-fast)}
.cfile:hover{transform:translateY(-2px)}
.cf-ic{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;color:#fff;font-size:8px;font-weight:800;flex-shrink:0}
.cf-bd{flex:1;min-width:0}
.cf-go{color:var(--ink-3);display:grid;place-items:center}
.cf-go svg{width:14px;height:14px}
.cfile.active{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 14%,transparent)}
.cfile.ingesting{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 14%,transparent);opacity:.92}
.cf-ing{display:inline-flex;align-items:center;gap:5px;font-size:10px;font-weight:700;color:var(--brand);margin-top:3px}
.cf-ing .spin{width:10px;height:10px;border:2px solid color-mix(in srgb,var(--brand) 25%,transparent);border-top-color:var(--brand);border-radius:50%;animation:spin .7s linear infinite}

/* 归一化双页签：原始保真 / Markdown 可读，右侧常驻状态让用户知道是否已转换 */
.cf-tabsbar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:6px 12px;
  border-bottom:1px solid var(--line);flex-shrink:0}
.cf-tabs{display:flex;gap:2px;padding:2px;border-radius:8px;background:color-mix(in srgb,var(--ink) 5%,transparent)}
.cf-tabs button{border:none;background:none;padding:3px 10px;border-radius:6px;font-size:11px;font-weight:700;
  color:var(--ink-3);cursor:pointer;display:inline-flex;align-items:center;gap:5px;transition:background var(--dur-fast),color var(--dur-fast)}
.cf-tabs button:hover{color:var(--ink)}
.cf-tabs button.on{background:var(--paper);color:var(--ink);box-shadow:0 1px 2px rgba(0,0,0,.08)}
.cf-md-state{font-size:10px;font-weight:600;color:var(--ink-3);white-space:nowrap}
.cf-md-state.ready,.cf-md-state.native{color:color-mix(in srgb,var(--mint) 62%,var(--ink))}
.cf-md-state.unsupported,.cf-md-state.error{color:color-mix(in srgb,var(--warm) 62%,var(--ink))}
.cf-mdpane{flex:1;min-height:0;overflow-y:auto;padding:18px 22px}
.cf-md{max-width:820px;margin:0 auto}
.cf-md-empty{display:grid;place-items:center;gap:8px;min-height:180px;color:var(--ink-3);font-size:12px}
.cf-tab-spin{width:10px;height:10px;border:2px solid color-mix(in srgb,var(--brand) 25%,transparent);
  border-top-color:var(--brand);border-radius:50%;animation:spin .7s linear infinite}

/* URL 收藏输入 */
.web-input{flex-shrink:0;border-bottom:1px solid var(--line);background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);padding:12px 16px;display:flex;flex-direction:column;gap:9px}
.web-head{display:flex;align-items:center;justify-content:space-between}
.web-t{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;color:var(--ink)}
.web-row{display:flex;gap:8px;align-items:center}
.web-url{flex:1.4;min-width:0}
.web-row .ed-mini{flex:none}
.web-hint{font-size:11px;color:var(--ink-3)}
.wr-ops{display:flex;align-items:center;gap:4px;flex:none}
.wr-ops .icon-btn{opacity:.7}
.wr-ops .icon-btn:hover:not(:disabled){opacity:1;color:var(--brand)}
.wr-ops .icon-btn.del-wiki:hover:not(:disabled){color:#FF375F}
.wfic{width:26px;height:26px;border-radius:7px;display:grid;place-items:center;color:#fff;font-size:8px;font-weight:800;flex-shrink:0;margin-right:4px}
.kmap-wrap{flex:1;min-height:0;position:relative;padding:14px 20px 4px}
.kmap-rebuild{position:absolute;right:20px;top:16px;z-index:3}
/* 地图投影切换：条目级 / 域折叠 */
.map-mode{position:absolute;left:20px;top:16px;z-index:3;display:flex;gap:2px;padding:2px;border-radius:9px;
  border:1px solid var(--line);background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent)}
.mm-btn{padding:4px 12px;border-radius:7px;font-size:11.5px;font-weight:600;color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.mm-btn:hover{color:var(--ink)}
.mm-btn.on{background:var(--brand);color:#fff}
/* 时间线：按日分组、倒序 */
.tl-wrap{flex:1;min-height:0;overflow-y:auto;padding:16px 22px 28px}
.tl-group{margin-bottom:14px}
.tl-day{display:flex;align-items:center;gap:8px;font-size:12px;font-weight:700;color:var(--ink-2);margin-bottom:8px}
.tl-dot{width:7px;height:7px;border-radius:50%;background:var(--brand);flex:none}
.tl-items{display:flex;flex-direction:column;gap:6px;padding-left:15px;border-left:1px solid var(--line)}
.tl-item{display:flex;align-items:center;gap:9px;padding:9px 12px;border:1px solid var(--line);border-radius:10px;
  background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);cursor:pointer;text-align:left;transition:all var(--dur-fast)}
.tl-item:hover{border-color:var(--brand);transform:translateX(2px)}
.tl-item.active{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 14%,transparent)}
.tl-st{width:7px;height:7px;border-radius:50%;flex:none;background:var(--ink-3)}
.tl-st.ready{background:#30D158}
.tl-st.indexing,.tl-st.pending_compile{background:#FF9F0A}
.tl-st.failed{background:#FF375F}
.tl-nm{flex:1;min-width:0;font-size:12.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tl-mt{font-size:10.5px;color:var(--ink-3);white-space:nowrap}
/* 血缘：来源类型 + Raw→Wiki 阶段轨迹 */
.lin{display:flex;flex-direction:column;gap:9px}
.lin-origin{display:flex;align-items:center;gap:8px;min-width:0}
.lin-badge{flex:none;padding:3px 9px;border-radius:99px;font-size:10.5px;font-weight:700;color:#fff;background:var(--brand)}
.lin-ref{font-size:11px;color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lin-flow{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.lin-node{display:inline-flex;align-items:center;gap:5px;padding:4px 10px;border-radius:8px;font-size:11px;
  color:var(--ink-2);background:rgba(30,32,50,.05);border:1px solid var(--line)}
.lin-node em{font-style:normal;font-weight:800;color:var(--ink)}
.lin-node.on{border-color:color-mix(in srgb, var(--brand) 45%, var(--line));color:var(--ink)}
.lin-node.dim{opacity:.5}
.lin-arrow{color:var(--ink-3);font-size:11px}
.lin-time{font-size:10.5px;color:var(--ink-3);display:flex;gap:5px}
.wr-det-foot{margin:4px 16px 0;padding:9px 12px;border-top:1px dashed var(--line);font-size:11px;color:var(--ink-3);display:flex;align-items:center;gap:6px}
.wr-det-foot svg{width:11px;height:11px}
</style>
