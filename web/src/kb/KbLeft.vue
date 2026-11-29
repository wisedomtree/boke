<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { DOMAIN_NONE, REC_ALL, useKbStore, type KbFolder } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { wikiApi } from '@/api/llmwiki'
import type { DomainCandidate } from '@/api/domains'
import type { FolderNode } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import SettingsNav from '@/components/Ui/SettingsNav.vue'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'

const kb = useKbStore()
const ui = useUiStore()

onMounted(() => {
  kb.loadDocs()
  kb.loadFolders()
  kb.loadNotes()
  kb.loadDomains()
})

const g = computed(() => kb.group)

// ---- 记录：已发布 / 未发布 两区（每区标题行＝总览大文件夹）+ 固定未归类 ----
// 第59轮（用户诉求）：左侧必须保留「已发布 / 未发布」两个状态入口。现在它们各自是一个分区：
// 分区标题行点击 = 跨文件夹聚合该发布态（REC_ALL），标题下是该区的文件夹（计数只算本态）。
const pubDocs = computed(() => kb.domainDocs.filter((d) => d.public))
const privDocs = computed(() => kb.domainDocs.filter((d) => !d.public))
const releaseZones = computed(() => [
  { key: 'pub' as const, label: '已发布', total: pubDocs.value.length },
  { key: 'priv' as const, label: '未发布', total: privDocs.value.length },
])
// 某文件夹在某发布状态下的条目数（未归类：空值 + 删文件夹后残留的历史 id）
// 第61轮：文件夹可嵌套，父文件夹的计数必须含整棵子树，否则「新建子文件夹后父级数字不变」很反直觉。
function subtreeIds(id: string): string[] {
  const out = [id]
  // 数组即队列：边遍历边追加，天然覆盖任意深度（文件夹数量很小，无需 BFS 队列类）
  for (let i = 0; i < out.length; i++) {
    for (const f of kb.folders) if (f.parentId === out[i]) out.push(f.id)
  }
  return out
}
function countRec(folderId: string, state: 'pub' | 'priv') {
  const pub = state === 'pub'
  const ids = folderId ? new Set(subtreeIds(folderId)) : null
  return kb.domainDocs.filter((d) => {
    if (d.public !== pub) return false
    const f = d.folder || ''
    return ids ? ids.has(f) : (!f || !kb.folders.some((x) => x.id === f))
  }).length
}

// ---- 层级展开（第61轮用户第3点）----
// 未显式收起过 = 展开：新用户建子文件夹后能立刻看到层级，而不是以为没生效。
const opened = ref<Record<string, boolean>>({})
function isOpen(key: string) { return opened.value[key] !== false }
function toggleOpen(key: string) { opened.value[key] = !isOpen(key) }

// 记录文件夹 → 拍平成「深度 + 是否有子级」的行，模板只渲染一列，避免递归组件
const recRows = computed(() => {
  const byParent = new Map<string, KbFolder[]>()
  for (const f of kb.folders) {
    // 父已被删除的残留 parentId 视为根级，保证每个文件夹都能出现
    const p = f.parentId && kb.folders.some((x) => x.id === f.parentId) ? f.parentId : ''
    const arr = byParent.get(p) || []
    arr.push(f)
    byParent.set(p, arr)
  }
  const out: { f: KbFolder; depth: number; kids: number }[] = []
  const walk = (pid: string, depth: number) => {
    for (const f of byParent.get(pid) || []) {
      const kids = (byParent.get(f.id) || []).length
      out.push({ f, depth, kids })
      if (kids && isOpen('mine:' + f.id)) walk(f.id, depth + 1)
    }
  }
  walk('', 0)
  return out
})

// 收集 / 词条：后端返回的是带相对路径的扁平清单，用路径段还原层级
function dirRows(nodes: FolderNode[], group: 'other' | 'wiki') {
  const hasKid = (p: string) => nodes.some((n) => n.path.startsWith(p + '/'))
  // 后端 count 只算「直属文件」，父级要展示整棵子树的量：这里按祖先链累加一次
  const agg = new Map<string, number>()
  for (const n of nodes) {
    const segs = n.path.split('/')
    for (let i = 1; i <= segs.length; i++) {
      const p = segs.slice(0, i).join('/')
      agg.set(p, (agg.get(p) || 0) + n.count)
    }
  }
  return nodes
    .filter((n) => {
      const segs = n.path.split('/')
      // 任一祖先被收起，本行就不出现
      for (let i = 1; i < segs.length; i++) {
        if (!isOpen(`${group}:${segs.slice(0, i).join('/')}`)) return false
      }
      return true
    })
    .map((n) => ({
      ...n,
      count: agg.get(n.path) ?? n.count,
      depth: n.path.split('/').length - 1,
      kids: hasKid(n.path) ? 1 : 0,
    }))
}
const collectRows = computed(() => dirRows(kb.collectFolders, 'other'))
const wikiRows = computed(() => dirRows(kb.wikiFolders, 'wiki'))
// 总览大文件夹选中态：recFolder = 哨兵 + 对应发布态
function recAllOn(state: 'pub' | 'priv') {
  return kb.recFolder === REC_ALL && kb.recState === state
}
// 真实文件夹选中态：文件夹 + 对应发布态（两区各自高亮，避免「两个区同时选中」）
function recFolderOn(folderId: string, state: 'pub' | 'priv' | 'all' = 'all') {
  return kb.recFolder === folderId && kb.recState === state
}

// ---- 域切换器（P1 组织层）：全部 / 未归类 / 各域 / ＋新建或取建议 ----
const addingDomain = ref(false)
const domainName = ref('')
function toggleDomainAdd() {
  addingDomain.value = !addingDomain.value
  if (addingDomain.value) void kb.loadDomainSuggestions()
}
async function addDomainNow() {
  const n = domainName.value.trim()
  addingDomain.value = false
  if (!n) return
  try { await kb.createDomain(n); ui.toast(`已建域「${n}」`) }
  catch { ui.toast('建域失败') }
  domainName.value = ''
}
async function pickSuggest() {
  // 显式触发一次域发现（默认零 token）；结果状态用于给出可理解的提示
  try {
    const r = await kb.runDiscovery(true)
    if (r.status === 'ok') {
      ui.toast(r.candidates
        ? `发现 ${r.candidates} 个候选域，点击虚线标签即可采纳`
        : '本次未发现明显主题簇（条目越多越准）')
    } else if (r.reason === 'below_min_docs') {
      ui.toast(`条目数不足（当前 ${r.docs ?? 0} / 需 50），暂不自动发现`)
    } else if (r.reason === 'disabled') {
      ui.toast('域发现未启用')
    } else if (r.reason === 'throttled') {
      ui.toast('距上次发现过近，已节流（可稍后再试）')
    } else if (r.reason === 'too_many_docs') {
      ui.toast('条目过多，超出自动发现规模上限')
    } else {
      ui.toast(r.reason ? `域发现未完成：${r.reason}` : '域发现未完成')
    }
  } catch {
    ui.toast('域发现失败')
  }
}
async function adoptCand(c: DomainCandidate) {
  // 采纳候选域：后端沿用候选 id 落事实源，并把候选成员提升为人工归属
  try { await kb.adoptCandidate(c); ui.toast(`已采纳「${c.name}」`) }
  catch { ui.toast('采纳失败') }
}

// ---- 文件夹：记录（本地元数据）/ 收集与 LLMwiki（后端真实子目录）----
const FOLDER_COLORS = ['#B23A2E', '#1E3A5F', '#2F5D50', '#8A6A3B', '#6B655C', '#8E2B22']
const folderName = ref('')
const addingFolder = ref(false)
// 新建落点的父文件夹 id（''=根级）；右键某个文件夹时指向它，实现「建子文件夹」
const addingFolderParent = ref('')
// 文件夹区「＋」菜单：新建文档 / 新建文件夹（不再挂在两个发布态分区上）
const menuOpen = ref(false)
function toggleMenu() { menuOpen.value = !menuOpen.value }
function menuFolder() { addingFolderParent.value = ''; addingFolder.value = true; menuOpen.value = false }
function menuDoc() {
  menuOpen.value = false
  // 新建草稿默认落在当前打开的记录文件夹里（总览/未归类 = 根目录）
  kb.createDraft(kb.recFolderId)
}
function addFolderNow() {
  const n = folderName.value.trim() || '新建文件夹'
  kb.createFolder(n, FOLDER_COLORS[Math.floor(Math.random() * FOLDER_COLORS.length)], addingFolderParent.value)
  // 新建子文件夹后自动展开父级，否则用户看不到刚建出来的那一行
  if (addingFolderParent.value) opened.value['mine:' + addingFolderParent.value] = true
  folderName.value = ''
  addingFolder.value = false
  ui.toast(`已创建文件夹「${n}」`)
}
function cycleColor(f: KbFolder) {
  const i = FOLDER_COLORS.indexOf(f.color)
  kb.setFolderColor(f.id, FOLDER_COLORS[(i + 1) % FOLDER_COLORS.length])
}
// 切换文件夹会放弃未保存修改：先把风险说清，用户确认后再切
// state：左侧两区各自只进对应发布态（'all' 仅「未归类」用）
function pickRecFolder(folderId: string, state: 'pub' | 'priv' | 'all' = 'all') {
  if (kb.dirty && kb.current) {
    cnf.value = {
      t: '放弃未保存的修改',
      m: '当前文章有未保存的修改，切换文件夹会丢失这些修改。',
      danger: true,
      run: async () => { kb.openRecFolder(folderId, state) },
    }
    return
  }
  kb.openRecFolder(folderId, state)
}
// 总览大文件夹：跨文件夹聚合，只读浏览（不参与新建/拖拽落点）
function pickRecAll(state: 'pub' | 'priv') {
  if (kb.dirty && kb.current) {
    cnf.value = {
      t: '放弃未保存的修改',
      m: '当前文章有未保存的修改，切换视图会丢失这些修改。',
      danger: true,
      run: async () => { kb.openRecAll(state) },
    }
    return
  }
  kb.openRecAll(state)
}

// ---- 收集 / LLMwiki：真实子目录的建、删、选 ----
const addingCollect = ref(false)
const collectFolderName = ref('')
const addingCollectParent = ref('')
const addingWiki = ref(false)
const wikiFolderName = ref('')
const addingWikiParent = ref('')
const collectRootCount = computed(() => kb.collects.filter((c) => !c.folder).length)
const wikiRootCount = computed(() => kb.wikiDocs.filter((w) => !w.folder).length)

async function addCollectFolderNow() {
  const n = collectFolderName.value.trim()
  if (!n) return
  const parent = addingCollectParent.value
  const err = await kb.createCollectFolder(n, parent)
  ui.toast(err ? `新建失败：${err}` : `已创建文件夹「${n}」`)
  if (!err) {
    if (parent) opened.value['other:' + parent] = true
    addingCollect.value = false
    collectFolderName.value = ''
  }
}
async function addWikiFolderNow() {
  const n = wikiFolderName.value.trim()
  if (!n) return
  const parent = addingWikiParent.value
  const err = await kb.createWikiFolder(n, parent)
  ui.toast(err ? `新建失败：${err}` : `已创建文件夹「${n}」`)
  if (!err) {
    if (parent) opened.value['wiki:' + parent] = true
    addingWiki.value = false
    wikiFolderName.value = ''
  }
}

// ---- 右键菜单（第60轮）：左栏文件夹的「重命名 / 删除 / 新建」统一收进右键 ----
// 为什么去掉行内「×」：常驻的删除按钮让每行都像危险操作入口，误触率高；
// 右键菜单还能承载同级的新建，不必再依赖分区标题上的「＋」。
type CtxTarget = { kind: 'rec' | 'other' | 'wiki'; key: string; label: string; zone?: 'pub' | 'priv' }
const ctx = ref<{ x: number; y: number; t: CtxTarget } | null>(null)
// 重命名就地编辑：记录走元数据改名，收集/wiki 走后端真实目录改名。
// zone 用来区分记录的两区（同一文件夹在两区各有一行，只让右键点击的那一行进入编辑）。
const renaming = ref<{ kind: 'rec' | 'other' | 'wiki'; key: string; zone?: 'pub' | 'priv' } | null>(null)
const renameText = ref('')
// 右键「上传/导入到此」需要把目标文件夹带进 input change（input 本身不携带上下文）
const pendingFolder = ref('')

function openCtx(e: MouseEvent, t: CtxTarget) {
  e.preventDefault()
  e.stopPropagation()
  // 菜单宽约 176、高约 170，贴边时向内收，避免被视口裁掉
  ctx.value = {
    x: Math.min(e.clientX, window.innerWidth - 190),
    y: Math.min(e.clientY, window.innerHeight - 190),
    t,
  }
}
function closeCtx() { ctx.value = null }
function onDocClick() { if (ctx.value) closeCtx() }
onMounted(() => window.addEventListener('click', onDocClick))
onBeforeUnmount(() => window.removeEventListener('click', onDocClick))

function ctxNewFolder() {
  const t = ctx.value?.t
  closeCtx()
  if (!t) return
  // 右键目标即新文件夹的父级：在「数据结构」上新建，创建的就是它的子文件夹
  if (t.kind === 'rec') { addingFolderParent.value = t.key; addingFolder.value = true }
  else if (t.kind === 'other') { addingCollectParent.value = t.key; addingCollect.value = true }
  else { addingWikiParent.value = t.key; addingWiki.value = true }
}
function ctxNewFile() {
  const t = ctx.value?.t
  closeCtx()
  if (!t) return
  if (t.kind === 'rec') { kb.createDraft(t.key); return }
  pendingFolder.value = t.key
  if (t.kind === 'other') collectFileInput.value?.click()
  else wikiFileInput.value?.click()
}
function ctxRename() {
  const t = ctx.value?.t
  closeCtx()
  if (!t || !t.key) return
  renaming.value = { kind: t.kind, key: t.key, zone: t.zone }
  renameText.value = t.label
  // 等 v-for 重新渲染出 input 再聚焦选中
  nextTick(() => {
    const el = document.querySelector<HTMLInputElement>('.fdir-rename-input')
    el?.focus()
    el?.select()
  })
}
async function commitRename() {
  const r = renaming.value
  const name = renameText.value.trim()
  renaming.value = null
  if (!r || !name) return
  if (r.kind === 'rec') {
    const old = kb.folders.find((f) => f.id === r.key)
    if (!old || old.name === name) return
    await kb.renameFolder(r.key, name)
    ui.toast(`已重命名为「${name}」`)
    return
  }
  const err = r.kind === 'other'
    ? await kb.renameCollectFolder(r.key, name)
    : await kb.renameWikiFolder(r.key, name)
  ui.toast(err ? `重命名失败：${err}` : `已重命名为「${name}」`)
}
function ctxDelete() {
  const t = ctx.value?.t
  closeCtx()
  if (!t || !t.key) return
  if (t.kind === 'rec') {
    const f = kb.folders.find((x) => x.id === t.key)
    if (f) confirmDeleteFolder(f)
    return
  }
  if (t.kind === 'other') confirmDeleteCollectFolder(t.key)
  else confirmDeleteWikiFolder(t.key)
}

// ---- 拖拽落点：只允许同组归类（记录→记录、收集→收集、词条→词条）----
const dropKey = ref('')
function onDragOver(group: 'mine' | 'other' | 'wiki', folder: string) {
  if (kb.drag && kb.drag.group === group) dropKey.value = `${group}:${folder}`
}
function onDragLeave() { dropKey.value = '' }
async function moveTo(group: 'mine' | 'other' | 'wiki', key: string, folder: string) {
  const ok = group === 'mine'
    ? await kb.moveDocFolder(key, folder)
    : group === 'other'
      ? await kb.moveCollect(key, folder)
      : await kb.moveWiki(key, folder)
  ui.toast(ok ? '已移动到文件夹' : '移动失败，请稍后重试')
}
function onDropTo(group: 'mine' | 'other' | 'wiki', folder: string) {
  const d = kb.drag
  dropKey.value = ''
  if (!d) return
  kb.clearDrag()
  if (d.group !== group) { ui.toast('只能拖到同一分组的文件夹'); return }
  void moveTo(group, d.key, folder)
}

// ---- N11：删除确认（文件夹）----
const cnf = ref<{ t: string; m: string; danger?: boolean; busy?: boolean; run: () => Promise<void> } | null>(null)
async function runConfirm() {
  const c = cnf.value
  if (!c) return
  c.busy = true
  try { await c.run() }
  finally { cnf.value = null }
}
function confirmDeleteFolder(f: KbFolder) {
  // 提示里的数量要含子文件夹，否则删掉一棵树却只提示「0 篇」会让人以为安全
  const ids = new Set(subtreeIds(f.id))
  const n = kb.docs.filter((x) => ids.has(x.folder || '')).length
  cnf.value = {
    t: '删除文件夹',
    m: n ? `删除文件夹「${f.name}」？其中 ${n} 篇记录将移出该文件夹（不会删除内容），子文件夹会上移一层。`
        : `删除文件夹「${f.name}」？子文件夹会上移一层。`,
    danger: true,
    run: async () => { await kb.removeFolder(f.id); ui.toast('文件夹已删除') },
  }
}
function confirmDeleteCollectFolder(path: string) {
  cnf.value = {
    t: '删除文件夹',
    m: `删除文件夹「${path}」？真实目录只会被删除，因此仅支持空文件夹（有文件请先移出）。`,
    danger: true,
    run: async () => {
      const err = await kb.deleteCollectFolder(path)
      ui.toast(err ? `删除失败：${err}` : '文件夹已删除')
    },
  }
}
function confirmDeleteWikiFolder(path: string) {
  cnf.value = {
    t: '删除文件夹',
    m: `删除文件夹「${path}」？真实目录只会被删除，因此仅支持空文件夹（有文件请先移出）。`,
    danger: true,
    run: async () => {
      const err = await kb.deleteWikiFolder(path)
      ui.toast(err ? `删除失败：${err}` : '文件夹已删除')
    },
  }
}

// ---- LLMwiki：待编译确认（阶段 2 用户触发，减少 token 消耗）----
const compileBusy = ref('')
const pendingCompileCount = computed(() => kb.wikiDocs.filter((w) => w.kind === 'pending_compile').length)
// 导入类型覆盖（G7）：auto 自动判定 / compile 强制编译轨 / raw_cut 强制直切
const wikiTrack = ref<'auto' | 'compile' | 'raw_cut'>('auto')
const trackOptions: { k: 'auto' | 'compile' | 'raw_cut'; t: string; d: string }[] = [
  { k: 'auto', t: '自动', d: '按类型判定：文字→编译轨，表格→直切' },
  { k: 'compile', t: '编译', d: '强制走编译轨（文字类将等待确认编译）' },
  { k: 'raw_cut', t: '直切', d: '强制直接切分，不编译' },
]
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

// ---- 底部按钮按分组切换：记录=新建 / 收集=上传 / LLMwiki=导入 ----
const collectFileInput = ref<HTMLInputElement | null>(null)
const wikiFileInput = ref<HTMLInputElement | null>(null)
const collectBusy = ref(false)
const wikiBusy = ref(false)
async function onCollectUpload(ev: Event) {
  const el = ev.target as HTMLInputElement
  const files = Array.from(el.files || [])
  el.value = ''
  if (!files.length) return
  collectBusy.value = true
  try {
    // 上传落到当前打开的文件夹（未归类=根目录）；右键「上传到此」时以右键目标优先
    const target = pendingFolder.value || kb.collectFolder || ''
    pendingFolder.value = ''
    const r = await kb.uploadCollectFiles(files, target)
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
    // 右键「导入到此」优先于当前文件夹
    const target = pendingFolder.value || kb.wikiFolder || ''
    pendingFolder.value = ''
    const r = await wikiApi.ingest(f, wikiTrack.value, target)
    await Promise.all([kb.loadWiki(), kb.loadWikiFolders()])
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

      <!-- 记录：置顶两个「总览大文件夹」（跨文件夹聚合），下面是唯一的文件夹列表（含固定「未归类」） -->
      <div class="g-panel" :class="{ active: g === 'mine' }">
        <!-- 域切换器：全部 / 未归类 / 各域 / 候选（虚线可采纳） / ＋新建 -->
        <div class="dom-bar">
          <span class="dom-chip" :class="{ active: kb.domainSel === '' }" @click="kb.setDomain('')">全部</span>
          <span class="dom-chip" :class="{ active: kb.domainSel === DOMAIN_NONE }" @click="kb.setDomain(DOMAIN_NONE)">未归类</span>
          <span v-for="d in kb.activeDomains" :key="d.id" class="dom-chip"
            :class="{ active: kb.domainSel === d.name, pinned: d.pinned }"
            :title="d.summary || d.name" @click="kb.setDomain(d.name)">
            <i class="dom-dot" :style="{ background: d.color || 'var(--brand)' }"></i>{{ d.name }}
            <b class="dom-n">{{ d.members }}</b>
          </span>
          <span v-for="c in kb.domainCandidates" :key="'cand-' + c.id" class="dom-chip cand"
            :title="`候选域 · ${c.size} 篇 · 内聚度 ${(c.cohesion * 100).toFixed(0)}%（点击采纳）`"
            @click="adoptCand(c)">
            <Icon name="plus" :size="10" />{{ c.name }}
          </span>
          <span class="dom-plus">
            <button class="icon-btn" style="width:20px;height:20px" title="新建域 / 获取域建议"
              @click="toggleDomainAdd">
              <Icon :name="addingDomain ? 'close' : 'plus'" :size="12" />
            </button>
          </span>
        </div>
        <div v-if="addingDomain" class="dom-add-row">
          <input v-model="domainName" class="ed-mini" placeholder="域名称（如：数据结构）"
            @keydown.enter="addDomainNow" />
          <button class="btn btn-primary" style="padding:4px 10px;font-size:11px" @click="addDomainNow">建域</button>
          <button class="dom-sug-btn" title="从内容中获取候选域（P3 语义发现）" @click="pickSuggest">建议</button>
        </div>

        <!-- 文件夹区：已发布 / 未发布 两区（用户口径：左侧必须有这两态）。
             每区标题行本身就是「总览大文件夹」——点它跨文件夹聚合该发布态；
             标题下只列该区的文件夹（计数只算本态），点文件夹进「文件夹 + 该发布态」。 -->
        <div class="sec-lab">
          <span class="ic pub"><Icon name="folder" :size="9" /></span>文件夹
          <span class="cnt">{{ kb.folders.length }}</span>
          <span class="sec-plus">
            <button class="icon-btn" style="width:20px;height:20px" title="新建" @click="toggleMenu">
              <Icon :name="menuOpen ? 'close' : 'plus'" :size="12" />
            </button>
            <span v-if="menuOpen" class="plus-menu">
              <button @click="menuDoc"><Icon name="note" :size="12" />新建文档</button>
              <button @click="menuFolder"><Icon name="folder" :size="12" />新建文件夹</button>
            </span>
          </span>
        </div>
        <div v-if="addingFolder && !addingFolderParent" class="fdir-add">
          <input v-model="folderName" class="fdir-input" placeholder="文件夹名称" @keydown.enter="addFolderNow" />
          <button class="fdir-add-btn" @click="addFolderNow">创建</button>
        </div>

        <div v-for="z in releaseZones" :key="z.key" class="fzone">
          <!-- 总览大文件夹（只读聚合，不做拖拽落点） -->
          <div class="fdir big" :class="['zone-' + z.key, { on: recAllOn(z.key) }]">
            <div class="fdir-head" @click="pickRecAll(z.key)">
              <span class="fdir-caret" :class="{ open: isOpen('zone:' + z.key) }"
                @click.stop="toggleOpen('zone:' + z.key)"></span>
              <span class="fdir-bigic" :class="z.key"><Icon :name="z.key === 'pub' ? 'eye' : 'pencil'" :size="12" /></span>
              <span class="fdir-name">{{ z.label }}</span>
              <span class="fdir-cnt">{{ z.total }}</span>
            </div>
          </div>
          <!-- 本区文件夹：可接收中栏拖拽；计数只算本发布态。第61轮起按 parentId 渲染成树 -->
          <div v-show="isOpen('zone:' + z.key)" class="fzone-list">
            <template v-for="r in recRows" :key="z.key + ':' + r.f.id">
              <div class="fdir sub"
                :style="{ marginLeft: r.depth * 13 + 'px' }"
                :class="{ on: recFolderOn(r.f.id, z.key), drop: dropKey === 'mine:' + r.f.id }"
                @contextmenu="openCtx($event, { kind: 'rec', key: r.f.id, label: r.f.name, zone: z.key })"
                @dragover.prevent="onDragOver('mine', r.f.id)" @dragleave="onDragLeave" @drop.prevent="onDropTo('mine', r.f.id)">
                <div class="fdir-head" @click="pickRecFolder(r.f.id, z.key)">
                  <span v-if="r.kids" class="fdir-caret" :class="{ open: isOpen('mine:' + r.f.id) }"
                    @click.stop="toggleOpen('mine:' + r.f.id)"></span>
                  <span v-else class="fdir-caret blank"></span>
                  <!-- 文件夹身份用「彩色文件夹图标」表达（原先的小色块像文件类型，和文件夹语义不符） -->
                  <Icon name="folder" :size="12" class="fdir-nic fdir-folder"
                    :style="{ color: r.f.color }" title="点击切换颜色" @click.stop="cycleColor(r.f)" />
                  <template v-if="renaming && renaming.kind === 'rec' && renaming.key === r.f.id && renaming.zone === z.key">
                    <input v-model="renameText" class="ed-mini fdir-rename-input" @click.stop
                      @keydown.enter="commitRename" @keydown.esc="renaming = null" @blur="commitRename" />
                  </template>
                  <template v-else>
                    <span class="fdir-name">{{ r.f.name }}</span>
                    <span class="fdir-cnt">{{ countRec(r.f.id, z.key) }}</span>
                  </template>
                </div>
              </div>
              <!-- 右键「新建文件夹」的就地输入：缩进到子级，明确落点是哪一层 -->
              <div v-if="addingFolder && addingFolderParent === r.f.id" class="fdir-add sub"
                :style="{ marginLeft: (r.depth + 1) * 13 + 'px' }">
                <input v-model="folderName" class="fdir-input" placeholder="子文件夹名称"
                  @keydown.enter="addFolderNow" @keydown.esc="addingFolder = false" />
                <button class="fdir-add-btn" @click="addFolderNow">创建</button>
              </div>
            </template>
            <div v-if="kb.folders.length === 0" class="fzone-empty">还没有文件夹，用上方 ＋ 新建</div>
          </div>
        </div>

        <!-- 固定「未归类」：任何没有归属的条目都能被点开（不可删、不可改名） -->
        <div class="fdir no"
          :class="{ on: recFolderOn('', 'all'), drop: dropKey === 'mine:' }"
          @contextmenu="openCtx($event, { kind: 'rec', key: '', label: '未归类' })"
          @dragover.prevent="onDragOver('mine', '')" @dragleave="onDragLeave" @drop.prevent="onDropTo('mine', '')">
          <div class="fdir-head" @click="pickRecFolder('', 'all')">
            <Icon name="folder" :size="12" class="fdir-nic" />
            <span class="fdir-name">未归类</span>
            <span class="fdir-cnt" title="已发布 / 草稿">{{ countRec('', 'pub') }} / {{ countRec('', 'priv') }}</span>
          </div>
        </div>

        <div v-if="kb.domainDocs.length === 0" class="empty" style="padding:18px 8px">
          <div class="big">✎</div>
          {{ kb.domainSel && kb.docs.length ? '该域下暂无记录，可在右栏为条目设置归属' : '暂无记录，点左下「新建」开始' }}
        </div>
      </div>

      <!-- 收集：真实子目录导航（不是我写的） -->
      <div class="g-panel" :class="{ active: g === 'other' }">
        <div class="sec-lab">
          <span class="ic pub"><Icon name="folder" :size="9" /></span>收藏
          <span class="cnt">{{ kb.collects.length }}</span>
          <span class="sec-plus">
            <button class="icon-btn" style="width:20px;height:20px" title="新建文件夹"
              @click="addingCollect = !addingCollect; addingCollectParent = ''">
              <Icon :name="addingCollect ? 'close' : 'plus'" :size="12" />
            </button>
          </span>
        </div>
        <div v-if="addingCollect && !addingCollectParent" class="fdir-add">
          <input v-model="collectFolderName" class="fdir-input" placeholder="文件夹名称"
            @keydown.enter="addCollectFolderNow" />
          <button class="fdir-add-btn" @click="addCollectFolderNow">创建</button>
        </div>
        <template v-for="f in collectRows" :key="f.path">
          <div class="fdir" :style="{ marginLeft: f.depth * 13 + 'px' }"
            :class="{ on: kb.collectFolder === f.path, drop: dropKey === 'other:' + f.path }"
            @contextmenu="openCtx($event, { kind: 'other', key: f.path, label: f.name })"
            @dragover.prevent="onDragOver('other', f.path)" @dragleave="onDragLeave" @drop.prevent="onDropTo('other', f.path)">
            <div class="fdir-head" @click="kb.openCollectFolder(f.path)">
              <span v-if="f.kids" class="fdir-caret" :class="{ open: isOpen('other:' + f.path) }"
                @click.stop="toggleOpen('other:' + f.path)"></span>
              <span v-else class="fdir-caret blank"></span>
              <Icon name="folder" :size="12" class="fdir-nic" />
              <template v-if="renaming && renaming.kind === 'other' && renaming.key === f.path">
                <input v-model="renameText" class="ed-mini fdir-rename-input" @click.stop
                  @keydown.enter="commitRename" @keydown.esc="renaming = null" @blur="commitRename" />
              </template>
              <template v-else>
                <span class="fdir-name" :title="f.path">{{ f.name }}</span>
                <span class="fdir-cnt">{{ f.count }}</span>
              </template>
            </div>
          </div>
          <div v-if="addingCollect && addingCollectParent === f.path" class="fdir-add sub"
            :style="{ marginLeft: (f.depth + 1) * 13 + 'px' }">
            <input v-model="collectFolderName" class="fdir-input" placeholder="子文件夹名称"
              @keydown.enter="addCollectFolderNow" @keydown.esc="addingCollect = false" />
            <button class="fdir-add-btn" @click="addCollectFolderNow">创建</button>
          </div>
        </template>
        <div class="fdir no" :class="{ on: kb.collectFolder === '', drop: dropKey === 'other:' }"
          @contextmenu="openCtx($event, { kind: 'other', key: '', label: '未归类' })"
          @dragover.prevent="onDragOver('other', '')" @dragleave="onDragLeave" @drop.prevent="onDropTo('other', '')">
          <div class="fdir-head" @click="kb.openCollectFolder('')">
            <Icon name="folder" :size="12" class="fdir-nic" />
            <span class="fdir-name">未归类</span>
            <span class="fdir-cnt">{{ collectRootCount }}</span>
          </div>
        </div>
        <div v-if="kb.collectsLoading" class="empty" style="padding:18px 8px"><div class="spin"></div></div>
        <div v-else-if="kb.collects.length === 0" class="empty" style="padding:18px 8px">
          <div class="big">📥</div>
          暂无收藏 · 点左下「上传」导入本地文件
        </div>
      </div>

      <!-- LLMwiki：真实子目录导航（kind 徽标 + 待编译确认 + 导入类型覆盖） -->
      <div class="g-panel" :class="{ active: g === 'wiki' }">
        <div class="sec-lab">
          <span class="ic pub"><Icon name="kb" :size="9" /></span>词条
          <span class="cnt">{{ kb.wikiDocs.length }}</span>
          <span class="sec-plus">
            <span v-if="pendingCompileCount" style="display:inline-flex">
              <button class="k-compile-all" :disabled="compileBusy === 'all'" title="逐个确认编译全部待编译词条（消耗少量 token）"
                @click="compileAllPending">
                <Icon :name="compileBusy === 'all' ? 'undo' : 'kb'" :size="11" />
                {{ compileBusy === 'all' ? '编译中' : '全部编译' }}
              </button>
            </span>
            <button class="icon-btn" style="width:20px;height:20px" title="新建文件夹"
              @click="addingWiki = !addingWiki; addingWikiParent = ''">
              <Icon :name="addingWiki ? 'close' : 'plus'" :size="12" />
            </button>
          </span>
        </div>
        <div class="ft-filter" style="margin:0 4px 8px">
          <span v-for="o in trackOptions" :key="o.k" class="ft-chip" :class="{ active: wikiTrack === o.k }"
            :title="o.d" @click="wikiTrack = o.k">{{ o.t }}</span>
        </div>
        <div v-if="addingWiki && !addingWikiParent" class="fdir-add">
          <input v-model="wikiFolderName" class="fdir-input" placeholder="文件夹名称" @keydown.enter="addWikiFolderNow" />
          <button class="fdir-add-btn" @click="addWikiFolderNow">创建</button>
        </div>
        <template v-for="f in wikiRows" :key="f.path">
          <div class="fdir" :style="{ marginLeft: f.depth * 13 + 'px' }"
            :class="{ on: kb.wikiFolder === f.path, drop: dropKey === 'wiki:' + f.path }"
            @contextmenu="openCtx($event, { kind: 'wiki', key: f.path, label: f.name })"
            @dragover.prevent="onDragOver('wiki', f.path)" @dragleave="onDragLeave" @drop.prevent="onDropTo('wiki', f.path)">
            <div class="fdir-head" @click="kb.openWikiFolder(f.path)">
              <span v-if="f.kids" class="fdir-caret" :class="{ open: isOpen('wiki:' + f.path) }"
                @click.stop="toggleOpen('wiki:' + f.path)"></span>
              <span v-else class="fdir-caret blank"></span>
              <Icon name="folder" :size="12" class="fdir-nic" />
              <template v-if="renaming && renaming.kind === 'wiki' && renaming.key === f.path">
                <input v-model="renameText" class="ed-mini fdir-rename-input" @click.stop
                  @keydown.enter="commitRename" @keydown.esc="renaming = null" @blur="commitRename" />
              </template>
              <template v-else>
                <span class="fdir-name" :title="f.path">{{ f.name }}</span>
                <span class="fdir-cnt">{{ f.count }}</span>
              </template>
            </div>
          </div>
          <div v-if="addingWiki && addingWikiParent === f.path" class="fdir-add sub"
            :style="{ marginLeft: (f.depth + 1) * 13 + 'px' }">
            <input v-model="wikiFolderName" class="fdir-input" placeholder="子文件夹名称"
              @keydown.enter="addWikiFolderNow" @keydown.esc="addingWiki = false" />
            <button class="fdir-add-btn" @click="addWikiFolderNow">创建</button>
          </div>
        </template>
        <div class="fdir no" :class="{ on: kb.wikiFolder === '', drop: dropKey === 'wiki:' }"
          @contextmenu="openCtx($event, { kind: 'wiki', key: '', label: '未归类' })"
          @dragover.prevent="onDragOver('wiki', '')" @dragleave="onDragLeave" @drop.prevent="onDropTo('wiki', '')">
          <div class="fdir-head" @click="kb.openWikiFolder('')">
            <Icon name="folder" :size="12" class="fdir-nic" />
            <span class="fdir-name">未归类</span>
            <span class="fdir-cnt">{{ wikiRootCount }}</span>
          </div>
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
        <button class="btn btn-primary" style="flex:1;justify-content:center" @click="menuDoc">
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

    <ConfirmDialog v-if="cnf" :title="cnf.t" :message="cnf.m" :danger="cnf.danger" :busy="cnf.busy"
      confirm-text="确认" @confirm="runConfirm()" @cancel="cnf = null" />

    <!-- 文件夹右键菜单：Teleport 到 body，避免被左栏滚动容器/玻璃层裁剪 -->
    <Teleport to="body">
      <div v-if="ctx" class="fctx" :style="{ left: ctx.x + 'px', top: ctx.y + 'px' }" @click.stop
        @contextmenu.prevent>
        <div class="fctx-lab">{{ ctx.t.label }}</div>
        <button class="fctx-item" @click="ctxNewFile">
          <Icon :name="ctx.t.kind === 'rec' ? 'note' : 'plus'" :size="13" />
          {{ ctx.t.kind === 'rec' ? '新建文档' : ctx.t.kind === 'other' ? '上传到此处' : '导入到此处' }}
        </button>
        <button class="fctx-item" @click="ctxNewFolder"><Icon name="folder" :size="13" />新建文件夹</button>
        <button v-if="ctx.t.key" class="fctx-item" @click="ctxRename"><Icon name="pencil" :size="13" />重命名</button>
        <button v-if="ctx.t.key" class="fctx-item danger" @click="ctxDelete"><Icon name="close" :size="13" />删除</button>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
/* 域切换器：紧凑胶囊，选中为品牌实心（去渐变，保持素净） */
.dom-bar{display:flex;flex-wrap:wrap;align-items:center;gap:5px;padding:6px 4px 8px}
.dom-chip{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border-radius:999px;font-size:11px;font-weight:600;
  color:var(--ink-2);background:var(--surface-3);border:1px solid var(--line);cursor:pointer;transition:all var(--dur-fast);white-space:nowrap}
.dom-chip:hover{border-color:color-mix(in srgb,var(--brand) 45%,transparent);color:var(--brand)}
.dom-chip.active{background:var(--brand);border-color:var(--brand);color:#fff}
.dom-chip.pinned{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--brand) 55%,transparent)}
.dom-chip.cand{border-style:dashed;color:var(--ink-3)}
.dom-chip.cand:hover{color:var(--brand);border-color:var(--brand)}
.dom-dot{width:7px;height:7px;border-radius:50%;flex-shrink:0}
.dom-n{font-size:9px;font-weight:700;opacity:.7}
.dom-chip.active .dom-n{opacity:.9}
.dom-plus{display:inline-flex;margin-left:auto}
.dom-add-row{display:flex;gap:6px;align-items:center;padding:2px 2px 8px}
.dom-add-row .ed-mini{flex:1;min-width:0}
.dom-sug-btn{padding:4px 10px;border-radius:7px;font-size:11px;font-weight:600;color:var(--ink-2);
  background:var(--surface-3);border:1px solid var(--line);cursor:pointer}
.dom-sug-btn:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 45%,transparent)}
/* 分区 */
.sec-split{height:1px;background:var(--line);margin:12px 4px 2px}
/* 文件夹 = 可点击入口（第64轮统一规格）：
   区标题 / 文件夹 / 未归类全部 32px（1px 边框 + 30px head），层级只靠缩进与参考线表达，
   不再用行高表达层级。三态固定：静止是「可点砖块」、hover 加深、选中为品牌底 + 品牌边 + 左竖条。
   框色由 --ink 混合，深色主题自动跟随（写死 rgba 会在暗底上变浑浊）。 */
.fdir{margin-bottom:2px;border:1px solid color-mix(in srgb,var(--ink) 12%,transparent);border-radius:8px;padding:0 2px;
  background:var(--kb-tile);
  transition:border-color var(--dur-fast),background var(--dur-fast),box-shadow var(--dur-fast)}
.fdir:hover{border-color:color-mix(in srgb,var(--ink) 26%,transparent);background:color-mix(in srgb,var(--ink) 6%,transparent)}
.fdir.on{border-color:color-mix(in srgb,var(--brand) 55%,transparent);background:color-mix(in srgb,var(--brand) 11%,transparent);
  box-shadow:inset 2px 0 0 0 var(--brand)}
/* 选中后再 hover 不得退回普通 hover，否则「点中了没有」又会看不出来 */
.fdir.on:hover{border-color:color-mix(in srgb,var(--brand) 55%,transparent);background:color-mix(in srgb,var(--brand) 11%,transparent)}
.fdir.on .fdir-name{color:var(--brand);font-weight:800}
.fdir.drop{border-color:var(--brand);border-style:solid;background:color-mix(in srgb,var(--brand) 14%,transparent);
  box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
/* 两区（已发布 / 未发布）：区标题是更高一级的聚合入口。
   第64轮起不再用「更高行高」表达层级，改为状态色底 + 图标块；行高仍与文件夹一致。 */
.fzone{margin-bottom:10px}
.fdir.big{margin-bottom:2px}
.fdir.big.zone-pub{background:color-mix(in srgb,var(--mint) 6%,var(--kb-tile));border-color:color-mix(in srgb,var(--mint) 24%,var(--line))}
.fdir.big.zone-priv{background:color-mix(in srgb,var(--warm) 6%,var(--kb-tile));border-color:color-mix(in srgb,var(--warm) 24%,var(--line))}
.fdir.big.zone-pub:hover{background:color-mix(in srgb,var(--mint) 10%,var(--kb-tile));border-color:color-mix(in srgb,var(--mint) 40%,var(--line))}
.fdir.big.zone-priv:hover{background:color-mix(in srgb,var(--warm) 10%,var(--kb-tile));border-color:color-mix(in srgb,var(--warm) 40%,var(--line))}
/* 聚合层选中：仍用品牌色，但保留状态色图标块 */
.fdir.big.zone-pub.on,.fdir.big.zone-priv.on{border-color:color-mix(in srgb,var(--brand) 55%,transparent);
  background:color-mix(in srgb,var(--brand) 11%,transparent)}
.fdir.big.zone-pub.on:hover,.fdir.big.zone-priv.on:hover{border-color:color-mix(in srgb,var(--brand) 55%,transparent);
  background:color-mix(in srgb,var(--brand) 11%,transparent)}
.fdir.big .fdir-head{min-height:30px;padding:2px 6px}
.fdir.big .fdir-name{font-weight:800}
.fzone-list{display:flex;flex-direction:column;gap:0;margin:2px 0 0 12px;padding:3px 4px 3px 8px;
  border-left:2px solid color-mix(in srgb,var(--ink) 12%,transparent);border-radius:0 8px 8px 0;
  background:color-mix(in srgb,var(--ink) 3%,transparent)}
/* 区色延伸到子树：已发布走 mint、未发布走 warm，展开后仍能一眼看出属于哪个区 */
.fdir.big.zone-pub + .fzone-list{border-left-color:color-mix(in srgb,var(--mint) 45%,transparent)}
.fdir.big.zone-priv + .fzone-list{border-left-color:color-mix(in srgb,var(--warm) 45%,transparent)}
/* 子文件夹：与顶层同高；静止透明、hover / 选中与顶层同一套视觉 */
.fdir.sub{margin-bottom:2px;border-color:transparent;background:transparent;padding:0 3px}
.fdir.sub:hover{border-color:transparent;background:color-mix(in srgb,var(--ink) 7%,transparent)}
.fdir.sub.on{border-color:color-mix(in srgb,var(--brand) 50%,transparent);border-radius:7px;
  background:color-mix(in srgb,var(--brand) 11%,transparent);box-shadow:inset 2px 0 0 0 var(--brand)}
.fdir.sub.on:hover{border-color:color-mix(in srgb,var(--brand) 50%,transparent);
  background:color-mix(in srgb,var(--brand) 11%,transparent)}
.fdir.sub .fdir-head{min-height:30px;padding:2px 4px}
.fdir.sub .fdir-name{font-weight:600}
/* 拖拽落点必须压过子级/区标题的透明或状态底，否则「能放这里」的反馈会消失 */
.fdir.sub.drop,
.fdir.big.zone-pub.drop,
.fdir.big.zone-priv.drop{border-color:var(--brand);border-style:solid;
  background:color-mix(in srgb,var(--brand) 14%,transparent);
  box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.fzone-empty{font-size:11px;color:var(--ink-3);padding:2px 4px}
.fdir-bigic{display:grid;place-items:center;width:22px;height:22px;border-radius:7px;flex-shrink:0}
.fdir-bigic.pub{background:color-mix(in srgb,var(--mint) 20%,transparent);color:color-mix(in srgb,var(--mint) 70%,var(--ink))}
.fdir-bigic.priv{background:color-mix(in srgb,var(--warm) 20%,transparent);color:color-mix(in srgb,var(--warm) 72%,var(--ink))}
/* 总览与普通文件夹的分界：两区之间已由 .fzone 的间距表达，旧的分隔线随「唯一列表」一起退场 */
.fdir-head{display:flex;align-items:center;gap:5px;padding:2px 6px;font-size:12px;font-weight:700;color:var(--ink-2);
  cursor:pointer;border-radius:7px;min-height:30px}
.fdir-head:hover{color:var(--ink)}
.fdir-dot{width:9px;height:9px;border-radius:3px;background:var(--fcolor,#9A9BB0);flex-shrink:0;cursor:pointer;transition:transform var(--dur-fast)}
.fdir-dot:hover{transform:scale(1.25)}
/* 文件夹图标：颜色由用户设定的文件夹色驱动，点击可循环换色 */
.fdir-folder{cursor:pointer;transition:transform var(--dur-fast),filter var(--dur-fast)}
.fdir-folder:hover{transform:scale(1.15);filter:brightness(1.05)}
/* 计数用小胶囊：让「名称—数量」形成稳定两列，扫读时能分清层级 */
.fdir.sub .fdir-cnt{min-width:18px;height:15px;padding:0 5px;border-radius:5px;display:inline-grid;place-items:center;
  background:color-mix(in srgb,var(--ink) 7%,transparent);color:var(--ink-2);font-size:9.5px}
.fdir.sub.on .fdir-cnt{background:color-mix(in srgb,var(--brand) 16%,transparent);color:var(--brand)}
.fdir-nic{flex-shrink:0;color:var(--ink-3)}
.fdir-name{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fdir-cnt{font-size:10px;color:var(--ink-3);font-weight:600}
.fdir .icon-btn{opacity:0;transition:opacity var(--dur-fast)}
.fdir:hover .icon-btn{opacity:1}
.fdir-add{display:flex;gap:6px;align-items:center;padding:6px 2px 10px}
/* 文件夹名输入（第61轮用户第4点）：原来复用 .ed-mini 只有 22px 高、方角，像临时占位；
   这里给足 32px 点击区、10px 圆角与聚焦环，和左栏其它控件同一套语言 */
.fdir-input{flex:1;min-width:0;height:32px;padding:0 11px;border-radius:10px;border:1px solid var(--line);
  background:var(--surface-2);color:var(--ink);font-size:12.5px;font-weight:600;outline:none;
  transition:border-color var(--dur-fast),box-shadow var(--dur-fast),background var(--dur-fast)}
.fdir-input::placeholder{color:var(--ink-4);font-weight:500}
.fdir-input:focus{border-color:color-mix(in srgb,var(--brand) 55%,transparent);background:var(--surface-1);
  box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.fdir-add-btn{height:32px;padding:0 13px;flex-shrink:0;border:none;border-radius:10px;cursor:pointer;
  background:var(--brand);color:#fff;font-size:12px;font-weight:700;transition:background var(--dur-fast)}
.fdir-add-btn:hover{background:var(--brand-d)}
.fdir-add.sub{padding-top:2px}
.fdir-rename-input{height:26px!important;padding:0 9px!important;border-radius:8px!important;font-size:12px}
/* 层级折叠箭头：纯 CSS 三角，空位保留同宽，保证同层名称左对齐 */
.fdir-caret{width:14px;height:14px;flex-shrink:0;display:inline-grid;place-items:center;color:var(--ink-3);
  cursor:pointer;transition:color var(--dur-fast)}
.fdir-caret::before{content:'';width:0;height:0;border-left:4px solid currentColor;
  border-top:3.5px solid transparent;border-bottom:3.5px solid transparent;transition:transform var(--dur-fast)}
.fdir-caret.open::before{transform:rotate(90deg)}
.fdir-caret.blank{opacity:0;cursor:default}
.fdir-caret:not(.blank):hover{color:var(--ink)}
/* 键盘可达：左栏全部可点按钮统一焦点环（原先无 focus-visible，Tab 走查时看不出停在哪） */
:is(.k-nav-btn,.icon-btn,.plus-menu button,.dom-sug-btn):focus-visible{
  outline:2px solid color-mix(in srgb,var(--brand) 55%,transparent);outline-offset:2px}
/* 分区「＋」下拉菜单 */
.sec-plus{position:relative;display:inline-flex;align-items:center;gap:6px;margin-left:auto}
.plus-menu{position:absolute;top:20px;right:0;z-index:20;min-width:124px;padding:4px;border-radius:10px;background:var(--surface-4);border:1px solid var(--line);box-shadow:0 14px 34px -10px rgba(20,22,40,.32);display:flex;flex-direction:column;gap:2px}
.plus-menu button{display:flex;align-items:center;gap:7px;padding:7px 10px;border-radius:7px;font-size:12px;font-weight:600;color:var(--ink);cursor:pointer;text-align:left}
.plus-menu button:hover{background:color-mix(in srgb,var(--brand) 9%,transparent);color:var(--brand)}
.plus-menu svg{width:12px;height:12px}
/* 批量编译按钮（待编译提示） */
.k-compile-all{display:inline-flex;align-items:center;gap:4px;height:22px;padding:0 8px;border-radius:7px;font-size:10.5px;
  font-weight:700;color:var(--brand);border:1px solid color-mix(in srgb,var(--brand) 45%,transparent);
  background:color-mix(in srgb,var(--brand) 8%,transparent);cursor:pointer}
.k-compile-all:disabled{opacity:.6;cursor:default}
/* 右键菜单（第60轮）：替代行内「×」。固定定位跟随光标，层级高于三栏与玻璃层。 */
.fctx{position:fixed;z-index:900;min-width:172px;padding:5px;border-radius:11px;background:var(--surface-4);
  border:1px solid color-mix(in srgb,var(--ink) 14%,transparent);box-shadow:0 18px 42px -14px rgba(18,20,38,.42);
  display:flex;flex-direction:column;gap:2px;animation:fctx-in .12s ease-out}
@keyframes fctx-in{from{opacity:0;transform:translateY(-3px)}to{opacity:1;transform:none}}
.fctx-lab{padding:4px 8px 5px;font-size:10.5px;font-weight:700;color:var(--ink-3);white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis;border-bottom:1px solid var(--kb-inner);margin-bottom:2px}
.fctx-item{display:flex;align-items:center;gap:8px;padding:7px 9px;border-radius:7px;font-size:12px;
  font-weight:600;color:var(--ink-2);cursor:pointer;text-align:left;background:transparent}
.fctx-item:hover{color:var(--brand);background:color-mix(in srgb,var(--brand) 9%,transparent)}
.fctx-item.danger:hover{color:var(--danger,#E5484D);background:color-mix(in srgb,#E5484D 10%,transparent)}
/* 就地重命名输入：占满原名称的位置，避免切换瞬间行高跳动 */
.fdir-rename-input{flex:1;min-width:0;height:22px;padding:0 6px;border-radius:6px;font-size:12px;font-weight:700;
  color:var(--ink);background:var(--surface-3);border:1px solid color-mix(in srgb,var(--brand) 55%,transparent);
  outline:none}
</style>
