<script setup lang="ts">
// 分类 / 标签 / 内容形态的共用详情（第72轮）：左侧分布，右侧该条目的最近文章。
// 三个组件只有「数据字段 + 过滤参数 + 文案」不同，共用一份主从结构，避免三份实现漂移。
// 数据口径：/api/blog/stats 为公开聚合（全量、不截断）；文章列表按 category/tag/content_type 过滤。
// 「回首页筛选」是显式动作：先关面板、回首页，再设置筛选；不静默改变用户当前列表。
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import { blogApi } from '@/api/blog'
import { useWidgetDetail } from '@/composables/useWidgetDetail'
import type { BlogStats, DocListItem } from '@/api/types'
import Icon from '@/components/Ui/Icon'

type Kind = 'cat' | 'tag' | 'type'
const props = defineProps<{ kind: Kind }>()

const blog = useBlogStore()
const ui = useUiStore()

const META: Record<Kind, { title: string; tip: string; unit: string; glyph: (key: string) => string }> = {
  cat: { title: '分类', unit: '个分类', tip: '按公开文章聚合 · 选择左侧分类查看文章', glyph: () => '▤' },
  tag: { title: '标签', unit: '个标签', tip: '按公开文章聚合 · 选择左侧标签查看文章', glyph: () => '#' },
  type: { title: '内容形态', unit: '种形态', tip: '按公开文章聚合 · 形态清单在设置中编辑', glyph: () => '◇' },
}
const meta = computed(() => META[props.kind])

const TYPE_LABEL: Record<string, string> = {
  article: '文章', project: '项目', video: '视频', music: '音乐', link: '链接',
}
const TYPE_ICO: Record<string, string> = {
  article: '📘', project: '🚀', video: '🎬', music: '🎵', link: '🔗',
}
const typeName = (k: string): string => TYPE_LABEL[k] || k
const fmtWords = (n: number | undefined): string => {
  const v = n ?? 0
  return v >= 1000 ? (v / 1000).toFixed(1) + 'k' : String(v)
}
const short = (s: string): string => (s || '').slice(5, 10)

// 与 StatsWidget 共用 60s 缓存键，避免同一面板内重复扫文件
const { data, loading, error, forbidden, reload } = useWidgetDetail<BlogStats>(
  'blog:stats',
  (signal) => blogApi.stats({ signal }),
)

interface Row { key: string; label: string; posts: number; words: number; pct: number; ico: string }

const kw = ref('')
const sortBy = ref<'posts' | 'name'>('posts')
const selectedKey = ref('')

const rows = computed<Row[]>(() => {
  const s = data.value
  if (!s) return []
  const src = props.kind === 'cat' ? s.categories : props.kind === 'tag' ? s.tags : s.types
  const list = src.map((r) => ({
    key: r.k,
    label: props.kind === 'type' ? typeName(r.k) : r.k,
    posts: r.posts,
    words: r.words,
    pct: Math.round((r.posts / Math.max(1, s.total_posts)) * 1000) / 10,
    ico: props.kind === 'type' ? (TYPE_ICO[r.k] || '◇') : meta.value.glyph(r.k),
  }))
  return list.sort((a, b) => sortBy.value === 'posts'
    ? b.posts - a.posts || a.label.localeCompare(b.label, 'zh')
    : a.label.localeCompare(b.label, 'zh'))
})
const filtered = computed(() => {
  const q = kw.value.trim().toLowerCase()
  return q ? rows.value.filter((r) => r.label.toLowerCase().includes(q)) : rows.value
})
const maxPosts = computed(() => Math.max(1, ...rows.value.map((r) => r.posts)))

const selected = computed<Row | null>(() => rows.value.find((r) => r.key === selectedKey.value) ?? null)

// 默认选中第一项；数据刷新后若选中项消失则回落，避免右栏永久空白
watch(rows, (list) => {
  if (!list.length) { selectedKey.value = ''; return }
  if (!list.some((r) => r.key === selectedKey.value)) selectedKey.value = list[0].key
}, { immediate: true })

// ---- 右侧文章列表：选中切换即取消上一次请求，会话内按条目缓存 ----
const arts = ref<DocListItem[] | null>(null)
const aLoading = ref(false)
const aError = ref('')
let aCtrl: AbortController | null = null
const aCache = new Map<string, DocListItem[]>()

function paramsFor(key: string): Record<string, string> {
  if (props.kind === 'cat') return { category: key }
  if (props.kind === 'tag') return { tag: key }
  return { content_type: key }
}

async function loadArticles(key: string): Promise<void> {
  aCtrl?.abort()
  if (!key) { arts.value = null; aLoading.value = false; aError.value = ''; return }
  const ck = props.kind + ':' + key
  const cached = aCache.get(ck)
  if (cached) { arts.value = cached; aLoading.value = false; aError.value = ''; return }
  const ctrl = new AbortController()
  aCtrl = ctrl
  aLoading.value = true
  aError.value = ''
  arts.value = null
  try {
    const r = await blogApi.posts({ ...paramsFor(key), page_size: 20 }, { signal: ctrl.signal })
    if (ctrl.signal.aborted) return
    aCache.set(ck, r.items)
    arts.value = r.items
  } catch {
    if (!ctrl.signal.aborted) aError.value = '文章加载失败'
  } finally {
    if (aCtrl === ctrl) aLoading.value = false
  }
}
watch(selectedKey, (k) => { void loadArticles(k) }, { immediate: true })

function openArticle(id: string): void {
  ui.closeWidgetPopup()
  void nextTick(() => { void blog.openPost(id) })
}

// 回首页并设置筛选：已处于同一筛选时不再调用（setTag 是切换语义，重复会取消）
function applyHome(): void {
  const sel = selected.value
  if (!sel) return
  ui.closeWidgetPopup()
  ui.setBlogView('home')
  if (props.kind === 'cat') {
    if (blog.filterCat !== sel.key) blog.setCat(sel.key)
  } else if (props.kind === 'tag') {
    if (blog.filterTag !== sel.key) blog.setTag(sel.key)
  } else if (blog.filterType !== sel.label) {
    blog.setType(sel.label)
  }
}

onBeforeUnmount(() => aCtrl?.abort())
</script>

<template>
  <div class="gd">
    <header class="gd-head">
      <div>
        <h2>{{ meta.title }}</h2>
        <p>{{ meta.tip }}</p>
      </div>
      <button class="gd-btn" type="button" title="重新获取" @click="reload()">
        <Icon name="repeat" :size="11" />刷新
      </button>
    </header>

    <div v-if="loading && !data" class="gd-skel" aria-busy="true">
      <i v-for="n in 6" :key="n" />
    </div>
    <div v-else-if="error || forbidden" class="gd-state">
      <p>{{ forbidden ? '登录后可查看' : '数据加载失败' }}</p>
      <button class="gd-btn" type="button" @click="reload()">重试</button>
    </div>

    <div v-else-if="data" class="gd-body">
      <aside class="gd-side" aria-label="分布列表">
        <div class="gd-kpis">
          <div><b>{{ rows.length }}</b><span>{{ meta.unit }}</span></div>
          <div><b>{{ data.total_posts }}</b><span>公开文章</span></div>
          <div><b>{{ fmtWords(data.total_words) }}</b><span>总字数</span></div>
        </div>

        <div class="gd-tools">
          <input v-model="kw" type="search" placeholder="搜索名称…" aria-label="搜索" />
          <button type="button" class="gd-sort" @click="sortBy = sortBy === 'posts' ? 'name' : 'posts'">
            {{ sortBy === 'posts' ? '按篇数' : '按名称' }}
          </button>
        </div>

        <ul class="gd-items">
          <li v-for="r in filtered" :key="r.key">
            <button type="button" class="gd-item" :class="{ on: r.key === selectedKey }"
              @click="selectedKey = r.key">
              <span class="gd-glyph">{{ r.ico }}</span>
              <span class="gd-main">
                <span class="gd-label">{{ r.label }}</span>
                <span class="gd-nums">{{ r.posts }} 篇 · {{ fmtWords(r.words) }} 字</span>
                <span class="gd-track"><i :style="{ width: Math.max(2, Math.round(r.posts / maxPosts * 100)) + '%' }" /></span>
              </span>
              <span class="gd-pct">{{ r.pct }}%</span>
            </button>
          </li>
        </ul>
        <p v-if="!filtered.length" class="gd-none">
          {{ rows.length ? '没有匹配的名称' : '还没有公开文章' }}
        </p>
      </aside>

      <section class="gd-panel" aria-label="条目文章">
        <template v-if="selected">
          <div class="gd-panel-h">
            <div>
              <h3>{{ selected.label }}</h3>
              <p>{{ selected.posts }} 篇 · {{ fmtWords(selected.words) }} 字 · 占全站 {{ selected.pct }}%</p>
            </div>
            <button class="gd-btn" type="button" @click="applyHome">回首页筛选</button>
          </div>

          <div v-if="aLoading" class="gd-skel" aria-busy="true"><i /><i /><i /><i /></div>
          <div v-else-if="aError" class="gd-state">
            <p>{{ aError }}</p>
            <button class="gd-btn" type="button" @click="loadArticles(selected.key)">重试</button>
          </div>
          <ul v-else-if="arts && arts.length" class="gd-arts">
            <li v-for="a in arts" :key="a.id">
              <button type="button" class="gd-art" @click="openArticle(a.id)">
                <span class="gd-art-main">
                  <span class="gd-art-title">{{ a.title }}</span>
                  <span class="gd-art-meta">{{ short(a.updated_at) }} · {{ typeName(a.content_type) }}
                    <template v-if="a.words"> · {{ fmtWords(a.words) }} 字</template>
                    <template v-if="a.category"> · {{ a.category }}</template>
                  </span>
                </span>
                <Icon name="arrow-r" :size="11" />
              </button>
            </li>
          </ul>
          <p v-else class="gd-none">该条目下暂无公开文章</p>
        </template>
        <p v-else class="gd-none">从左侧选择一项查看文章</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.gd{display:flex;flex-direction:column;gap:12px;min-height:100%}
.gd-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;
  padding-bottom:10px;border-bottom:1px solid var(--line)}
.gd-head h2{margin:0;font-size:16px;font-weight:800;color:var(--ink);letter-spacing:.2px}
.gd-head p{margin:4px 0 0;font-size:11px;color:var(--ink-3);line-height:1.5}
.gd-btn{display:inline-flex;align-items:center;gap:5px;padding:6px 10px;border:1px solid var(--line);
  border-radius:8px;background:transparent;color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;
  white-space:nowrap;transition:color var(--dur-fast),border-color var(--dur-fast)}
.gd-btn:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 40%,var(--line))}

.gd-body{display:grid;grid-template-columns:minmax(240px,320px) minmax(0,1fr);gap:12px;align-items:start}
.gd-side{display:flex;flex-direction:column;gap:10px;min-width:0}
.gd-kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.gd-kpis div{display:flex;flex-direction:column;gap:2px;padding:8px 10px;border-radius:9px;
  background:color-mix(in srgb,var(--ink) 4%,transparent)}
.gd-kpis b{font-size:18px;line-height:1.1;font-weight:800;color:var(--ink);font-variant-numeric:tabular-nums}
.gd-kpis span{font-size:10px;color:var(--ink-3)}
.gd-tools{display:flex;gap:6px}
.gd-tools input{flex:1;min-width:0;padding:6px 9px;border:1px solid var(--line);border-radius:8px;
  background:transparent;color:var(--ink);font-size:11.5px;outline:none}
.gd-tools input:focus{border-color:color-mix(in srgb,var(--brand) 45%,var(--line))}
.gd-sort{padding:6px 9px;border:1px solid var(--line);border-radius:8px;background:transparent;
  color:var(--ink-3);font-size:10.5px;font-weight:700;cursor:pointer;white-space:nowrap}
.gd-sort:hover{color:var(--brand)}

.gd-items{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:3px}
.gd-item{display:grid;grid-template-columns:20px minmax(0,1fr) auto;gap:8px;align-items:center;
  width:100%;padding:7px 8px;border:1px solid transparent;border-radius:9px;background:transparent;
  text-align:left;cursor:pointer;transition:background var(--dur-fast),border-color var(--dur-fast)}
.gd-item:hover{background:color-mix(in srgb,var(--ink) 4%,transparent)}
.gd-item.on{background:color-mix(in srgb,var(--brand) 9%,transparent);
  border-color:color-mix(in srgb,var(--brand) 28%,transparent)}
.gd-glyph{font-size:12px;color:var(--ink-3);text-align:center}
.gd-item.on .gd-glyph{color:var(--brand)}
.gd-main{display:flex;flex-direction:column;gap:3px;min-width:0}
.gd-label{font-size:12px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.gd-item.on .gd-label{color:var(--brand)}
.gd-nums{font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.gd-track{display:block;height:3px;border-radius:2px;background:color-mix(in srgb,var(--ink) 7%,transparent);overflow:hidden}
.gd-track i{display:block;height:100%;border-radius:2px;background:color-mix(in srgb,var(--brand) 70%,transparent)}
.gd-pct{font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums}

.gd-panel{padding:14px;border-radius:12px;border:1px solid var(--line);
  background:color-mix(in srgb,var(--ink) 2%,transparent);min-width:0}
.gd-panel-h{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;
  padding-bottom:10px;margin-bottom:8px;border-bottom:1px dashed var(--line)}
.gd-panel-h h3{margin:0;font-size:15px;font-weight:800;color:var(--ink)}
.gd-panel-h p{margin:3px 0 0;font-size:10.5px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.gd-arts{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:2px}
.gd-art{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:center;width:100%;
  padding:8px 6px;border:0;border-radius:8px;background:transparent;text-align:left;cursor:pointer;
  transition:background var(--dur-fast)}
.gd-art:hover{background:color-mix(in srgb,var(--ink) 4%,transparent)}
.gd-art-main{display:flex;flex-direction:column;gap:2px;min-width:0}
.gd-art-title{font-size:12.5px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.gd-art:hover .gd-art-title{color:var(--brand)}
.gd-art-meta{font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.gd-none{margin:0;padding:14px 6px;font-size:11.5px;color:var(--ink-3)}
.gd-state{padding:22px 12px;text-align:center;font-size:11.5px;color:var(--ink-3)}
.gd-state p{margin:0 0 8px}
.gd-skel{display:flex;flex-direction:column;gap:8px;padding:8px 0}
.gd-skel i{display:block;height:14px;border-radius:6px;background:color-mix(in srgb,var(--ink) 6%,transparent);
  animation:gd-pulse 1.4s ease-in-out infinite}
.gd-skel i:nth-child(2){width:82%}
.gd-skel i:nth-child(3){width:64%}
@keyframes gd-pulse{0%,100%{opacity:.55}50%{opacity:1}}

@container (max-width:600px){
  .gd-body{grid-template-columns:minmax(0,1fr)}
}
</style>
