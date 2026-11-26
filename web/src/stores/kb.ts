import { defineStore } from 'pinia'
import { kbApi } from '@/api/kb'
import { collectApi } from '@/api/collect'
import { wikiApi, type WikiEntry } from '@/api/llmwiki'
import { domainApi, type DomainCandidate, type DomainItem } from '@/api/domains'
import { useUiStore } from '@/stores/ui'
import type { CollectFile, DocListItem, DocOut, FolderNode, WikiDoc } from '@/api/types'

export type KbGroup = 'mine' | 'other' | 'wiki' | 'settings'

export interface KbFolder { id: string; name: string; color: string; parentId?: string }

const LS_FOLDERS = 'boke-kb-folders'
// 条目备注（第61轮）：记录/收集/词条三组共用一张表，键为 `${group}:${key}`。
// 只存本地：备注是作者个人的短暂批注，不值得为它改后端 schema 与同步链路。
const LS_NOTES = 'boke-kb-notes'

// 域切换器哨兵值：'' = 全部（不过滤）；DOMAIN_NONE = 仅未归类
export const DOMAIN_NONE = '__none__'

// 记录左栏的「总览大文件夹」：已发布 / 未发布各一个，跨所有文件夹聚合。
// 为什么用哨兵值而不是新增状态：中栏只认 recFolder 一个开关，虚拟文件夹天然复用
// 「面包屑 / 计数 / 搜索 / 排序 / 打开条目」整条链路，不必为总览再造一套页面。
export const REC_ALL = '__all__'

// T28⑦：openDoc 竞态守卫：快速切换文档时旧慢响应不得覆盖新状态
let openDocSeq = 0

// 按当前域选择过滤条目。抽成普通函数而非 getter：getter 之间相互引用会打断 Pinia 的
// state 类型推断（`s.domainDocs` 被推断为不存在），进而让依赖它的 getter 参数退化为 any
function byDomain(docs: DocListItem[], domainSel: string): DocListItem[] {
  if (!domainSel) return docs
  if (domainSel === DOMAIN_NONE) return docs.filter((d) => !d.domain)
  return docs.filter((d) => d.domain === domainSel)
}

// ---- 中栏浏览器工具状态（搜索 / 排序 / 视图）----
// 为什么收进 store：顶栏（KbTopBar）与列表体（KbExplorer）拆成两个组件后，过滤/排序若仍留在
// 列表体里，顶栏既拿不到「匹配后的条目数」也无从驱动；三组共用一份状态，切换文件夹不重置。
export type BrowseGroup = 'mine' | 'other' | 'wiki'
export type BrowseSort = 'time' | 'name' | 'size' | 'chunks'
export type BrowseView = 'list' | 'grid' | 'timeline'
export interface BrowsePref { q: string; sort: BrowseSort; view: BrowseView }

function kwMatch(parts: (string | undefined)[], kw: string): boolean {
  if (!kw) return true
  return parts.join(' ').toLowerCase().includes(kw)
}
// 词条时间取 meta（更新时间优先）：与列表展示同一口径，排序才不会与可见时间矛盾
function wikiTime(w: WikiDoc): string {
  return String((w.meta?.updated_at as string) || (w.meta?.created_at as string) || '')
}
// 排序助手一律返回新数组：getter 里直接 sort 会改动 state 里的原数组顺序
function sortDocs(arr: DocListItem[], sort: BrowseSort): DocListItem[] {
  const out = arr.slice()
  if (sort === 'name') out.sort((a, b) => (a.title || '').localeCompare(b.title || '', 'zh'))
  else out.sort((a, b) => (b.updated_at || '').localeCompare(a.updated_at || ''))
  return out
}
function sortFiles(arr: CollectFile[], sort: BrowseSort): CollectFile[] {
  const out = arr.slice()
  if (sort === 'size') out.sort((a, b) => b.size - a.size)
  else out.sort((a, b) => a.name.localeCompare(b.name, 'zh'))
  return out
}
function sortWikis(arr: WikiDoc[], sort: BrowseSort): WikiDoc[] {
  const out = arr.slice()
  if (sort === 'name') out.sort((a, b) => (a.wiki_title || a.name).localeCompare(b.wiki_title || b.name, 'zh'))
  else if (sort === 'chunks') out.sort((a, b) => b.chunk_count - a.chunk_count)
  else out.sort((a, b) => wikiTime(b).localeCompare(wikiTime(a)))
  return out
}

export const useKbStore = defineStore('kb', {
  state: () => ({
    group: 'mine' as KbGroup,
    prevGroup: 'mine' as KbGroup,        // 离开设置后返回的组
    docs: [] as DocListItem[],
    folders: [] as KbFolder[],           // 记录/收藏文件夹（名称+颜色，作者层本地）
    notes: {} as Record<string, string>, // 条目备注：`${group}:${key}` → 文本
    selectedId: '' as string,
    current: null as DocOut | null,
    editing: false,
    dirty: false,
    saving: false,
    // 记录文件夹导航：null = 未进入文件夹（中栏给引导）；REC_ALL = 已发布/未发布总览；
    // '' = 未归类；其余为文件夹 id
    recFolder: null as string | null,
    // 发布态：'all' = 文件夹内同时展示已发布与草稿（总览），'pub'/'priv' 只在该状态下过滤
    recState: 'all' as 'pub' | 'priv' | 'all',
    wikiDocs: [] as WikiDoc[],
    wikiSel: '' as string,               // 选中词条 id（真实子目录下同名文件可能重复，不能再用 name 做键）
    wikiFolders: [] as FolderNode[],
    wikiFolder: null as string | null,
    wikiEntries: [] as WikiEntry[],      // 整理后词条（title + content），按 wiki_title 匹配
    // “不是我写的”收藏：由后端扫描 collect 目录返回，前端不硬编码
    collects: [] as CollectFile[],
    collectsLoading: false,
    collectFolders: [] as FolderNode[],
    collectFolder: null as string | null,
    collectFilter: 'all' as string,
    selectedCollect: null as CollectFile | null,   // 中栏预览选中的收藏文件（左栏点击/中栏网格共用）
    collectIngesting: [] as string[],              // 正在摄入 LLMwiki 的收集文件 path（驱动「摄入中」状态流转）
    // 拖拽源（中栏条目 → 左栏文件夹）：记录/收集/wiki 三组共用同一份状态，避免各栏各自维护
    drag: null as { group: 'mine' | 'other' | 'wiki'; key: string } | null,
    pendingInsert: null as string | null,          // 右栏「推荐」请求插入到编辑器的引用文本
    // 动态域（P1 组织层）：域列表 + 切换器选择 + 候选建议
    domains: [] as DomainItem[],
    domainSel: '' as string,                       // ''=全部；DOMAIN_NONE=未归类；其他=主域名称
    domainCandidates: [] as DomainCandidate[],
    // 中栏浏览器三组各自的工具状态（不持久化：刷新后回到默认排序即可）
    browse: {
      mine: { q: '', sort: 'time', view: 'list' },
      other: { q: '', sort: 'name', view: 'list' },
      wiki: { q: '', sort: 'time', view: 'list' },
    } as Record<BrowseGroup, BrowsePref>,
  }),
  getters: {
    minePublic: (s) => s.docs.filter((d) => d.public),
    minePrivate: (s) => s.docs.filter((d) => !d.public),
    selected: (s) => s.current,
    // 按当前域选择过滤条目（客户端过滤：documents 列表已含 domain 字段）
    domainDocs: (s): DocListItem[] => byDomain(s.docs, s.domainSel),
    // 仅已采纳且未废弃的域进入切换器；候选域另作建议展示
    activeDomains: (s) => s.domains.filter((d) => d.lifecycle === 'active'),
    // 仅「真实文件夹」的 id：总览哨兵与未归类都返回 ''，供「新建 / 上传」落点使用
    recFolderId: (s): string => (s.recFolder && s.recFolder !== REC_ALL ? s.recFolder : ''),
    // 当前记录文件夹 + 当前发布状态下的条目（中栏浏览器数据源：过滤 + 排序都在这里做，
    // 顶栏只负责改 browse，列表体只负责渲染）
    recFolderDocs: (s): DocListItem[] => {
      if (s.recFolder === null) return []
      const folder = s.recFolder
      const { q, sort } = s.browse.mine
      const kw = q.trim().toLowerCase()
      const arr = byDomain(s.docs, s.domainSel).filter((d) => {
        // 'all' = 文件夹内两态总览（左栏不再按发布态分区，用户要「一眼看全」）
        if (s.recState !== 'all' && d.public !== (s.recState === 'pub')) return false
        if (folder === REC_ALL) return true          // 总览大文件夹：跨所有文件夹聚合
        const f = d.folder || ''
        // 未归类：空值，或删文件夹后残留的历史 id（都视为未归类，保证每个条目都能被点开）
        return folder === ''
          ? (!f || !s.folders.some((x) => x.id === f))
          : f === folder
      })
      return sortDocs(arr.filter((d) => kwMatch([d.title, d.category, ...d.tags], kw)), sort)
    },
    collectFolderDocs: (s): CollectFile[] => {
      if (s.collectFolder === null) return []
      const { q, sort } = s.browse.other
      const kw = q.trim().toLowerCase()
      const arr = s.collects.filter((c) => (c.folder || '') === s.collectFolder)
      const filtered = s.collectFilter === 'all' ? arr : arr.filter((c) => c.format === s.collectFilter)
      return sortFiles(filtered.filter((c) => kwMatch([c.name], kw)), sort)
    },
    wikiFolderDocs: (s): WikiDoc[] => {
      if (s.wikiFolder === null) return []
      const { q, sort } = s.browse.wiki
      const kw = q.trim().toLowerCase()
      const arr = s.wikiDocs.filter((w) => (w.folder || '') === s.wikiFolder)
      return sortWikis(arr.filter((w) => kwMatch([w.name, w.wiki_title], kw)), sort)
    },
  },
  actions: {
    async loadDocs() {
      try { this.docs = await kbApi.list() } catch { this.docs = [] }
      if (this.selectedId) await this.openDoc(this.selectedId)
    },
    // ---- 文件夹（作者层本地持久化，文档归属存后端 folder 字段）----
    loadFolders() {
      try {
        const f = JSON.parse(localStorage.getItem(LS_FOLDERS) || '[]')
        this.folders = Array.isArray(f) ? f : []
      } catch { this.folders = [] }
    },
    saveFolders() {
      try { localStorage.setItem(LS_FOLDERS, JSON.stringify(this.folders)) } catch { /* ignore */ }
    },
    createFolder(name: string, color: string, parentId = '') {
      this.folders.push({
        id: `fd-${Date.now().toString(36)}`,
        name: name.trim() || '新建文件夹',
        color,
        // 空串表示根级；不写 undefined，持久化后 JSON 更干净
        parentId: parentId || undefined,
      })
      this.saveFolders()
    },
    removeFolder(id: string) {
      const gone = this.folders.find((f) => f.id === id)
      // 子文件夹不陪葬：上提一层（父被删 → 变成根级），否则它们会失去父链而无法展示
      for (const f of this.folders) {
        if (f.parentId === id) f.parentId = gone?.parentId
      }
      this.folders = this.folders.filter((f) => f.id !== id)
      this.saveFolders()
      // 目录中的文档移回未分组
      for (const d of this.docs) if (d.folder === id) void this.moveDocFolder(d.id, '')
    },
    // ---- 条目备注（本地）----
    loadNotes() {
      try {
        const n = JSON.parse(localStorage.getItem(LS_NOTES) || '{}')
        this.notes = n && typeof n === 'object' ? n : {}
      } catch { this.notes = {} }
    },
    setNote(group: KbGroup, key: string, text: string) {
      const k = `${group}:${key}`
      if (text) this.notes[k] = text
      else delete this.notes[k]
      try { localStorage.setItem(LS_NOTES, JSON.stringify(this.notes)) } catch { /* ignore */ }
    },
    setFolderColor(id: string, color: string) {
      const f = this.folders.find((x) => x.id === id)
      if (f) { f.color = color; this.saveFolders() }
    },
    renameFolder(id: string, name: string) {
      const f = this.folders.find((x) => x.id === id)
      if (f) { f.name = name.trim() || f.name; this.saveFolders() }
    },
    // 把文档拖入/移出文件夹：更新后端 folder 字段（经 doc_meta 持久化）
    async moveDocFolder(docId: string, folder: string): Promise<boolean> {
      try {
        const doc = await kbApi.get(docId)
        await kbApi.update(docId, {
          kind: doc.kind, title: doc.title, content: doc.content,
          content_type: doc.content_type, tags: doc.tags, category: doc.category,
          public: doc.public, version: doc.version, folder,
          doc_meta: doc.doc_meta,
          // 域归属与链接是用户意图，搬动文件夹时必须原样回传，否则被后端清空
          domain: doc.domain || '', domains: doc.domains || [], related: doc.related || [],
        })
        if (this.current && this.current.id === docId) this.current.folder = folder
        await this.loadDocs()
        return true
      } catch { return false }
    },
    // ---- 动态域（P1 组织层）：域是作者整理视图，切换器只做客户端过滤 ----
    async loadDomains() {
      try { this.domains = await domainApi.list() } catch { this.domains = [] }
    },
    // 域发现候选（P3 填充；未达门槛时后端返回空）
    async loadDomainSuggestions() {
      try { this.domainCandidates = (await domainApi.suggest()).candidates }
      catch { this.domainCandidates = [] }
    },
    // 显式触发一次域发现（默认零 token、三重节流；返回状态供 UI 提示）
    async runDiscovery(force = false) {
      const r = await domainApi.discover(force)
      await Promise.all([this.loadDomainSuggestions(), this.loadDomains()])
      return r
    },
    setDomain(v: string) { this.domainSel = v },
    // 建域（用户动作 → 落事实源），成功后刷新并切到新域
    async createDomain(name: string, color = '') {
      const d = await domainApi.create({ name: name.trim(), color })
      await this.loadDomains()
      this.domainSel = d.name
      return d
    },
    // 采纳一个候选域：走后端 adopt（沿用候选 id 落事实源，成员提升为人工归属）
    async adoptCandidate(c: DomainCandidate) {
      const d = await domainApi.adopt(c.id)
      await Promise.all([this.loadDomains(), this.loadDocs()])
      this.domainSel = d.name
      this.domainCandidates = this.domainCandidates.filter((x) => x.id !== c.id)
      return d
    },
    // 把某条目归入当前选中的域（写回 frontmatter）
    async assignDocDomain(docId: string, domain: string) {
      await domainApi.assign(docId, { domain, domains: [] })
      await this.loadDocs()
    },
    // 删域：事实源与派生缓存移除，条目的 frontmatter 归属由用户另行调整
    async removeDomain(id: string, name: string) {
      await domainApi.remove(id)
      if (this.domainSel === name) this.domainSel = ''
      await this.loadDomains()
    },
    // 列表删除文档
    async removeDoc(id: string) {
      try { await kbApi.remove(id) } catch { /* ignore */ }
      if (this.selectedId === id) { this.current = null; this.selectedId = '' }
      await this.loadDocs()
    },
    async openDoc(id: string) {
      const seq = ++openDocSeq
      this.selectedId = id
      this.editing = true                 // 打开即进入 Vditor 所见即所得编辑
      try {
        const doc = await kbApi.get(id)
        if (seq === openDocSeq) { this.current = doc; this.dirty = false }
      } catch { /* ignore */ }
    },
    setEditing(v: boolean) {
      this.editing = v
    },
    createDraft(folder = '') {
      this.group = 'mine'
      this.selectedId = ''
      this.editing = true
      this.current = {
        id: '', kind: 'note', title: '', content_type: 'article', tags: [],
        category: '', public: false, source: 'local', created_at: '',
        updated_at: '', excerpt: '', content: '', version: 0, doc_meta: {},
        folder,
        // 新建草稿默认归属当前选中的域（便于「在域内新建」），未归类时不指定
        domain: this.domainSel && this.domainSel !== DOMAIN_NONE ? this.domainSel : '',
        domains: [], related: [],
      }
      this.dirty = true
    },
    async save() {
      if (!this.current || !this.dirty) return
      const ui = useUiStore()
      this.saving = true
      try {
        const c = this.current
        // T26 需求⑤：新建草稿标题为空时后端校验 min_length=1 直接 422，保存会静默失败
        // （异常此前未捕获、无任何提示，表现为「编辑器不可用」）。空标题自动落「未命名」，
        // 支持「先写内容、后补标题」的工作流。
        const title = c.title.trim() || '未命名'
        const payload = {
          kind: c.kind, title, content: c.content,
          content_type: c.content_type, tags: c.tags, category: c.category,
          public: c.public, version: c.version,
          // 文件夹归属必须随保存回传：后端以 payload.folder 覆盖 doc_meta.folder，
          // 缺省会被置空 → 已归档记录保存后悄悄「跑回」未归类
          folder: c.folder || '',
          doc_meta: c.doc_meta,
          // 域归属与链接是用户意图，随正文一并落事实源（缺失会被后端置空）
          domain: c.domain || '', domains: c.domains || [], related: c.related || [],
        }
        const d = c.id ? await kbApi.update(c.id, payload) : await kbApi.create(payload)
        this.current = d
        this.editing = false
        this.dirty = false
        await this.loadDocs()
      } catch (e) {
        // T26 需求⑤：保存失败必须可见可重试——保持 dirty/editing，弹 toast 说明原因
        const msg = e instanceof Error ? e.message : String(e)
        ui.toast(`保存失败：${msg.slice(0, 80)}`)
      } finally { this.saving = false }
    },
    async togglePublic() {
      if (!this.current) return
      this.current.public = !this.current.public
      this.markDirty()
    },
    async removeCurrent() {
      if (!this.current || !this.current.id) return
      await kbApi.remove(this.current.id)
      this.current = null
      this.selectedId = ''
      this.dirty = false
      await this.loadDocs()
    },
    markDirty() {
      this.dirty = true
    },
    async loadWiki() {
      try { this.wikiDocs = await wikiApi.docs() } catch { this.wikiDocs = [] }
    },
    async loadWikiEntries() {
      try { this.wikiEntries = await wikiApi.wiki() } catch { this.wikiEntries = [] }
    },
    async reingestWiki(docId: string) {
      await wikiApi.reingest(docId)
      await Promise.all([this.loadWiki(), this.loadWikiEntries()])
    },
    // 阶段 2：用户确认后 LLM 编译词条（成功后再刷新列表与词条层）
    async compileWiki(docId: string, force = false) {
      const r = await wikiApi.compile(docId, force)
      await Promise.all([this.loadWiki(), this.loadWikiEntries()])
      return r
    },
    async compileWikiMany(docIds: string[]) {
      const r = await wikiApi.compileMany(docIds)
      await Promise.all([this.loadWiki(), this.loadWikiEntries()])
      return r
    },
    async removeWiki(docId: string) {
      await wikiApi.remove(docId)
      if (this.wikiSel === docId) this.wikiSel = ''
      await Promise.all([this.loadWiki(), this.loadWikiEntries(), this.loadWikiFolders()])
    },
    async loadCollects() {
      if (this.collectsLoading) return
      this.collectsLoading = true
      try { this.collects = await collectApi.list() } catch { this.collects = [] }
      finally { this.collectsLoading = false }
    },
    // ---- 文件夹（真实子目录）：收集 / LLMwiki 由后端递归扫描，记录为本地文件夹元数据 ----
    async loadCollectFolders() {
      try { this.collectFolders = await collectApi.folders() } catch { this.collectFolders = [] }
    },
    async loadWikiFolders() {
      try { this.wikiFolders = await wikiApi.folders() } catch { this.wikiFolders = [] }
    },
    // 建目录：失败原因（重名 / 非法字符）以字符串返回，供调用方 toast
    // parent 为父目录相对路径（空=根）：右键子文件夹创建时直接落在目标下
    async createCollectFolder(name: string, parent = ''): Promise<string> {
      try { await collectApi.createFolder(name, parent); await this.loadCollectFolders(); return '' }
      catch (e) { return e instanceof Error ? e.message : '新建失败' }
    },
    async deleteCollectFolder(path: string): Promise<string> {
      try { await collectApi.deleteFolder(path); await this.loadCollectFolders(); return '' }
      catch (e) { return e instanceof Error ? e.message : '删除失败' }
    },
    // 真实目录重命名：后端改名后路径前缀会变，选中项若在其子树里要跟着改，否则中栏会指向旧路径
    async renameCollectFolder(path: string, name: string): Promise<string> {
      try {
        const r = await collectApi.renameFolder(path, name)
        const cur = this.collectFolder
        if (cur && (cur === path || cur.startsWith(path + '/'))) {
          this.collectFolder = r.path + cur.slice(path.length)
        }
        await Promise.all([this.loadCollects(), this.loadCollectFolders()])
        return ''
      } catch (e) { return e instanceof Error ? e.message : '重命名失败' }
    },
    async createWikiFolder(name: string, parent = ''): Promise<string> {
      try { await wikiApi.createFolder(name, parent); await this.loadWikiFolders(); return '' }
      catch (e) { return e instanceof Error ? e.message : '新建失败' }
    },
    async deleteWikiFolder(path: string): Promise<string> {
      try { await wikiApi.deleteFolder(path); await this.loadWikiFolders(); return '' }
      catch (e) { return e instanceof Error ? e.message : '删除失败' }
    },
    // 词条目录重命名：doc_id 由绝对路径派生，后端会迁移派生索引并返回新前缀
    async renameWikiFolder(path: string, name: string): Promise<string> {
      try {
        const r = await wikiApi.renameFolder(path, name)
        const cur = this.wikiFolder
        if (cur && (cur === path || cur.startsWith(path + '/'))) {
          this.wikiFolder = r.path + cur.slice(path.length)
        }
        await Promise.all([this.loadWiki(), this.loadWikiFolders()])
        return ''
      } catch (e) { return e instanceof Error ? e.message : '重命名失败' }
    },
    // 拖动收集文件到文件夹：path 会因重名而被后端改写，选中项需跟随新路径
    async moveCollect(path: string, folder: string): Promise<boolean> {
      try {
        const r = await collectApi.move(path, folder)
        await Promise.all([this.loadCollects(), this.loadCollectFolders()])
        if (this.selectedCollect && this.selectedCollect.path === path) {
          this.selectedCollect = this.collects.find((c) => c.path === r.path) || null
        }
        return true
      } catch { return false }
    },
    // 拖动词条到文件夹：落盘路径变化 → doc_id 变化，选中项与列表同步刷新
    async moveWiki(docId: string, folder: string): Promise<boolean> {
      try {
        const r = await wikiApi.move(docId, folder)
        if (this.wikiSel === docId) this.wikiSel = r.id
        await Promise.all([this.loadWiki(), this.loadWikiFolders()])
        return true
      } catch { return false }
    },
    // ---- 三级导航：左栏点文件夹 → 中栏浏览器 → 点条目进二级页 ----
    // state 默认 'all'：文件夹内「已发布 + 草稿」一次看全（第58轮取消左栏重复分区）
    openRecFolder(folder: string, state: 'pub' | 'priv' | 'all' = 'all') {
      this.group = 'mine'
      this.recFolder = folder
      this.recState = state
      this.current = null
      this.selectedId = ''
      this.editing = false
      this.dirty = false
    },
    // 总览大文件夹（已发布 / 未发布）：跨所有文件夹聚合，没有「新建」落点
    openRecAll(state: 'pub' | 'priv') {
      this.openRecFolder(REC_ALL, state)
    },
    closeDoc() {
      this.current = null
      this.selectedId = ''
      this.editing = false
      this.dirty = false
    },
    openCollectFolder(path: string) {
      this.group = 'other'
      this.collectFolder = path
      this.selectedCollect = null
    },
    openWikiFolder(path: string) {
      this.group = 'wiki'
      this.wikiFolder = path
      this.wikiSel = ''
    },
    // 拖拽源只存「组 + key」，左栏按 key 找到落点后交给对应 move 动作
    startDrag(group: 'mine' | 'other' | 'wiki', key: string) { this.drag = { group, key } },
    clearDrag() { this.drag = null },
    selectWiki(id: string) { this.wikiSel = id },
    setGroup(g: KbGroup) {
      this.group = g
      if (g === 'wiki') {
        void this.loadWiki(); void this.loadWikiEntries(); void this.loadWikiFolders()
        if (this.wikiFolder === null) this.wikiFolder = ''
      }
      if (g === 'other') {
        void this.loadCollects(); void this.loadCollectFolders()
        if (this.collectFolder === null) this.collectFolder = ''
      } else {
        this.selectedCollect = null
      }
      if (g === 'mine' && this.recFolder === null) this.recFolder = ''
    },
    // 设置作为知识库的第四个分组：进入 / 离开 / 再点一次设置切换
    openSettings() {
      if (this.group !== 'settings') this.prevGroup = this.group
      this.group = 'settings'
    },
    closeSettings() {
      this.group = this.prevGroup && this.prevGroup !== 'settings' ? this.prevGroup : 'mine'
    },
    toggleSettings() {
      if (this.group === 'settings') this.closeSettings()
      else this.openSettings()
    },
    setCollectFilter(f: string) { this.collectFilter = f },
    // 中栏顶栏 → 浏览器数据源：三组独立记忆，切换文件夹/切回该组时保持用户上次的选择
    setBrowseQ(group: BrowseGroup, q: string) { this.browse[group].q = q },
    setBrowseSort(group: BrowseGroup, sort: BrowseSort) { this.browse[group].sort = sort },
    setBrowseView(group: BrowseGroup, view: BrowseView) { this.browse[group].view = view },
    // 从中栏/左栏选中某收藏文件，驱动中栏预览；null=取消选择
    selectCollect(c: CollectFile | null) { this.selectedCollect = c },
    // 批量上传收集文件（多文件，逐个上传，串行避免写库竞态）；folder = 目标文件夹相对路径
    async uploadCollectFiles(files: File[], folder = '') {
      const ok: string[] = []
      const fail: string[] = []
      for (const f of files) {
        try { await collectApi.upload(f, folder); ok.push(f.name) }
        catch { fail.push(f.name) }
      }
      await Promise.all([this.loadCollects(), this.loadCollectFolders()])
      return { ok, fail }
    },
    // 批量摄入收集文件进 LLMwiki：标为「摄入中」→ 逐个摄入 → 刷新双轨状态
    async ingestCollectFiles(paths: string[]) {
      this.collectIngesting = [...new Set([...this.collectIngesting, ...paths])]
      const ok: { name: string; wiki_title: string; chunk_count: number }[] = []
      const fail: string[] = []
      for (const p of paths) {
        try {
          const r = await collectApi.importToWiki(p)
          ok.push({ name: p, wiki_title: r.wiki_title, chunk_count: r.chunk_count })
        } catch { fail.push(p) }
        this.collectIngesting = this.collectIngesting.filter((x) => x !== p)
      }
      await Promise.all([this.loadCollects(), this.loadCollectFolders(), this.loadWiki(), this.loadWikiFolders()])
      return { ok, fail }
    },
    // 右栏「推荐」→ 编辑器：请求插入引用文本（EditorVditor 消费后清除）
    requestInsert(text: string) { this.pendingInsert = text },
    clearPendingInsert() { this.pendingInsert = null },
  },
})