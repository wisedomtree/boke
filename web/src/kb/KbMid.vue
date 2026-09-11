<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { renderMarkdown, parseToc, wordCount } from '@/utils/markdown'
import DOMPurify from 'dompurify'
import Icon from '@/components/Ui/Icon'
import SettingsPanel from '@/components/Ui/SettingsPanel.vue'
import DualTrack from '@/components/Ui/DualTrack.vue'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'
import { collectApi, type CollectPreview } from '@/api/collect'
import { http } from '@/api/client'
import { wikiApi, type WikiDetail } from '@/api/llmwiki'
import { graphApi, type GraphOut } from '@/api/graph'
import KnowledgeMap from '@/kb/KnowledgeMap.vue'
import type { CollectFile, WikiDoc } from '@/api/types'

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
const chunkTotal = computed(() => kb.wikiDocs.reduce((s, w) => s + (w.chunk_count || 0), 0))
const selWiki = computed(() => kb.wikiDocs.find((w) => w.name === kb.wikiSel) || null)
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
    const r = await wikiApi.ingest(f)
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

// ---- 知识地图：中栏「阅读 · 知识地图」子导航（内联 SVG，数据足够才渲染入口）----
const mapData = ref<GraphOut | null>(null)
const mapTab = ref(false)
const mapBusy = ref(false)
const graphReady = computed(() => !!mapData.value && mapData.value.nodes.length >= 3 && mapData.value.edges.length >= 2)
async function loadGraph() {
  try { mapData.value = await graphApi.get() } catch { mapData.value = null }
}
async function refreshGraph() {
  mapBusy.value = true
  try { mapData.value = await graphApi.rebuild() } catch { /* 保持现状 */ }
  mapBusy.value = false
}
watch(g, (v) => { if (v === 'wiki') void loadGraph() })
watch(mapTab, (v) => { if (v && !mapData.value) void loadGraph() })

// ---- 词条详情面板：原始依据 + 关联知识 + 置信度（编译轨数据） ----
const detail = ref<WikiDetail | null>(null)
const detailBusy = ref(false)
const detailOpen = ref(false)
watch(selWiki, async (w) => {
  detail.value = null
  detailOpen.value = false
  if (!w || w.status !== 'ready') return
  detailBusy.value = true
  try { detail.value = await wikiApi.detail(w.id) } catch { detail.value = null }
  detailBusy.value = false
})
function toggleDetail() { detailOpen.value = !detailOpen.value }
function pickRelated(docId: string) {
  const w = kb.wikiDocs.find((x) => x.id === docId)
  if (w) kb.selectWiki(w.name)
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

// 摄入中文件集（驱动卡片/预览「摄入中」状态流转）
const ingesting = computed<Set<string>>(() => new Set(kb.collectIngesting))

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
function fmtGrad(w: WikiDoc) { return fmtDot[w.format] || 'var(--brand-2)' }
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

// ---- N21：Markdown 语法速查（弹出窗口）----
const mdHelp = ref(false)
const MD_SNIPPETS: { title: string; code: string; desc: string }[] = [
  { title: '标题', code: '## 二级标题', desc: '一到六级：## ~ ######' },
  { title: '粗体 / 斜体', code: '**重点** 与 *强调*', desc: '加粗、斜体' },
  { title: '列表', code: '- 项目一\n  以缩进嵌套\n1. 数字列表', desc: '无序 / 有序列表' },
  { title: '任务清单', code: '- [x] 已完成\n- [ ] 待办', desc: '勾选清单' },
  { title: '引用', code: '> 这是一段引用', desc: '引用他人的话' },
  { title: '行内代码', code: '`const a = 1`', desc: '行内代码片段' },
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

// ---- 收集：选中 / 上传 / 转存 / 摄入 / 预览 ----
// 选中收藏文件挂在 store（左栏/中栏共用），这里以计算属性驱动预览
const selCollect = computed(() => kb.selectedCollect)
const collectBusy = ref('')
const uploadInput = ref<HTMLInputElement | null>(null)
const collectPreview = ref<CollectPreview | null>(null)
const collectPreviewBusy = ref(false)
watch(selCollect, async (c) => {
  if (!c) { collectPreview.value = null; return }
  collectPreviewBusy.value = true
  try { collectPreview.value = await collectApi.content(c.path) }
  catch { collectPreview.value = null }
  collectPreviewBusy.value = false
})

function onPickUpload() { uploadInput.value?.click() }
const uploadBusy = ref(false)
async function onUploadChange(ev: Event) {
  const el = ev.target as HTMLInputElement
  const files = Array.from(el.files || [])
  el.value = ''
  if (!files.length) return
  uploadBusy.value = true
  try {
    const r = await kb.uploadCollectFiles(files)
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
  <div class="kb-main">
    <!-- 设置：中栏显示配置表单（v-if 强互斥：任一时刻中栏仅存在一个视图，彻底消除阅读区残留） -->
    <div v-if="g === 'settings'" class="kb-view">
      <SettingsPanel />
    </div>

    <!-- 记录：编辑器 / 阅读器 -->
    <div v-else-if="g === 'mine'" class="kb-view">
      <!-- 编辑器仅在「记录」分组激活时渲染，避免与设置视图并存（Vditor 全屏/图片预览等 fixed 层不会残留在设置页上） -->
      <template v-if="g === 'mine' && kb.current && kb.editing">
        <div class="kb-ed-head">
          <div class="crumbs">
            <span>我写的</span><span>/</span>
            <b>{{ isNew ? '新建文档' : kb.current.title || '未命名' }}</b>
          </div>
          <div style="flex:1"></div>
          <span class="k-st" :class="kb.current.public ? 'on' : 'off'">
            <span class="dot-pub" v-if="kb.current.public"></span>{{ kb.current.public ? '已发布' : '草稿' }}
          </span>
          <button class="btn btn-ghost" @click="confirmPublicToggle">
            <Icon :name="iconOf(kb.current.public)" :size="14" />
            {{ kb.current.public ? '转为私密' : '发布到博客' }}
          </button>
          <button class="btn btn-primary" :disabled="publishBusy || kb.saving" @click="confirmPublishCompile" title="公开到博客并编译进 LLMwiki">
            <Icon name="kb" :size="14" />{{ publishBusy ? '编译中…' : '发布并编译' }}
          </button>
          <button class="btn btn-ghost" :disabled="kb.saving || !kb.dirty" @click="kb.save()">
            <Icon name="check" :size="14" />{{ kb.saving ? '保存中…' : '保存' }}
          </button>
        </div>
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
          <div class="reader-top">
            <div class="reader-ic" :style="{ background: 'linear-gradient(135deg,var(--brand),color-mix(in srgb, var(--brand) 70%, var(--brand-2)))' }">
              <Icon :name="iconOf(kb.current.public)" :size="20" />
            </div>
            <div style="flex:1;min-width:0">
              <div class="reader-ttl">{{ kb.current.title || '未命名' }}</div>
              <div class="reader-met">{{ kb.current.category || '未分类' }} · {{ wc }} 字 · {{ rm }} 分钟</div>
            </div>
            <span class="pill" :class="kb.current.public ? 'pill-green' : 'pill-gray'">
              {{ kb.current.public ? '公开' : '私密' }}
            </span>
            <button class="icon-btn" title="编辑" @click="kb.setEditing(true)"><Icon name="pencil" :size="16" /></button>
            <button class="icon-btn del" title="删除记录" @click="confirmDeleteCurrent"><Icon name="close" :size="16" /></button>
          </div>
          <div class="reader-pages"><div class="md-doc" v-html="rendered"></div></div>
        </div>
      </template>
      <div v-else class="kb-view-empty">
        <div class="empty"><div class="big">📄</div>从左侧选择或新建一篇文档</div>
      </div>
    </div>

    <!-- 收集：不是我写的 -->
    <div v-else-if="g === 'other'" class="kb-view" @dragover.prevent @drop="onDropUpload">
      <div class="reader-top">
        <div class="reader-ic" style="background:linear-gradient(135deg,var(--brand-2),color-mix(in srgb, var(--brand-2) 68%, var(--brand-3)))"><Icon name="folder" :size="20" /></div>
        <div style="flex:1;min-width:0">
          <div class="reader-ttl">收集 · 不是我写的</div>
          <div class="reader-met">外部来源统一入口：Word / PDF / PPT / Excel / 网页</div>
        </div>
        <button class="btn btn-ghost" :disabled="!!collectBusy || uploadBusy" @click="toggleWebInput" title="收藏网页链接（web 类型）">
          <Icon name="link" :size="14" />收藏 URL
        </button>
        <button class="btn btn-ghost" :disabled="!!collectBusy || uploadBusy" @click="onPickUpload" title="支持多选与拖拽">
          <Icon name="plus" :size="14" />{{ uploadBusy || collectBusy === 'upload' ? '上传中…' : '上传' }}
        </button>
        <input ref="uploadInput" type="file" multiple style="display:none" @change="onUploadChange" />
      </div>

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

      <div v-if="selCollect" class="cf-detail">
        <div class="cf-detail-head">
          <span class="cf-ic" :style="{ background: fmtDot[selCollect.format] || '#5A5C6E' }">{{ selCollect.format.slice(0, 3).toUpperCase() }}</span>
          <div style="flex:1;min-width:0">
            <div class="cf-nm">{{ selCollect.name }}</div>
            <div class="cf-mt">{{ selCollect.path }} · {{ selCollect.size > 0 ? Math.max(1, Math.round(selCollect.size / 1024)) + ' KB' : '' }}</div>
          </div>
          <button class="icon-btn" @click="kb.selectCollect(null)"><Icon name="close" :size="14" /></button>
        </div>
        <div class="cf-detail-ops">
          <template v-if="selCollect.format === 'web'">
            <button class="btn btn-primary" @click="openWebLink(selCollect)">
              <Icon name="link" :size="14" />打开链接
            </button>
          </template>
          <template v-else>
            <button class="btn btn-ghost" :disabled="!!collectBusy" @click="importToKb">
              <Icon name="note" :size="14" />{{ collectBusy === 'kb' ? '转存中…' : '转存为记录' }}
            </button>
            <button class="btn btn-primary" :disabled="!!collectBusy" @click="importToWiki">
              <Icon name="kb" :size="14" />{{ collectBusy === 'wiki' ? '摄入中…' : '摄入 LLMwiki' }}
            </button>
          </template>
        </div>
      </div>

      <!-- 选中文件的内容预览（真实文本渲染；二进制格式给提示） -->
      <div v-if="selCollect" class="cf-preview">
        <div class="cf-pv-head">预览 · {{ selCollect.name }}
          <span v-if="collectPreviewBusy" class="cf-pv-busy">加载中…</span>
        </div>
        <div v-if="collectPreview && collectPreview.preview" class="cf-pv-body">
          <div v-if="collectPreview.format === 'html' || collectPreview.format === 'htm'" class="md-doc"
              v-html="DOMPurify.sanitize(collectPreview.text, { USE_PROFILES: { html: true }, FORBID_TAGS: ['style','script','iframe','form','input','button'], FORBID_ATTR: ['style','onerror','onload','onclick','srcdoc'] })"></div>
          <div v-else class="md-doc" v-html="renderMarkdown(collectPreview.text || '')"></div>
        </div>
        <div v-else-if="collectPreview && !collectPreview.preview" class="cf-pv-na">
          <div class="big">📎</div>
          <b>.{{ (collectPreview.format || selCollect.format).toUpperCase() }}</b> 为二进制 / 富文本格式，暂不支持在线预览，
          <br />可「转存为记录」或「摄入 LLMwiki」后在知识库中查看内容。
        </div>
        <div v-else-if="!collectPreviewBusy" class="cf-pv-na">
          <div class="big">📄</div>文件为空或无法读取。
        </div>
      </div>

      <div class="collect-grid">
        <div v-for="c in kb.collects" :key="c.path" class="cfile"
          :class="{ active: selCollect?.path === c.path, ingesting: ingesting.has(c.path) }"
          :title="ingesting.has(c.path) ? '正在摄入 LLMwiki…' : ''" @click="kb.selectCollect(c)">
          <span class="cf-ic" :style="{ background: fmtDot[c.format] || '#5A5C6E' }">{{ c.format.slice(0, 3).toUpperCase() }}</span>
          <div class="cf-bd">
            <div class="cf-nm">{{ c.name }}</div>
            <div class="cf-mt">{{ c.format.toUpperCase() }} · {{ c.size > 0 ? Math.max(1, Math.round(c.size / 1024)) + ' KB' : '本地文件' }}</div>
            <DualTrack v-if="!ingesting.has(c.path)" :indexed="!!c.in_wiki" :compiled="!!c.compiled" />
            <span v-else class="cf-ing"><span class="spin"></span>摄入中 · 解析/分块/向量化</span>
          </div>
          <span class="cf-go"><Icon name="arrow-r" :size="14" /></span>
        </div>
      </div>
    </div>

    <!-- LLMwiki：词条列表在左栏，中栏为阅读区（全宽），展示真实整理正文 -->
    <div v-else-if="g === 'wiki'" class="kb-view">
      <div class="wiki">
        <div class="wiki-top">
          <div style="display:flex;align-items:center;gap:10px">
            <span class="reader-ic" style="width:34px;height:34px;background:linear-gradient(135deg,var(--brand-3),color-mix(in srgb, var(--brand-3) 70%, var(--brand-2)))"><Icon name="kb" :size="17" /></span>
            <b style="font-size:14px">LLMwiki</b>
          </div>
          <div class="wiki-stats">
            <div class="ws"><div class="n">{{ kb.wikiDocs.length }}</div><div class="l">文档</div></div>
            <div class="ws"><div class="n">{{ chunkTotal }}</div><div class="l">分块</div></div>
          </div>
          <div style="flex:1"></div>
          <button class="btn btn-primary" style="padding:6px 14px;flex:none" :disabled="!!wikiBusy" @click="wikiUploadInput?.click()">
            <Icon name="plus" :size="13" />{{ wikiBusy === 'import' ? '导入中…' : '导入' }}
          </button>
          <input ref="wikiUploadInput" type="file" style="display:none" @change="onWikiUpload" />
        </div>
        <div class="wiki-sub">
          <button class="wiki-sub-btn" :class="{ active: !mapTab }" @click="mapTab = false">
            <Icon name="note" :size="12" />阅读
          </button>
          <button v-if="graphReady" class="wiki-sub-btn" :class="{ active: mapTab }" @click="mapTab = true">
            <Icon name="kb" :size="12" />知识地图
            <span v-if="mapData" class="ws-map">{{ mapData.nodes.length }} 节点</span>
          </button>
        </div>
        <div class="wiki-read">
          <template v-if="mapTab && mapData">
            <div class="kmap-wrap">
              <KnowledgeMap :graph="mapData" />
              <button class="btn btn-ghost kmap-rebuild" :disabled="mapBusy" @click="refreshGraph">
                <Icon name="undo" :size="13" />{{ mapBusy ? '重建中…' : '重建图谱' }}
              </button>
            </div>
          </template>
          <template v-else>
          <div v-if="selWiki" class="wr-head">
            <div style="flex:1;min-width:0">
              <div class="t">{{ selWiki.wiki_title || selWiki.name }}</div>
              <div class="s">{{ selWiki.format.toUpperCase() }} · {{ selWiki.chunk_count }} 个分块 · 来源 {{ selWiki.name }}</div>
            </div>
            <span class="pill" :class="selWiki.status === 'ready' ? 'pill-green' : 'pill-gray'">{{ statusLabel(selWiki.status) }}</span>
            <DualTrack :status="selWiki.status" :compiled="selWiki.compiled" />
            <button v-if="selWiki.status === 'ready'" class="icon-btn" :class="{ on: detailOpen }" title="详情"
              @click="toggleDetail"><Icon :name="detailOpen ? 'close' : 'doc'" :size="15" /></button>
            <button class="icon-btn" title="重新摄入" :disabled="!!wikiBusy" @click="reingestNow"><Icon name="undo" :size="15" /></button>
            <button class="icon-btn" title="删除词条" :disabled="!!wikiBusy" @click="removeWikiNow"><Icon name="close" :size="15" /></button>
          </div>
          <div v-else class="wr-head"><div class="t">词条阅读</div><div class="s">从左侧词条列表选择一篇，这里会展示整理后的正文内容</div></div>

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
          <div v-else class="kb-view-empty">
            <div class="empty"><div class="big">🧩</div>选择词条以阅读整理结果</div>
          </div>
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
  border:1px solid var(--line);background:var(--paper);color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;transition:all var(--dur-fast)}
.mdhelp-btn:hover{color:var(--brand);border-color:var(--brand)}
.mdhelp-btn.on{color:#fff;border-color:transparent;background:var(--brand)}
.mdhelp-btn svg{width:12px;height:12px}
/* 文章封面控件：无封面=图标按钮，有封面=缩略图 + 移除 */
.cover-box{flex:none;position:relative;display:inline-flex;align-items:center}
.cover-btn{flex:none;height:24px;padding:0 9px;display:inline-flex;align-items:center;gap:4px;border-radius:8px;
  border:1px solid var(--line);background:var(--paper);color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;transition:all var(--dur-fast)}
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
  border-radius:16px;background:var(--paper);box-shadow:0 26px 70px -18px rgba(20,22,40,.5);overflow:hidden}
.mdh-head{flex:none;display:flex;align-items:center;justify-content:space-between;padding:12px 16px;font-size:13px;
  color:var(--ink);border-bottom:1px solid var(--line)}
.mdh-head b{display:inline-flex;align-items:center;gap:6px}
.mdh-head svg{width:13px;height:13px;color:var(--brand)}
.mdh-grid{flex:1;min-height:0;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:8px;padding:12px 14px}
.mdh-item{display:flex;flex-direction:column;gap:5px;padding:9px 10px;border:1px solid var(--line);border-radius:10px;
  background:var(--paper);cursor:pointer;transition:border-color var(--dur-fast),transform var(--dur-fast)}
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
.reader-top .icon-btn.del{opacity:.6}
.reader-top .icon-btn.del:hover:not(:disabled){opacity:1;color:#FF375F;background:rgba(255,55,95,.1)}
.collect-grid{flex:1;min-height:0;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;padding:16px;align-content:start}
.cfile{display:flex;align-items:center;gap:9px;padding:11px 12px;background:var(--paper);border:1px solid var(--line);border-radius:12px;box-shadow:var(--sh-card);cursor:pointer;transition:transform var(--dur-fast),box-shadow var(--dur-fast)}
.cfile:hover{transform:translateY(-2px)}
.cf-ic{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;color:#fff;font-size:8px;font-weight:800;flex-shrink:0}
.cf-bd{flex:1;min-width:0}
.cf-nm{font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cf-mt{font-size:10px;color:var(--ink-3);margin-top:2px}
.cf-go{color:var(--ink-3);display:grid;place-items:center}
.cf-go svg{width:14px;height:14px}
.cfile.active{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.14)}
.cfile.ingesting{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.14);opacity:.92}
.cf-ing{display:inline-flex;align-items:center;gap:5px;font-size:10px;font-weight:700;color:var(--brand);margin-top:3px}
.cf-ing .spin{width:10px;height:10px;border:2px solid rgba(94,92,230,.25);border-top-color:var(--brand);border-radius:50%;animation:spin .7s linear infinite}
.cf-detail{flex-shrink:0;border-bottom:1px solid var(--line);background:var(--paper);padding:14px 16px;display:flex;flex-direction:column;gap:12px}
.cf-detail-head{display:flex;align-items:center;gap:10px}
.cf-detail-ops{display:flex;gap:8px}
/* URL 收藏输入 */
.web-input{flex-shrink:0;border-bottom:1px solid var(--line);background:var(--paper);padding:12px 16px;display:flex;flex-direction:column;gap:9px}
.web-head{display:flex;align-items:center;justify-content:space-between}
.web-t{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;color:var(--ink)}
.web-row{display:flex;gap:8px;align-items:center}
.web-url{flex:1.4;min-width:0}
.web-row .ed-mini{flex:none}
.web-hint{font-size:11px;color:var(--ink-3)}
/* 收集内容预览 */
.cf-preview{flex-shrink:0;max-height:40vh;display:flex;flex-direction:column;border-bottom:1px solid var(--line);background:var(--paper)}
.cf-pv-head{display:flex;align-items:center;gap:8px;padding:9px 16px;font-size:11px;font-weight:700;color:var(--ink-2);border-bottom:1px solid var(--line)}
.cf-pv-busy{font-size:10px;color:var(--ink-3);font-weight:500}
.cf-pv-body{flex:1;min-height:0;overflow-y:auto;padding:16px 22px 22px}
.cf-pv-body .md-doc{max-width:none;width:100%}
.cf-pv-na{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;padding:24px 18px;text-align:center;font-size:12px;color:var(--ink-2);line-height:1.7}
.cf-pv-na .big{font-size:28px}
.cf-pv-na b{color:var(--brand)}
.wr-head .icon-btn{opacity:.7}
.wr-head .icon-btn:hover:not(:disabled){opacity:1;color:var(--brand)}
.wr-head .icon-btn[title="删除词条"]:hover:not(:disabled){color:#FF375F}
.wfic{width:26px;height:26px;border-radius:7px;display:grid;place-items:center;color:#fff;font-size:8px;font-weight:800;flex-shrink:0;margin-right:4px}
/* 词条区子导航：阅读 · 知识地图 */
.wiki-sub{flex:none;display:flex;gap:4px;align-items:center;padding:8px 16px 0}
.wiki-sub-btn{display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:99px;font-size:12px;font-weight:600;color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.wiki-sub-btn:hover{background:rgba(30,32,50,.06);color:var(--ink)}
.wiki-sub-btn.active{background:var(--brand);color:#fff}
.wiki-sub-btn svg{width:12px;height:12px}
.ws-map{font-size:10px;opacity:.85;font-weight:600}
.kmap-wrap{flex:1;min-height:0;position:relative;padding:14px 20px 4px}
.kmap-rebuild{position:absolute;right:20px;top:16px;z-index:3}
.wr-det-foot{margin:4px 16px 0;padding:9px 12px;border-top:1px dashed var(--line);font-size:11px;color:var(--ink-3);display:flex;align-items:center;gap:6px}
.wr-det-foot svg{width:11px;height:11px}
</style>
