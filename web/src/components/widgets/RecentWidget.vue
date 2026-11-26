<script setup lang="ts">
// 侧栏组件：最新发表（第72轮：内联补摘要/字数，详情改为主从预览）。
// 内联：6 条最近文章，点击直接打开阅读页（不再只弹 toast）。
// 详情：左列 50 篇按今天/本周/本月/更早分组；右列局部拉取正文做纯文本预览，
// 作者额外看到阅读数（作者专属接口，访客不显示，避免把 0 当成没人看）。
// 关键约束：预览绝不调用 blog.openPost——WidgetStage 监听到 currentPost 变化会直接关窗；
// 只有「阅读全文」才关面板并进入阅读页。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore, type WidgetItem } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { blogApi } from '@/api/blog'
import { statsApi } from '@/api/stats'
import { useWidgetDetail } from '@/composables/useWidgetDetail'
import type { BlogPost, DocListItem } from '@/api/types'
import Icon from '@/components/Ui/Icon'

const props = defineProps<{ wid: WidgetItem; mode?: 'inline' | 'detail' }>()
const blog = useBlogStore()
const ui = useUiStore()
const auth = useAuthStore()
const isDetail = computed(() => props.mode === 'detail')

const emoji: Record<string, string> = { article: '📘', project: '🚀', video: '🎬', music: '🎵', link: '🔗' }
const typeL: Record<string, string> = { article: '文章', project: '项目', video: '视频', music: '音乐', link: '链接' }
const typeName = (k: string): string => typeL[k] || k
const short = (s: string): string => (s || '').slice(5, 10)
const fmtWords = (n: number | undefined): string => {
  const v = n ?? 0
  return v >= 1000 ? (v / 1000).toFixed(1) + 'k' : String(v)
}

onMounted(() => { blog.loadMeta() })

function openArticle(id: string): void {
  const go = (): void => { void blog.openPost(id) }
  if (isDetail.value) {
    ui.closeWidgetPopup()
    void nextTick(go)
  } else {
    go()
  }
}

// ---------- 详情：左列表 + 右预览 ----------
interface RecentData { items: DocListItem[]; total: number; views: Record<string, number> }

const { data, loading, error, forbidden, reload } = useWidgetDetail<RecentData>(
  'recent:list',
  async (signal) => {
    const list = await blogApi.posts({ page_size: 50 }, { signal })
    // 阅读数是作者专属增强：失败不拖垮列表，按 0 处理并在 UI 上只对作者展示
    let views: Record<string, number> = {}
    if (auth.isAuthor && list.items.length) {
      try {
        const r = await statsApi.postViews(list.items.map((i) => i.id), { signal })
        views = Object.fromEntries(r.items.map((i) => [i.post_id, i.views]))
      } catch { /* 无权/离线：不显示阅读数 */ }
    }
    return { items: list.items, total: list.total, views }
  },
  { enabled: computed(() => isDetail.value) },
)

const selectedId = ref('')
const mobilePreview = ref(false)

watch(data, (d) => {
  if (!d?.items.length) { selectedId.value = ''; return }
  if (!d.items.some((i) => i.id === selectedId.value)) selectedId.value = d.items[0].id
}, { immediate: true })

// 按自然时间分组；无效日期归入「更早」，不猜测
const groups = computed(() => {
  const items = data.value?.items ?? []
  const day0 = (d: Date): number => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const today = day0(new Date())
  const out: { label: string; items: DocListItem[] }[] = [
    { label: '今天', items: [] }, { label: '本周', items: [] },
    { label: '本月', items: [] }, { label: '更早', items: [] },
  ]
  for (const it of items) {
    const t = new Date(it.updated_at)
    let idx = 3
    if (!isNaN(t.getTime())) {
      const diff = Math.round((today - day0(t)) / 86400000)
      if (diff <= 0) idx = 0
      else if (diff < 7) idx = 1
      else if (t.getFullYear() === new Date().getFullYear() && t.getMonth() === new Date().getMonth()) idx = 2
    }
    out[idx].items.push(it)
  }
  return out.filter((g) => g.items.length)
})

function pick(id: string): void {
  selectedId.value = id
  mobilePreview.value = true
}

// 预览：局部请求 + 切换即取消 + 会话内缓存，绝不触发切页
const preview = ref<BlogPost | null>(null)
const pLoading = ref(false)
const pError = ref('')
let pCtrl: AbortController | null = null
const pCache = new Map<string, BlogPost>()

async function loadPreview(id: string): Promise<void> {
  pCtrl?.abort()
  if (!id) { preview.value = null; pLoading.value = false; pError.value = ''; return }
  const cached = pCache.get(id)
  if (cached) { preview.value = cached; pLoading.value = false; pError.value = ''; return }
  const ctrl = new AbortController()
  pCtrl = ctrl
  pLoading.value = true
  pError.value = ''
  preview.value = null
  try {
    const r = await blogApi.post(id, { signal: ctrl.signal })
    if (ctrl.signal.aborted) return
    pCache.set(id, r)
    preview.value = r
  } catch {
    if (!ctrl.signal.aborted) pError.value = '预览加载失败，可点「阅读全文」直接打开'
  } finally {
    if (pCtrl === ctrl) pLoading.value = false
  }
}
watch(selectedId, (id) => { void loadPreview(id) }, { immediate: true })

// 纯文本摘要：去掉 Markdown 结构，不注入 HTML（预览不是渲染器）
function plainText(src: string, max = 900): string {
  const s = (src || '')
    .replace(/```[\s\S]*?```/g, '\n')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/^>\s?/gm, '')
    .replace(/[*_~`]/g, '')
    .replace(/<[^>]+>/g, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
  return s.length > max ? s.slice(0, max).trimEnd() + '…' : s
}
const previewText = computed(() => preview.value ? plainText(preview.value.content) : '')
const selectedViews = computed(() =>
  selectedId.value ? (data.value?.views[selectedId.value] ?? 0) : 0)

// j / k 切换，Enter 打开；不用方向键，避免劫持面板滚动
function onKey(e: KeyboardEvent): void {
  if (!isDetail.value || !data.value?.items.length) return
  const el = e.target as HTMLElement | null
  if (el && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) return
  const idx = data.value.items.findIndex((i) => i.id === selectedId.value)
  if (e.key === 'j' || e.key === 'J') {
    e.preventDefault()
    const next = data.value.items[Math.min(data.value.items.length - 1, idx + 1)]
    if (next) pick(next.id)
  } else if (e.key === 'k' || e.key === 'K') {
    e.preventDefault()
    const prev = data.value.items[Math.max(0, idx - 1)]
    if (prev) pick(prev.id)
  } else if (e.key === 'Enter' && selectedId.value) {
    e.preventDefault()
    openArticle(selectedId.value)
  }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  pCtrl?.abort()
})
</script>

<template>
  <!-- 内联态 -->
  <template v-if="!isDetail">
    <div class="wt"><span class="ic"><Icon name="clock" :size="12" /></span>最新发表
      <button class="wt-exp" type="button" title="放大" aria-label="放大最新发表面板"
        @click="ui.openWidgetPopup('recent')"><Icon name="expand" :size="11" /></button>
    </div>
    <div class="br-recent">
      <button v-for="p in blog.recent" :key="p.id" class="br-item" type="button"
        @click="openArticle(p.id)">
        <span class="bd">{{ emoji[p.content_type] || '📄' }}</span>
        <span class="br-main">
          <span class="bt">{{ p.title }}</span>
          <span class="bx">{{ p.excerpt || '暂无摘要' }}</span>
          <span class="bm">{{ short(p.updated_at) }} · {{ typeName(p.content_type) }}
            <template v-if="p.words"> · {{ fmtWords(p.words) }} 字</template>
          </span>
        </span>
      </button>
      <p v-if="blog.recent.length === 0" class="br-none">暂无文章</p>
    </div>
  </template>

  <!-- 详情态：左列表 / 右预览（<560 退化为两屏） -->
  <div v-else class="rd">
    <header class="rd-head">
      <div>
        <h2>最新发表</h2>
        <p>按发布时间倒序 · 共 {{ data?.total ?? 0 }} 篇 · 选中即可预览，阅读全文进入文章页</p>
      </div>
      <button class="rd-btn" type="button" title="重新获取" @click="reload()">
        <Icon name="repeat" :size="11" />刷新
      </button>
    </header>

    <div v-if="loading && !data" class="rd-skel" aria-busy="true">
      <i v-for="n in 6" :key="n" />
    </div>
    <div v-else-if="error || forbidden" class="rd-state">
      <p>{{ forbidden ? '登录后可查看' : '列表加载失败' }}</p>
      <button class="rd-btn" type="button" @click="reload()">重试</button>
    </div>

    <div v-else class="rd-body" :class="{ picking: mobilePreview }">
      <div class="rd-list" aria-label="文章列表">
        <div class="rd-listbar">
          <span>{{ data?.items.length ?? 0 }} 篇</span>
          <em>j / k 切换 · Enter 打开</em>
        </div>
        <section v-for="g in groups" :key="g.label" class="rd-group">
          <h4>{{ g.label }}<span>{{ g.items.length }}</span></h4>
          <button v-for="p in g.items" :key="p.id" type="button" class="rd-item"
            :class="{ on: p.id === selectedId }" @click="pick(p.id)">
            <span class="rd-ico">{{ emoji[p.content_type] || '📄' }}</span>
            <span class="rd-main">
              <span class="rd-title">{{ p.title }}</span>
              <span class="rd-meta">{{ short(p.updated_at) }} · {{ typeName(p.content_type) }}
                <template v-if="p.words"> · {{ fmtWords(p.words) }} 字</template>
              </span>
            </span>
            <Icon name="arrow-r" :size="11" />
          </button>
        </section>
        <p v-if="!groups.length" class="rd-state-p">还没有公开文章</p>
      </div>

      <aside class="rd-preview" aria-label="文章预览">
        <button class="rd-back" type="button" @click="mobilePreview = false">
          <Icon name="arrow-back" :size="11" />返回列表
        </button>

        <div v-if="pLoading" class="rd-skel" aria-busy="true"><i /><i /><i /></div>
        <div v-else-if="pError" class="rd-state">
          <p>{{ pError }}</p>
          <button v-if="selectedId" class="rd-btn" type="button" @click="openArticle(selectedId)">
            阅读全文
          </button>
        </div>
        <template v-else-if="preview">
          <h3>{{ preview.title }}</h3>
          <div class="rd-pmeta">
            <span>{{ short(preview.updated_at) }}</span>
            <span>{{ typeName(preview.content_type) }}</span>
            <span v-if="preview.category">· {{ preview.category }}</span>
            <span>{{ preview.word_count }} 字</span>
            <span>约 {{ preview.read_minutes }} 分钟</span>
            <span v-if="auth.isAuthor" class="rd-views">阅读 {{ selectedViews }}</span>
          </div>
          <div v-if="preview.tags.length" class="rd-tags">
            <span v-for="t in preview.tags" :key="t">#{{ t }}</span>
          </div>
          <p class="rd-text">{{ previewText }}</p>
          <details v-if="preview.toc.length" class="rd-toc">
            <summary>目录 · {{ preview.toc.length }} 节</summary>
            <ul>
              <li v-for="t in preview.toc" :key="t.anchor" :class="'lv' + t.level">{{ t.text }}</li>
            </ul>
          </details>
          <button class="rd-open" type="button" @click="openArticle(preview.id)">
            阅读全文 <Icon name="arrow-r" :size="12" />
          </button>
        </template>
        <p v-else class="rd-state-p">从左侧选择一篇文章查看预览</p>
      </aside>
    </div>
  </div>
</template>

<style scoped>
/* ---------- 内联 ---------- */
.br-recent{display:flex;flex-direction:column;gap:2px}
.br-item{display:grid;grid-template-columns:26px minmax(0,1fr);gap:8px;align-items:flex-start;
  padding:6px 4px;border:0;border-radius:8px;background:transparent;text-align:left;cursor:pointer;
  transition:background var(--dur-fast)}
.br-item:hover{background:color-mix(in srgb,var(--ink) 5%,transparent)}
.bd{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;font-size:13px;
  background:linear-gradient(135deg,var(--brand),var(--brand-2))}
.br-main{display:flex;flex-direction:column;gap:1px;min-width:0}
.bt{font-size:12px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bx{font-size:10.5px;color:var(--ink-3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bm{font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.br-none{margin:0;padding:6px 4px;font-size:11px;color:var(--ink-3)}

/* ---------- 详情 ---------- */
.rd{display:flex;flex-direction:column;gap:12px;min-height:100%}
.rd-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;
  padding-bottom:10px;border-bottom:1px solid var(--line)}
.rd-head h2{margin:0;font-size:16px;font-weight:800;color:var(--ink);letter-spacing:.2px}
.rd-head p{margin:4px 0 0;font-size:11px;color:var(--ink-3);line-height:1.5}
.rd-btn{display:inline-flex;align-items:center;gap:5px;padding:6px 10px;border:1px solid var(--line);
  border-radius:8px;background:transparent;color:var(--ink-2);font-size:11px;font-weight:700;cursor:pointer;
  white-space:nowrap;transition:color var(--dur-fast),border-color var(--dur-fast)}
.rd-btn:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 40%,var(--line))}

.rd-body{display:grid;grid-template-columns:minmax(250px,340px) minmax(0,1fr);gap:12px;align-items:start}
.rd-list{display:flex;flex-direction:column;gap:10px;min-width:0}
.rd-listbar{display:flex;align-items:baseline;justify-content:space-between;gap:8px;font-size:10.5px;color:var(--ink-3)}
.rd-listbar em{font-style:normal;color:color-mix(in srgb,var(--ink-3) 80%,transparent)}
.rd-group h4{margin:0 0 4px;font-size:10px;font-weight:800;color:var(--ink-3);letter-spacing:.5px;
  display:flex;align-items:center;gap:6px}
.rd-group h4 span{font-weight:600;color:color-mix(in srgb,var(--ink-3) 70%,transparent)}
.rd-item{display:grid;grid-template-columns:24px minmax(0,1fr) auto;gap:8px;align-items:center;
  width:100%;padding:7px 8px;border:1px solid transparent;border-radius:9px;background:transparent;
  text-align:left;cursor:pointer;transition:background var(--dur-fast),border-color var(--dur-fast)}
.rd-item:hover{background:color-mix(in srgb,var(--ink) 4%,transparent)}
.rd-item.on{background:color-mix(in srgb,var(--brand) 9%,transparent);
  border-color:color-mix(in srgb,var(--brand) 28%,transparent)}
.rd-item .rd-ico{width:24px;height:24px;border-radius:7px;display:grid;place-items:center;font-size:12px;
  background:color-mix(in srgb,var(--ink) 6%,transparent)}
.rd-main{display:flex;flex-direction:column;gap:2px;min-width:0}
.rd-title{font-size:12px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rd-meta{font-size:10px;color:var(--ink-3);font-variant-numeric:tabular-nums;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rd-item.on .rd-title{color:var(--brand)}

.rd-preview{position:sticky;top:40px;align-self:start;padding:14px;border-radius:12px;border:1px solid var(--line);
  background:color-mix(in srgb,var(--ink) 2%,transparent);min-width:0}
.rd-preview h3{margin:0 0 6px;font-size:17px;line-height:1.4;font-weight:800;color:var(--ink)}
.rd-pmeta{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:10.5px;color:var(--ink-3);
  font-variant-numeric:tabular-nums;margin-bottom:8px}
.rd-views{color:var(--brand);font-weight:700}
.rd-tags{display:flex;flex-wrap:wrap;gap:4px 6px;margin-bottom:10px}
.rd-tags span{font-size:10px;color:var(--ink-2);padding:2px 7px;border-radius:6px;
  background:color-mix(in srgb,var(--brand) 8%,transparent)}
.rd-text{margin:0 0 12px;font-size:12px;line-height:1.75;color:var(--ink-2);white-space:pre-wrap;
  word-break:break-word}
.rd-toc{border-top:1px dashed var(--line);padding-top:8px;margin-bottom:12px}
.rd-toc summary{font-size:10.5px;font-weight:700;color:var(--ink-3);cursor:pointer}
.rd-toc ul{list-style:none;margin:6px 0 0;padding:0;display:flex;flex-direction:column;gap:3px}
.rd-toc li{font-size:11px;color:var(--ink-2)}
.rd-toc li.lv3{padding-left:14px;color:var(--ink-3)}
.rd-open{display:inline-flex;align-items:center;gap:6px;padding:8px 14px;border:0;border-radius:9px;
  background:linear-gradient(135deg,var(--brand),var(--brand-2));color:#fff;font-size:12px;font-weight:700;
  cursor:pointer;transition:filter var(--dur-fast)}
.rd-open:hover{filter:brightness(1.06)}
.rd-back{display:none;align-items:center;gap:4px;margin-bottom:10px;padding:4px 8px;border:1px solid var(--line);
  border-radius:7px;background:transparent;color:var(--ink-3);font-size:10.5px;cursor:pointer}
.rd-state{padding:24px 12px;text-align:center;font-size:11.5px;color:var(--ink-3)}
.rd-state p{margin:0 0 8px}
.rd-state-p{margin:0;padding:16px 8px;font-size:11.5px;color:var(--ink-3)}
.rd-skel{display:flex;flex-direction:column;gap:8px;padding:8px 0}
.rd-skel i{display:block;height:14px;border-radius:6px;background:color-mix(in srgb,var(--ink) 6%,transparent);
  animation:rd-pulse 1.4s ease-in-out infinite}
.rd-skel i:nth-child(2){width:80%}
.rd-skel i:nth-child(3){width:60%}
@keyframes rd-pulse{0%,100%{opacity:.55}50%{opacity:1}}

/* 窄容器：列表 → 选中后预览两屏（不并排） */
@container (max-width:559px){
  .rd-body{grid-template-columns:minmax(0,1fr)}
  .rd-preview{display:none;position:static}
  .rd-body.picking .rd-list{display:none}
  .rd-body.picking .rd-preview{display:block}
  .rd-back{display:inline-flex}
}
</style>
