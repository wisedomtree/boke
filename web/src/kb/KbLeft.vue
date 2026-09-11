<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useKbStore, type KbFolder } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { kbApi } from '@/api/kb'
import { collectApi } from '@/api/collect'
import { wikiApi } from '@/api/llmwiki'
import type { CollectFile, DocListItem, WikiDoc } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import SettingsNav from '@/components/Ui/SettingsNav.vue'
import DualTrack from '@/components/Ui/DualTrack.vue'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'

const kb = useKbStore()
const ui = useUiStore()

onMounted(() => {
  kb.loadDocs()
  kb.loadFolders()
  document.addEventListener('click', closeCtx)
  window.addEventListener('scroll', closeCtx, true)
  window.addEventListener('blur', closeCtx)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', closeCtx)
  window.removeEventListener('scroll', closeCtx, true)
  window.removeEventListener('blur', closeCtx)
})

const g = computed(() => kb.group)

// ---- 记录：上下两分区（已发布绿点 / 未发布草稿）----
const pubDocs = computed(() => kb.docs.filter((d) => d.public))
const privDocs = computed(() => kb.docs.filter((d) => !d.public))
// 文件夹全局共享：出现在包含对应状态文档的分区；空文件夹归入「未发布」
function groupByFolder(docs: DocListItem[]) {
  const byId: Record<string, DocListItem[]> = {}
  const no: DocListItem[] = []
  for (const d of docs) {
    if (d.folder && kb.folders.some((f) => f.id === d.folder)) {
      (byId[d.folder] = byId[d.folder] || []).push(d)
    } else {
      no.push(d)
    }
  }
  return { byId, no }
}
const pubTree = computed(() => groupByFolder(pubDocs.value))
const privTree = computed(() => groupByFolder(privDocs.value))
const emptyFolders = computed(() => kb.folders.filter((f) => !kb.docs.some((d) => d.folder === f.id)))
const pubFolders = computed(() => kb.folders.filter((f) => (pubTree.value.byId[f.id] || []).length > 0))
const privFolders = computed(() =>
  kb.folders.filter((f) => ((privTree.value.byId[f.id] || []).length > 0) || emptyFolders.value.includes(f)))

// ---- 文件夹：创建（上下分区都可建）/ 拖拽 / 颜色 / 删除 ----
const FOLDER_COLORS = ['#5E5CE6', '#0A84FF', '#30D158', '#FF9F0A', '#FF375F', '#64D2FF']
const folderName = ref('')
const addingPub = ref(false)
const addingPriv = ref(false)
// 分区「＋」菜单：新建文件 / 新建文件夹
const menuZone = ref<'pub' | 'priv' | ''>('')
function toggleMenu(zone: 'pub' | 'priv') { menuZone.value = menuZone.value === zone ? '' : zone }
function menuFolder(zone: 'pub' | 'priv') {
  if (zone === 'pub') { addingPub.value = true; addingPriv.value = false }
  else { addingPriv.value = true; addingPub.value = false }
  menuZone.value = ''
}
function menuDoc() {
  menuZone.value = ''
  kb.createDraft()
}
function addFolderNow() {
  const n = folderName.value.trim()
  kb.createFolder(n || '新建文件夹', FOLDER_COLORS[Math.floor(Math.random() * FOLDER_COLORS.length)])
  folderName.value = ''
  addingPub.value = false
  addingPriv.value = false
}
const dragDocId = ref('')
function onDragDoc(d: DocListItem, ev: DragEvent) {
  dragDocId.value = d.id
  if (ev.dataTransfer) { ev.dataTransfer.effectAllowed = 'move'; ev.dataTransfer.setData('text/plain', d.id) }
}
function onDropFolder(folderId: string) {
  const id = dragDocId.value
  if (id) { void kb.moveDocFolder(id, folderId); dragDocId.value = '' }
}
function cycleColor(f: KbFolder) {
  const i = FOLDER_COLORS.indexOf(f.color)
  kb.setFolderColor(f.id, FOLDER_COLORS[(i + 1) % FOLDER_COLORS.length])
}
// ---- N11：删除确认（文档 / 文件夹）----
const cnf = ref<{ t: string; m: string; danger?: boolean; busy?: boolean; run: () => Promise<void> } | null>(null)
async function runConfirm() {
  const c = cnf.value
  if (!c) return
  c.busy = true
  try { await c.run() }
  finally { cnf.value = null }
}
function confirmDeleteDoc(d: DocListItem) {
  cnf.value = {
    t: '删除记录',
    m: `删除「${d.title || '未命名'}」？此操作不可恢复，若已发布会同步从博客移除。`,
    danger: true,
    run: async () => { await kb.removeDoc(d.id); ui.toast('记录已删除') },
  }
}
function confirmDeleteFolder(f: KbFolder) {
  const n = (kb.docs.filter((x) => x.folder === f.id)).length
  cnf.value = {
    t: '删除文件夹',
    m: n ? `删除文件夹「${f.name}」？其中 ${n} 篇记录将移出该文件夹（不会删除内容）。`
        : `删除文件夹「${f.name}」？`,
    danger: true,
    run: async () => { await kb.removeFolder(f.id); ui.toast('文件夹已删除') },
  }
}

// ---- 文档右键菜单：打开文件所在位置 / 删除 ----
const ctx = ref<{ x: number; y: number; doc: DocListItem } | null>(null)
function openCtx(doc: DocListItem, ev: MouseEvent) {
  ev.preventDefault()
  ev.stopPropagation()
  const x = Math.min(ev.clientX, window.innerWidth - 190)
  const y = Math.min(ev.clientY, window.innerHeight - 96)
  ctx.value = { x, y, doc }
}
function closeCtx() { ctx.value = null }
async function ctxOpenFolder() {
  const d = ctx.value?.doc
  closeCtx()
  if (!d) return
  try {
    const r = await kbApi.openFolder(d.id)
    ui.toast(`已打开文件位置：${r.path}`)
  } catch {
    ui.toast('打开失败：文件可能已被移动或删除')
  }
}
function ctxDelete() {
  const d = ctx.value?.doc
  closeCtx()
  if (d) confirmDeleteDoc(d)
}

function pickDoc(d: DocListItem) {
  kb.setGroup('mine')
  kb.openDoc(d.id)
}
function pickWiki(name: string) {
  kb.setGroup('wiki')
  kb.selectWiki(name)
}
function pickCollect(c: CollectFile) {
  kb.setGroup('other')
  kb.selectCollect(c)
}

// ---- LLMwiki：kind 徽标 + 待编译确认（阶段 2 用户触发，减少 token 消耗）----
function kindMeta(k: string) {
  const map: Record<string, { t: string; c: string }> = {
    compiled: { t: '已编译', c: 'green' },
    pending_compile: { t: '待编译', c: 'orange' },
    raw_cut: { t: '直切', c: 'blue' },
    pending: { t: '待索引', c: 'gray' },
    indexing: { t: '索引中', c: 'blue' },
    failed: { t: '失败', c: 'red' },
  }
  return map[k] || { t: k, c: 'gray' }
}
const compileBusy = ref('')
const pendingCompileCount = computed(() => kb.wikiDocs.filter((w) => w.kind === 'pending_compile').length)
// 导入类型覆盖（G7）：auto 自动判定 / compile 强制编译轨 / raw_cut 强制直切
const wikiTrack = ref<'auto' | 'compile' | 'raw_cut'>('auto')
const trackOptions: { k: 'auto' | 'compile' | 'raw_cut'; t: string; d: string }[] = [
  { k: 'auto', t: '自动', d: '按类型判定：文字→编译轨，表格→直切' },
  { k: 'compile', t: '编译', d: '强制走编译轨（文字类将等待确认编译）' },
  { k: 'raw_cut', t: '直切', d: '强制直接切分，不编译' },
]
async function compileOne(w: WikiDoc) {
  compileBusy.value = w.id
  try {
    const r = await kb.compileWiki(w.id)
    ui.toast(r.status === 'compiled' ? `已编译「${r.wiki_title || w.wiki_title || w.name}」` : (r.error || '编译未完成'))
  } catch {
    ui.toast('编译失败（请检查 AI 设置中的 API Key）')
  }
  compileBusy.value = ''
}
async function compileAllPending() {
  const ids = kb.wikiDocs.filter((w) => w.kind === 'pending_compile').map((w) => w.id)
  if (!ids.length) return
  compileBusy.value = 'all'
  try {
    const r = await kb.compileWikiMany(ids)
    ui.toast(`批量编译完成：${r.compiled} 成功 / ${r.failed} 失败`)
  } catch {
    ui.toast('批量编译失败')
  }
  compileBusy.value = ''
}

// ---- 收藏：文件筛选与状态徽标 ----
const filteredCollects = computed(() => {
  if (kb.collectFilter === 'all') return kb.collects
  return kb.collects.filter((c) => c.format === kb.collectFilter)
})
const collectFmts = computed(() => {
  const set = new Set(kb.collects.map((c) => c.format))
  return ['all', ...Array.from(set).sort()]
})
function fmtBadge(fmt: string) {
  const map: Record<string, string> = { pdf: 'cp-pdf', doc: 'cp-doc', md: 'cp-doc', txt: 'cp-doc', ppt: 'cp-ppt', xls: 'cp-xls', web: 'cp-web' }
  return map[fmt] || 'cp-doc'
}
const fmtIco: Record<string, string> = { pdf: 'doc', md: 'doc', txt: 'note', doc: 'doc', ppt: 'chart', xls: 'note', web: 'link' }
// 格式图标统一为品牌色系（沿品牌紫→蓝→青铺开，随主题切换；深色底配白字）
const fmtBg: Record<string, string> = {
  pdf: 'var(--brand)',
  doc: 'var(--brand-2)',
  md: 'var(--brand-3)',
  txt: 'color-mix(in srgb, var(--brand-2) 55%, var(--ink-2))',
  ppt: 'color-mix(in srgb, var(--brand) 70%, var(--brand-2))',
  xls: 'color-mix(in srgb, var(--brand-3) 55%, var(--brand-2))',
  web: 'var(--teal)',
}
function fmtBgColor(fmt: string) { return fmtBg[fmt] || 'var(--brand-2)' }

// ---- 底部按钮按分组切换：记录=新建 / 收集=上传 / LLMwiki=导入 ----
const collectFileInput = ref<HTMLInputElement | null>(null)
const wikiFileInput = ref<HTMLInputElement | null>(null)
const collectBusy = ref(false)
const wikiBusy = ref(false)
const ingestingSet = computed(() => new Set(kb.collectIngesting))
async function onCollectUpload(ev: Event) {
  const el = ev.target as HTMLInputElement
  const files = Array.from(el.files || [])
  el.value = ''
  if (!files.length) return
  collectBusy.value = true
  try {
    const r = await kb.uploadCollectFiles(files)
    ui.toast(r.fail.length
      ? `上传 ${r.ok.length} 成功 / ${r.fail.length} 失败（${r.fail[0]}）`
      : `已上传 ${r.ok.length} 个文件到收集`)
  } catch {
    ui.toast('上传失败')
  }
  collectBusy.value = false
}
async function onWikiIngest(ev: Event) {
  const el = ev.target as HTMLInputElement
  const f = el.files?.[0]
  if (!f) return
  wikiBusy.value = true
  try {
    const r = await wikiApi.ingest(f, wikiTrack.value)
    await kb.loadWiki()
    const n = (r && (r as { accepted?: number }).accepted) || 0
    ui.toast(n > 0 ? `已导入 LLMwiki：${n} 个文件` : '没有可导入的文件（支持 md/txt/pdf）')
  } catch {
    ui.toast('导入失败')
  }
  wikiBusy.value = false
  el.value = ''
}
</script>

<template>
  <div class="k-left-inner" style="height:100%;display:flex;flex-direction:column;min-height:0">
    <!-- 记录 / 收集 / LLMwiki -->
    <div class="k-nav">
      <button class="k-nav-btn" :class="{ active: g === 'mine' }" data-g="mine" @click="kb.setGroup('mine')">
        <Icon name="note" :size="14" />记录
      </button>
      <button class="k-nav-btn" :class="{ active: g === 'other' }" data-g="other" @click="kb.setGroup('other')">
        <Icon name="folder" :size="14" />收集
      </button>
      <button class="k-nav-btn" :class="{ active: g === 'wiki' }" data-g="wiki" @click="kb.setGroup('wiki')">
        <Icon name="kb" :size="14" />LLMwiki
      </button>
    </div>

    <div class="kbar-scroll">
      <!-- 设置：分类导航（复用知识库左栏） -->
      <div class="g-panel" :class="{ active: g === 'settings' }">
        <SettingsNav />
      </div>

      <!-- 记录：上方已发布（绿点） / 下方未发布，文件夹上下均可创建，文档右键可打开位置/删除 -->
      <div class="g-panel" :class="{ active: g === 'mine' }">
        <!-- ===== 已发布 ===== -->
        <div class="sec-lab">
          <span class="ic pub"><Icon name="eye" :size="9" /></span>已发布
          <span class="cnt">{{ pubDocs.length }}</span>
          <span class="sec-plus">
            <button class="icon-btn" style="width:20px;height:20px" title="新建" @click="toggleMenu('pub')">
              <Icon :name="menuZone === 'pub' ? 'close' : 'plus'" :size="12" />
            </button>
            <span v-if="menuZone === 'pub'" class="plus-menu">
              <button @click="menuDoc"><Icon name="note" :size="12" />新建文档</button>
              <button @click="menuFolder('pub')"><Icon name="folder" :size="12" />新建文件夹</button>
            </span>
          </span>
        </div>
        <div v-if="addingPub" class="fdir-add">
          <input v-model="folderName" class="ed-mini" placeholder="文件夹名称" @keydown.enter="addFolderNow" />
          <button class="btn btn-primary" style="padding:4px 10px;font-size:11px" @click="addFolderNow">创建</button>
        </div>

        <div v-for="f in pubFolders" :key="f.id" class="fdir" :style="{ '--fcolor': f.color }"
          @dragover.prevent @drop="onDropFolder(f.id)">
          <div class="fdir-head">
            <span class="fdir-dot" :title="'点击切换颜色'" @click="cycleColor(f)"></span>
            <span class="fdir-name">{{ f.name }}</span>
            <span class="fdir-cnt">{{ (pubTree.byId[f.id] || []).length }}</span>
            <button class="icon-btn" style="width:20px;height:20px" title="删除文件夹" @click="confirmDeleteFolder(f)">
              <Icon name="close" :size="11" />
            </button>
          </div>
          <div v-for="d in pubTree.byId[f.id] || []" :key="d.id" class="tree-item fdoc" :class="{ active: kb.selectedId === d.id }"
            draggable="true" @dragstart="onDragDoc(d, $event)" @click="pickDoc(d)" @contextmenu="openCtx(d, $event)">
            <span class="pub-dot"></span>
            <Icon name="doc" :size="13" />
            <span class="fname">{{ d.title || '未命名' }}</span>
            
          </div>
        </div>

        <div class="fdir no" @dragover.prevent @drop="onDropFolder('')">
          <div v-for="d in pubTree.no" :key="d.id" class="tree-item fdoc" :class="{ active: kb.selectedId === d.id }"
            draggable="true" @dragstart="onDragDoc(d, $event)" @click="pickDoc(d)" @contextmenu="openCtx(d, $event)">
            <span class="pub-dot"></span>
            <Icon name="doc" :size="13" />
            <span class="fname">{{ d.title || '未命名' }}</span>
            
          </div>
        </div>

        <div class="sec-split"></div>

        <!-- ===== 未发布 ===== -->
        <div class="sec-lab">
          <span class="ic priv"><Icon name="pencil" :size="9" /></span>未发布
          <span class="cnt">{{ privDocs.length }}</span>
          <span class="sec-plus">
            <button class="icon-btn" style="width:20px;height:20px" title="新建" @click="toggleMenu('priv')">
              <Icon :name="menuZone === 'priv' ? 'close' : 'plus'" :size="12" />
            </button>
            <span v-if="menuZone === 'priv'" class="plus-menu">
              <button @click="menuDoc"><Icon name="note" :size="12" />新建文档</button>
              <button @click="menuFolder('priv')"><Icon name="folder" :size="12" />新建文件夹</button>
            </span>
          </span>
        </div>
        <div v-if="addingPriv" class="fdir-add">
          <input v-model="folderName" class="ed-mini" placeholder="文件夹名称" @keydown.enter="addFolderNow" />
          <button class="btn btn-primary" style="padding:4px 10px;font-size:11px" @click="addFolderNow">创建</button>
        </div>

        <div v-for="f in privFolders" :key="f.id" class="fdir" :style="{ '--fcolor': f.color }"
          @dragover.prevent @drop="onDropFolder(f.id)">
          <div class="fdir-head">
            <span class="fdir-dot" :title="'点击切换颜色'" @click="cycleColor(f)"></span>
            <span class="fdir-name">{{ f.name }}</span>
            <span class="fdir-cnt">{{ (privTree.byId[f.id] || []).length }}</span>
            <button class="icon-btn" style="width:20px;height:20px" title="删除文件夹" @click="confirmDeleteFolder(f)">
              <Icon name="close" :size="11" />
            </button>
          </div>
          <div v-for="d in privTree.byId[f.id] || []" :key="d.id" class="tree-item fdoc" :class="{ active: kb.selectedId === d.id }"
            draggable="true" @dragstart="onDragDoc(d, $event)" @click="pickDoc(d)" @contextmenu="openCtx(d, $event)">
            <span class="priv-dot"></span>
            <Icon name="doc" :size="13" />
            <span class="fname">{{ d.title || '未命名' }}</span>
            
          </div>
        </div>

        <div class="fdir no" @dragover.prevent @drop="onDropFolder('')">
          <div v-for="d in privTree.no" :key="d.id" class="tree-item fdoc" :class="{ active: kb.selectedId === d.id }"
            draggable="true" @dragstart="onDragDoc(d, $event)" @click="pickDoc(d)" @contextmenu="openCtx(d, $event)">
            <Icon name="doc" :size="13" />
            <span class="fname">{{ d.title || '未命名' }}</span>
            
          </div>
        </div>

        <div v-if="kb.docs.length === 0" class="empty" style="padding:18px 8px">
          <div class="big">✎</div>
          暂无记录，点左下「新建」开始
        </div>
      </div>

      <!-- 收集：不是我写的 -->
      <div class="g-panel" :class="{ active: g === 'other' }">
        <div class="sec-lab"><span class="ic pub"><Icon name="folder" :size="9" /></span>收藏 <span class="cnt">{{ filteredCollects.length }}</span></div>
        <div class="ft-filter">
          <span v-for="f in collectFmts" :key="f" class="ft-chip" :class="{ active: kb.collectFilter === f }"
            @click="kb.setCollectFilter(f)">{{ f === 'all' ? '全部' : f.toUpperCase() }}</span>
        </div>
        <div v-for="c in filteredCollects" :key="c.path" class="tree-item" @click="pickCollect(c)">
          <Icon :name="fmtIco[c.format] as 'doc'" :size="14" />
          <span class="fname">{{ c.name }}</span>
          <DualTrack :indexed="!!c.in_wiki" :compiled="!!c.compiled" variant="dot" />
          <span class="cp" :class="fmtBadge(c.format)">{{ c.format.toUpperCase() }}</span>
        </div>
        <div v-if="kb.collectsLoading" class="empty" style="padding:18px 8px">
          <div class="spin"></div>
        </div>
        <div v-else-if="kb.collects.length === 0" class="empty" style="padding:18px 8px">
          <div class="big">📥</div>
          暂无收藏 · 点左下「上传」导入本地文件
        </div>
      </div>

      <!-- LLMwiki：词条列表（kind 徽标 + 待编译确认 + 导入类型覆盖） -->
      <div class="g-panel" :class="{ active: g === 'wiki' }">
        <div class="sec-lab">
          <span class="ic pub"><Icon name="kb" :size="9" /></span>词条 <span class="cnt">{{ kb.wikiDocs.length }}</span>
          <span class="sec-plus" v-if="pendingCompileCount">
            <button class="k-compile-all" :disabled="compileBusy === 'all'" title="逐个确认编译全部待编译词条（消耗少量 token）"
              @click="compileAllPending">
              <Icon :name="compileBusy === 'all' ? 'undo' : 'kb'" :size="11" />
              {{ compileBusy === 'all' ? '编译中' : '全部编译' }}
            </button>
          </span>
        </div>
        <div class="ft-filter" style="margin:0 4px 8px">
          <span v-for="o in trackOptions" :key="o.k" class="ft-chip" :class="{ active: wikiTrack === o.k }"
            :title="o.d" @click="wikiTrack = o.k">{{ o.t }}</span>
        </div>
        <div v-for="w in kb.wikiDocs" :key="w.name" class="tree-item" :class="{ active: kb.wikiSel === w.name }" @click="pickWiki(w.name)">
          <span class="wfic" :style="{ background: fmtBgColor(w.format) }">{{ w.format.toUpperCase().slice(0, 3) }}</span>
          <span class="fname">{{ w.wiki_title || w.name }}</span>
          <i class="kdot" :class="kindMeta(w.kind).c" :title="kindMeta(w.kind).t"></i>
          <button v-if="w.kind === 'pending_compile'" class="k-compile" :disabled="compileBusy === w.id"
            title="确认 LLM 编译为结构化词条（消耗少量 token）" @click.stop="compileOne(w)">
            <Icon :name="compileBusy === w.id ? 'undo' : 'kb'" :size="11" />
            {{ compileBusy === w.id ? '编译中' : '编译' }}
          </button>
          <span class="fcount">{{ w.chunk_count }}</span>
        </div>
        <div v-if="kb.wikiDocs.length === 0" class="empty" style="padding:18px 8px">
          <div class="big">🧠</div>
          LLMwiki 空 · 点左下「导入」摄入文档
        </div>
      </div>
    </div>

    <div class="k-foot">
      <template v-if="g === 'settings'">
        <button class="btn btn-primary" style="flex:1;justify-content:center" @click="kb.closeSettings()">
          <Icon name="check" :size="15" />完成设置
        </button>
      </template>
      <template v-else-if="g === 'mine'">
        <button class="btn btn-primary" style="flex:1;justify-content:center" @click="kb.createDraft">
          <Icon name="plus" :size="15" />新建文档
        </button>
      </template>
      <template v-else-if="g === 'other'">
        <button class="btn btn-primary" style="flex:1;justify-content:center" :disabled="collectBusy" @click="collectFileInput?.click()">
          <Icon name="plus" :size="15" />{{ collectBusy ? '上传中…' : '上传' }}
        </button>
        <input ref="collectFileInput" type="file" multiple style="display:none" @change="onCollectUpload" />
      </template>
      <template v-else>
        <button class="btn btn-primary" style="flex:1;justify-content:center" :disabled="wikiBusy" @click="wikiFileInput?.click()">
          <Icon name="plus" :size="15" />{{ wikiBusy ? '导入中…' : '导入' }}
        </button>
        <input ref="wikiFileInput" type="file" style="display:none" @change="onWikiIngest" />
      </template>
    </div>

    <!-- 右键菜单（Teleport 到 body，避免玻璃容器裁剪） -->
    <Teleport to="body">
      <div v-if="ctx" class="ctx-menu" :style="{ left: ctx.x + 'px', top: ctx.y + 'px' }" @click.stop>
        <button class="ctx-item" @click="ctxOpenFolder"><Icon name="folder" :size="13" />打开文件所在位置</button>
        <button class="ctx-item danger" @click="ctxDelete"><Icon name="close" :size="13" />删除</button>
      </div>
    </Teleport>

    <ConfirmDialog v-if="cnf" :title="cnf.t" :message="cnf.m" :danger="cnf.danger" :busy="cnf.busy"
      confirm-text="确认" @confirm="runConfirm()" @cancel="cnf = null" />
  </div>
</template>

<style scoped>
.wfic{width:26px;height:26px;border-radius:7px;display:grid;place-items:center;color:#fff;font-size:8px;font-weight:800;flex-shrink:0;margin-right:4px}
/* 分区 */
.sec-split{height:1px;background:var(--line);margin:12px 4px 2px}
.pub-dot{width:7px;height:7px;border-radius:50%;background:var(--mint);flex-shrink:0;box-shadow:0 0 0 2px rgba(48,209,88,.18)}
.priv-dot{width:7px;height:7px;border-radius:50%;background:rgba(30,32,50,.16);flex-shrink:0}
/* 文件夹 */
.fdir{margin-bottom:4px;border:1px dashed transparent;border-radius:10px;padding:2px 4px;transition:all var(--dur-fast)}
.fdir:hover{border-color:rgba(30,32,50,.1)}
.fdir[style]:hover{border-color:color-mix(in srgb,var(--fcolor,#5E5CE6) 45%,transparent)}
.fdir-head{display:flex;align-items:center;gap:6px;padding:6px 4px;font-size:12px;font-weight:700;color:var(--ink-2);cursor:default}
.fdir-dot{width:9px;height:9px;border-radius:3px;background:var(--fcolor,#9A9BB0);flex-shrink:0;cursor:pointer;transition:transform var(--dur-fast)}
.fdir-dot:hover{transform:scale(1.25)}
.fdir-name{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fdir-cnt{font-size:10px;color:var(--ink-3);font-weight:600}
.fdir .icon-btn{opacity:0;transition:opacity var(--dur-fast)}
.fdir:hover .icon-btn{opacity:1}
.fdir-add{display:flex;gap:6px;align-items:center;padding:4px 2px 8px}
.fdir-add .ed-mini{flex:1;min-width:0}
.fdoc{padding:5px 6px 5px 18px;border-radius:7px;font-size:12px;cursor:pointer;display:flex;align-items:center;gap:6px;position:relative;border-left:2px solid transparent}
.fdoc:hover{background:rgba(30,32,50,.05)}
.fdoc.active{border-left-color:var(--fcolor,var(--brand));background:rgba(94,92,230,.08);color:var(--brand)}
.fdoc .t-del{opacity:0;width:18px;height:18px;flex-shrink:0}
.fdoc:hover .t-del{opacity:1}
.fdoc .t-del:hover{color:#FF375F}
/* 右键菜单 */
.ctx-menu{position:fixed;z-index:9999;min-width:176px;padding:5px;border-radius:11px;background:var(--paper);border:1px solid var(--line);box-shadow:0 18px 44px -12px rgba(20,22,40,.38);display:flex;flex-direction:column;gap:2px}
.ctx-item{display:flex;align-items:center;gap:8px;padding:7px 10px;border-radius:7px;font-size:12px;font-weight:600;color:var(--ink);cursor:pointer;text-align:left;width:100%}
.ctx-item:hover{background:rgba(30,32,50,.06)}
.ctx-item.danger{color:#FF375F}
.ctx-item.danger:hover{background:rgba(255,55,95,.09)}
/* 分区「＋」下拉菜单 */
.sec-plus{position:relative;display:inline-flex}
.plus-menu{position:absolute;top:20px;right:0;z-index:20;min-width:124px;padding:4px;border-radius:10px;background:var(--paper);border:1px solid var(--line);box-shadow:0 14px 34px -10px rgba(20,22,40,.32);display:flex;flex-direction:column;gap:2px}
.plus-menu button{display:flex;align-items:center;gap:7px;padding:7px 10px;border-radius:7px;font-size:12px;font-weight:600;color:var(--ink);cursor:pointer;text-align:left}
.plus-menu button:hover{background:rgba(94,92,230,.09);color:var(--brand)}
.plus-menu svg{width:12px;height:12px}
</style>
