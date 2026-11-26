<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useShowcaseStore } from '@/stores/showcase'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useKbStore } from '@/stores/kb'
import { interactionsApi, type InteractionCount } from '@/api/interactions'
import PostCard from './PostCard.vue'
import PostLike from '@/components/PostLike.vue'
import PostComments from '@/components/PostComments.vue'
import Icon from '@/components/Ui/Icon'
import { renderMarkdown, wordCount } from '@/utils/markdown'
import { useL2Glass } from '@/composables/useL2Glass'

const blog = useBlogStore()
const sc = useShowcaseStore()
const ui = useUiStore()
const auth = useAuthStore()
const kb = useKbStore()

// 列表页互动计数（设计 §4.9）：一次批量取回，避免逐篇请求造成 N+1；失败静默（属增强信息）。
const cardStats = ref<Record<string, InteractionCount>>({})
watch(() => blog.items.map((i) => i.id).join(','), async () => {
  const ids = blog.items.map((i) => i.id).slice(0, 50)
  if (!ids.length) { cardStats.value = {}; return }
  try {
    const r = await interactionsApi.interactionsBatch(ids)
    cardStats.value = r.items
  } catch { /* 后端离线：不展示计数 */ }
}, { immediate: true })

// N15/N28：博客空态 CTA——无文章时引导去发布；搜索无结果时提示清空
function goPublish() {
  if (!auth.isAuthor) { ui._pendingKb = true; auth.gateOpen = true; return }
  ui.goMode('kb')
  kb.setGroup('mine')
  kb.createDraft()
}

const typeTabs: { k: string; ico: string }[] = [
  { k: '全部', ico: '▦' }, { k: '文章', ico: '🖋' }, { k: '项目', ico: '🚀' },
  { k: '视频', ico: '🎬' }, { k: '音乐', ico: '♪' }, { k: '链接', ico: '↗' },
]
const totalType = computed(() => Object.values(blog.contentTypes).reduce((a, b) => a + b, 0))

// 就地打开的文章详情（渲染自 currentPost）
const rendered = computed(() => (blog.currentPost ? renderMarkdown(blog.currentPost.content) : ''))
const typeL: Record<string, string> = { article: '文章', project: '项目', video: '视频', music: '音乐', link: '链接' }
function shortDate(s: string) { return (s || '').slice(5, 10).replace('-', '-') }
// 阅读行号：按源 markdown 行数生成，间隔可配（1/5/10）
const lineNos = computed(() => {
  const c = blog.currentPost?.content || ''
  const n = Math.max(1, c.split('\n').length)
  return Array.from({ length: n }, (_, i) => i + 1)
})

// 首页精选项目：数据同展示页清单（后端文件化 manifest，非硬编码）；点击就地跳转展示页定位
const featured = computed(() => sc.byId(ui.homeProject) || sc.projects[0])
function openFeatured() {
  const f = featured.value
  if (f) ui.openShowcase(f.id)
}

onMounted(() => {
  // 第53轮修订：有数据就静默刷新，不进入 loading 态。否则重挂载瞬间会渲染「加载中」小占位，
  // 而中区补间正好在 nextTick 量目标矩形 → 面先补成一个很矮的矩形，数据一到再突然长高。
  if (blog.items.length) void blog.load({ silent: true })
  else blog.load()
  void sc.load()
})

function pageList() {
  const n = blog.pages
  const cur = blog.page
  if (n <= 1) return []
  const set = new Set<number>([1, n, cur, cur - 1, cur + 1].filter((p) => p >= 1 && p <= n))
  return [...set].sort((a, b) => a - b).reduce<(number | '…')[]>((acc, p, i, arr) => {
    if (i > 0 && p - arr[i - 1] > 1) acc.push('…')
    acc.push(p)
    return acc
  }, [])
}

// 图层2 玻璃（可选，默认关）：博客中间区域此前从未挂玻璃，开启后中栏仍是实底、与左右侧栏卡片割裂。
// 挂到 .blog-main 上（该面已消费 --surf-a 通透度与 --glass-bg 底色，压低通透度即可显折射/模糊）。
const midEl = ref<HTMLElement | null>(null)
useL2Glass(midEl)
</script>

<template>
  <div ref="midEl" class="blog-main mid-face" data-mid-face="blog">
    <!-- .mid-body：内容层只负责显隐（面 .mid-face 负责矩形补间）——
         切换时内容先消失，矩形补间完成后再淡入，玻璃所在的卡面始终不透明 -->
    <div class="mid-body">
    <!-- 就地文章详情 / 首页信息流。
         第56轮：去掉组件内的 <Transition name="post"> —— 它的交叉淡入是「一半旧内容在淡出、
         一半新内容在淡入」，用户读起来就是「内容不是整块区域地渐隐渐显」。
         现在内容切换只沿用统一中区的唯一透明度入口（.mid-body，由 useMidMorph 驱动）：
         整块内容同隐同显，切换瞬间由面的补间接管，新内容立刻决定高度（面因此能量到正确的新矩形）。 -->
      <div v-if="blog.currentPost" class="post-open">
        <div class="po-top">
          <button class="btn btn-primary" @click="blog.closePost()"><Icon name="arrow-back" :size="14" />返回</button>
          <span v-if="blog.currentPost" class="pill pill-blue">{{ typeL[blog.currentPost.content_type] || blog.currentPost.content_type }}</span>
        </div>
        <div v-if="blog.postLoading" class="empty" style="padding:40px"><div class="spin"></div></div>
        <template v-else-if="blog.currentPost">
          <div class="po-head">
            <div class="po-tags">
              <span v-for="t in blog.currentPost.tags" :key="t" class="pill pill-gray">{{ t }}</span>
            </div>
            <h1 class="po-title">{{ blog.currentPost.title }}</h1>
            <div class="po-met">
              <span class="m"><Icon name="calendar" :size="13" />{{ shortDate(blog.currentPost.updated_at) }}</span>
              <span class="m"><Icon name="doc" :size="13" />{{ wordCount(blog.currentPost.content) }} 字 · {{ blog.currentPost.read_minutes }} 分钟</span>
              <span class="m"><Icon name="cat" :size="13" />{{ blog.currentPost.category }}</span>
            </div>
          </div>
          <div class="po-body md-wrap">
            <div v-if="ui.docLineNos" class="md-gutter">
              <i v-for="n in lineNos" :key="n" class="md-gutter-i" :class="{ show: n === 1 || n % ui.docLineStep === 0 }">{{ n }}</i>
            </div>
            <div class="md-doc" v-html="rendered"></div>
          </div>
          <!-- 互动区：点赞（访客可参与）+ 评论区（两层结构、先审后发） -->
          <div class="po-interact">
            <PostLike :post-id="blog.currentPost.id" />
          </div>
          <PostComments :post-id="blog.currentPost.id" />
        </template>
        <div v-else class="empty"><div class="big">🔒</div>文章不存在或未公开</div>
      </div>

      <!-- 首页信息流 -->
      <div v-else class="bm-inner">
      <div v-if="ui.showHomeProject && featured" class="proj-show" @click="openFeatured">
        <div class="proj-grid">
          <div class="proj-body">
            <div class="proj-kicker"><span class="lg">✦</span>Featured Project</div>
            <div class="proj-title">{{ featured.name }}</div>
            <div class="proj-desc">从首页直达展示页定位该项目，查看介绍、GitHub 与发布包。</div>
            <div class="proj-tags">
              <span v-if="featured.has_html" class="proj-tag">介绍页</span>
              <span v-if="featured.downloads.length" class="proj-tag">{{ featured.downloads.length }} 个发布包</span>
              <span v-if="featured.github" class="proj-tag">GitHub</span>
            </div>
            <span class="proj-cta">查看项目 <Icon name="arrow-r" :size="14" stroke="2.2" /></span>
          </div>
        </div>
      </div>

      <div class="content-tool">
        <div class="type-seg">
          <span v-for="t in typeTabs" :key="t.k" class="type-pill" :class="{ active: blog.filterType === t.k }"
            @click="blog.setType(t.k)">{{ t.ico }} {{ t.k }}</span>
        </div>
        <div class="layout-seg">
          <button class="ly-btn" :class="{ active: ui.layout === 'cols-1' }" @click="ui.setLayout('cols-1')" title="单列长流"><Icon name="toc" :size="14" /></button>
          <button class="ly-btn" :class="{ active: ui.layout === 'cols-2' }" @click="ui.setLayout('cols-2')" title="双列瀑布"><Icon name="list" :size="14" /></button>
        </div>
        <div class="ctype-count">{{ blog.query ? '「' + blog.query + '」命中 ' : '共 ' }}{{ blog.total }} 项</div>
      </div>

      <!-- 加载占位：撑住「内容面」的高度（见 .bm-loading 注释）。
           写死 30px 内边距的小 spinner 会让面只有一百多像素高，数据一到再突然长高 -->
      <div v-if="blog.loading" class="bm-loading"><div class="spin"></div></div>
      <div v-else-if="blog.items.length === 0" class="empty">
        <div class="big">🍃</div>
        <template v-if="blog.query">
          <div>未找到与「{{ blog.query }}」相关的内容</div>
          <div class="es-sub">试试更短的关键词，或调整筛选条件。</div>
          <button class="btn btn-ghost es-btn" @click="blog.setQuery('')"><Icon name="close" :size="13" />清空搜索</button>
        </template>
        <template v-else>
          <div>还没有内容<br>{{ blog.err || '从知识库「我写的 → 公开」发布文章后，这里会动态投影。' }}</div>
          <button class="btn btn-ghost es-btn" @click="goPublish"><Icon name="plus" :size="13" />去发布第一篇</button>
        </template>
      </div>
      <div v-else class="cgrid" :class="ui.layout === 'cols-2' ? 'cols-2' : 'cols-1'">
        <PostCard v-for="p in blog.items" :key="p.id" :post="p" :stat="cardStats[p.id]" />
      </div>

      <div class="pagination" v-if="blog.pages > 1">
        <button v-for="(p, i) in pageList()" :key="i" :class="{ active: p === blog.page }"
          @click="typeof p === 'number' && blog.goPage(p)">
          {{ p === '…' ? '…' : p }}
        </button>
      </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 就地文章详情 */
.post-open{display:flex;flex-direction:column;gap:16px;max-width:860px;margin:0 auto;padding:22px 8px 60px}
.po-top{display:flex;align-items:center;justify-content:space-between;gap:10px}
.po-head{border-bottom:1px solid var(--line);padding-bottom:20px;margin-bottom:6px}
.po-tags{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.po-title{font-size:var(--fs-xl);font-weight:800;letter-spacing:-.5px;line-height:1.35;color:var(--ink)}
.po-met{display:flex;gap:16px;font-size:var(--fs-xs);color:var(--ink-3);margin-top:10px;flex-wrap:wrap}
.po-met .m{display:flex;align-items:center;gap:5px}
.po-body{min-width:0}
.po-body :deep(.md-doc){background:transparent}
/* 互动区：点赞按钮右对齐，与评论区留出呼吸感 */
.po-interact{display:flex;justify-content:center;padding:6px 0 2px}
/* 阅读行号 gutter（IDE 式，间隔可配） */
.md-wrap{display:flex;gap:14px;align-items:flex-start}
.md-wrap .md-doc{flex:1;min-width:0}
.md-gutter{flex-shrink:0;text-align:right;color:var(--ink-3);font-family:var(--mono);font-size:var(--fs-sm);line-height:1.85;user-select:none;padding-top:2px;min-width:34px}
.md-gutter-i{display:block;height:1.85em;font-style:normal;opacity:.32}
.md-gutter-i.show{opacity:1;color:var(--ink-2)}
/* 第56轮：删除 .post-enter/.post-leave 交叉淡入 —— 内容显隐统一由 .mid-body（useMidMorph）驱动，
   不做组件级交叉过渡，避免「新旧内容各隐各显」被误读为中区不是整块在渐隐渐显。 */
/* 加载占位 ≈ 一块「信息流」的高度（实测 1440×900 下 3 卡片的网格 ≈ 416px）：
   面（.blog-main）的矩形在切换瞬间就要量好，若此时渲染的是 30px 内边距的小 spinner，
   量到的目标矩形远小于终态 → 数据一到中区突然长高（用户反馈的「区域比较小 → 突然变大」）。
   只作用于加载态本身，数据到位后该块被移除，不参与任何补间的终值；
   取 min() 而不是 100vh：这块占位在工具栏之下，用满屏高度会超出真实信息流高度、反而变成「突然变矮」。 */
.bm-loading{min-height:min(46vh,420px);display:grid;place-items:center}
/* 空态：区分「搜索无结果」与「暂无文章」 */
.es-sub{font-size:12px;color:var(--ink-3);margin-top:8px;line-height:1.7}
.es-btn{margin-top:16px}
</style>
