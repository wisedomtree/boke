import { defineStore } from 'pinia'
import { blogApi } from '@/api/blog'
import { searchApi } from '@/api/search'
import type { BlogMeta, BlogPost, DocListItem, SearchHit } from '@/api/types'

// T28⑦：openPost 竞态守卫——快速连点文章时旧慢响应不得覆盖新状态
let openPostSeq = 0

export const useBlogStore = defineStore('blog', {
  state: () => ({
    meta: null as BlogMeta | null,
    items: [] as DocListItem[],
    total: 0,
    page: 1,
    pageSize: 6,
    loading: false,
    err: '',
    // 就地打开的文章详情（在博客中栏展示，右侧目录组件联动）
    currentPost: null as BlogPost | null,
    postLoading: false,
    // 筛选
    filterType: '全部' as string,
    filterCat: '' as string,
    filterTag: '' as string,
    query: '',
    searchHits: [] as SearchHit[],
    searching: false,
    // 第29轮 n3：loadMeta 幂等 inflight 守卫（widget 拆分后多组件并发挂载只发一次请求）
    _metaInflight: null as Promise<void> | null,
  }),
  getters: {
    pages: (s) => Math.max(1, Math.ceil(s.total / s.pageSize)),
    contentTypes: (s) => s.meta?.content_types || {},
    categories: (s) => s.meta?.categories || [],
    tags: (s) => s.meta?.tags || [],
    recent: (s) => s.meta?.recent || [],
  },
  actions: {
    async loadMeta() {
      // 第29轮 n3：并发去重——8 个 widget 独立挂载各自调用，这里保证只发一次 /api/blog/meta
      if (this._metaInflight) return this._metaInflight
      this._metaInflight = (async () => {
        try { this.meta = await blogApi.meta() } catch { /* 前端可空态兜底 */ }
        this._metaInflight = null
      })()
      return this._metaInflight
    },
    async load() {
      const map: Record<string, string | undefined> = {
        '全部': undefined, '文章': 'article', '项目': 'project', '视频': 'video', '音乐': 'music', '链接': 'link',
      }
      this.loading = true
      this.err = ''
      try {
        const r = await blogApi.posts({
          content_type: map[this.filterType],
          category: this.filterCat || undefined,
          tag: this.filterTag || undefined,
          q: this.query || undefined,
          page: this.page,
          page_size: this.pageSize,
        })
        this.items = r.items
        this.total = r.total
      } catch (e) {
        this.err = (e as Error).message
        this.items = []
        this.total = 0
      } finally {
        this.loading = false
      }
    },
    setType(t: string) { this.filterType = t; this.page = 1; this.load() },
    setCat(c: string) { this.filterCat = c; this.page = 1; this.load() },
    setTag(t: string) { this.filterTag = this.filterTag === t ? '' : t; this.page = 1; this.load() },
    setQuery(q: string) { this.query = q; this.page = 1; this.load() },
    goPage(p: number) { if (p >= 1 && p <= this.pages) { this.page = p; this.load() } },
    // 就地打开文章：仅异步拉取目标文章，更新中栏详情与右侧目录（只更新需要的部分）
    async openPost(id: string) {
      const seq = ++openPostSeq
      this.postLoading = true
      try {
        const post = await blogApi.post(id)
        if (seq === openPostSeq) this.currentPost = post
      } catch {
        if (seq === openPostSeq) this.currentPost = null
      } finally {
        if (seq === openPostSeq) this.postLoading = false
      }
    },
    closePost() {
      this.currentPost = null
      this.postLoading = false
    },
    async search(q: string) {
      this.searching = true
      try {
        const r = await searchApi.unified(q, 'unified')
        this.searchHits = r.hits
      } catch { this.searchHits = [] } finally { this.searching = false }
    },
  },
})