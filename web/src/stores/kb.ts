import { defineStore } from 'pinia'
import { kbApi } from '@/api/kb'
import { collectApi } from '@/api/collect'
import { wikiApi, type WikiEntry } from '@/api/llmwiki'
import { useUiStore } from '@/stores/ui'
import type { CollectFile, DocListItem, DocOut, WikiDoc } from '@/api/types'

export type KbGroup = 'mine' | 'other' | 'wiki' | 'settings'

export interface KbFolder { id: string; name: string; color: string }

const LS_FOLDERS = 'boke-kb-folders'

// T28⑦：openDoc 竞态守卫——快速切换文档时旧慢响应不得覆盖新状态
let openDocSeq = 0

export const useKbStore = defineStore('kb', {
  state: () => ({
    group: 'mine' as KbGroup,
    prevGroup: 'mine' as KbGroup,        // 离开设置后返回的组
    docs: [] as DocListItem[],
    folders: [] as KbFolder[],           // 记录/收藏文件夹（名称+颜色，作者层本地）
    selectedId: '' as string,
    current: null as DocOut | null,
    editing: false,
    dirty: false,
    saving: false,
    wikiDocs: [] as WikiDoc[],
    wikiSel: '' as string,
    wikiEntries: [] as WikiEntry[],      // 整理后词条（title + content），按 wiki_title 匹配
    // “不是我写的”收藏：由后端扫描 collect 目录返回，前端不硬编码
    collects: [] as CollectFile[],
    collectsLoading: false,
    collectFilter: 'all' as string,
    selectedCollect: null as CollectFile | null,   // 中栏预览选中的收藏文件（左栏点击/中栏网格共用）
    collectIngesting: [] as string[],              // 正在摄入 LLMwiki 的收集文件 path（驱动「摄入中」状态流转）
    pendingInsert: null as string | null,          // 右栏「推荐」请求插入到编辑器的引用文本
  }),
  getters: {
    minePublic: (s) => s.docs.filter((d) => d.public),
    minePrivate: (s) => s.docs.filter((d) => !d.public),
    selected: (s) => s.current,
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
    createFolder(name: string, color: string) {
      this.folders.push({ id: `fd-${Date.now().toString(36)}`, name: name.trim() || '新建文件夹', color })
      this.saveFolders()
    },
    removeFolder(id: string) {
      this.folders = this.folders.filter((f) => f.id !== id)
      this.saveFolders()
      // 目录中的文档移回未分组
      for (const d of this.docs) if (d.folder === id) void this.moveDocFolder(d.id, '')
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
    async moveDocFolder(docId: string, folder: string) {
      try {
        const doc = await kbApi.get(docId)
        await kbApi.update(docId, {
          kind: doc.kind, title: doc.title, content: doc.content,
          content_type: doc.content_type, tags: doc.tags, category: doc.category,
          public: doc.public, version: doc.version, folder,
          doc_meta: doc.doc_meta,
        })
        if (this.current && this.current.id === docId) this.current.folder = folder
        await this.loadDocs()
      } catch { /* 后端离线时保持现状 */ }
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
    createDraft() {
      this.group = 'mine'
      this.selectedId = ''
      this.editing = true
      this.current = {
        id: '', kind: 'note', title: '', content_type: 'article', tags: [],
        category: '', public: false, source: 'local', created_at: '',
        updated_at: '', excerpt: '', content: '', version: 0, doc_meta: {},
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
          doc_meta: c.doc_meta,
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
      const d = this.wikiDocs.find((w) => w.id === docId)
      await wikiApi.remove(docId)
      if (d && this.wikiSel === d.name) this.wikiSel = ''
      await Promise.all([this.loadWiki(), this.loadWikiEntries()])
    },
    async loadCollects() {
      if (this.collectsLoading) return
      this.collectsLoading = true
      try { this.collects = await collectApi.list() } catch { this.collects = [] }
      finally { this.collectsLoading = false }
    },
    selectWiki(name: string) { this.wikiSel = name },
    setGroup(g: KbGroup) {
      this.group = g
      if (g === 'wiki') { this.loadWiki(); this.loadWikiEntries() }
      if (g === 'other') this.loadCollects()
      else this.selectedCollect = null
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
    // 从中栏/左栏选中某收藏文件，驱动中栏预览；null=取消选择
    selectCollect(c: CollectFile | null) { this.selectedCollect = c },
    // 批量上传收集文件（多文件，逐个上传，串行避免写库竞态）
    async uploadCollectFiles(files: File[]) {
      const ok: string[] = []
      const fail: string[] = []
      for (const f of files) {
        try { await collectApi.upload(f); ok.push(f.name) }
        catch { fail.push(f.name) }
      }
      await this.loadCollects()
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
      await this.loadCollects()
      return { ok, fail }
    },
    // 右栏「推荐」→ 编辑器：请求插入引用文本（EditorVditor 消费后清除）
    requestInsert(text: string) { this.pendingInsert = text },
    clearPendingInsert() { this.pendingInsert = null },
  },
})