<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useUiStore, type BlogView, type Fs } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import { useAuthStore } from '@/stores/auth'
import { useKbStore, DOMAIN_NONE } from '@/stores/kb'
import { searchApi } from '@/api/search'
import type { SearchHit, SearchResp } from '@/api/types'
import { useBackendHealth } from '@/composables/useBackendHealth'
import Icon from './Ui/Icon'
import KbSearchResult from './Ui/KbSearchResult.vue'
import AccountMenu from './Ui/AccountMenu.vue'
import { useL2Glass } from '@/composables/useL2Glass'

const ui = useUiStore()
const blog = useBlogStore()
const auth = useAuthStore()
const kb = useKbStore()
const health = useBackendHealth()
// 图层2 玻璃（可选，默认关）：作用于顶栏（宽而矮，通常低于面积阈值 → 走折射；不支持则自动降级模糊）
const barEl = ref<HTMLElement | null>(null)
useL2Glass(barEl)
// 博客视图：就地切换（不走路由）。工作台只对作者出现，且排在第 4 位
const blogNavs = computed<{ k: BlogView; t: string }[]>(() => {
  const navs: { k: BlogView; t: string }[] = [
    { k: 'home', t: '首页' },
    { k: 'about', t: '关于' },
    { k: 'showcase', t: '展示' },
  ]
  if (auth.isAuthor) navs.push({ k: 'workbench', t: '工作台' })
  return navs
})

const toggleEl = ref<HTMLElement | null>(null)
const thumbs = ref<Record<string, { left: number; width: number }>>({ blog: { left: 3, width: 70 }, kb: { left: 3, width: 70 } })
// 字号快速切换：与设置面板五档一致（xs/sm/md/lg/xl），用数字 px 标识避免歧义
const fsBtns: { k: Fs; t: string }[] = [
  { k: 'xs', t: '12' }, { k: 'sm', t: '13' }, { k: 'md', t: '14' },
  { k: 'lg', t: '16' }, { k: 'xl', t: '18' },
]

function moveThumb() {
  if (!toggleEl.value) return
  const el = toggleEl.value.querySelector(`.mt-opt[data-mode="${ui.mode}"]`) as HTMLElement | null
  if (!el) return
  const tr = toggleEl.value.getBoundingClientRect()
  const br = el.getBoundingClientRect()
  thumbs.value[ui.mode] = { left: br.left - tr.left, width: br.width }
}
watch(() => ui.mode, () => nextTick(moveThumb))
onMounted(() => nextTick(moveThumb));

// ---- 顶栏随初始页联动：初始页在线时顶栏收起，进入时从上方落入，盖过封面 z60 ----
// 进度驱动：--hp-text（文字移出子进度，由 BlogHero 逐帧写入 html）从 0→1 时顶栏自上方滑入并淡入。
// 用 CSS 变量而非离散状态，滚轮拖动进度时顶栏随之连续移动，不再有「跳一下」的断层。
// heroOn 期间 pointer-events 恒为 none：此时封面 z60 覆盖全屏、点击应交给封面进入；
// 且 p=0 时顶栏虽已移出视口，仍可能留一条可点击的窄边，故显式关闭交互。
const tbHeroStyle = computed(() => {
  if (!ui.heroOn) return {}
  return {
    opacity: 'var(--hp-text, 0)',
    transform: 'translateX(-50%) translateY(calc(-110% * (1 - var(--hp-text, 0))))',
    pointerEvents: 'none' as const,
  }
})

// ---- 全局搜索框（N9：⌘K 聚焦；N10：知识库回车统一检索）----
const searchInput = ref<HTMLInputElement | null>(null)
function focusSearch() {
  searchInput.value?.focus()
  searchInput.value?.select()
}
defineExpose({ focusSearch })
// 博客：实时过滤信息流；知识库：防抖 250ms 统一检索（记录 + LLMwiki）
const kbQuery = ref('')
const kbResults = ref<SearchResp | null>(null)
const kbSearching = ref(false)
const kbSearchErr = ref('')
const kbSearchOpen = ref(false)
let kbTimer = 0
// 域内检索（P4）：左栏选中某域时，把搜索限定在该域范围（domain:<名称>），并展示作用域标签
const kbScope = computed(() =>
  kb.domainSel && kb.domainSel !== DOMAIN_NONE ? `domain:${kb.domainSel}` : 'unified')
const kbScopeLabel = computed(() =>
  kb.domainSel && kb.domainSel !== DOMAIN_NONE ? `域：${kb.domainSel}` : '')
function onSearch(v: string) {
  if (ui.mode === 'blog') {
    blog.setQuery(v)
    kbSearchOpen.value = false
    return
  }
  kbQuery.value = v
  clearTimeout(kbTimer)
  if (!v.trim()) { kbResults.value = null; kbSearchOpen.value = false; kbSearchErr.value = ''; return }
  kbSearchOpen.value = true
  kbTimer = window.setTimeout(() => void runKbSearch(), 250)
}
async function runKbSearch() {
  const q = kbQuery.value.trim()
  if (!q) return
  kbSearching.value = true
  kbSearchErr.value = ''
  try {
    kbResults.value = await searchApi.unified(q, kbScope.value)
  } catch {
    kbSearchErr.value = '检索失败（后端离线？）'
  } finally {
    kbSearching.value = false
  }
}
function closeKbSearch() {
  kbSearchOpen.value = false
  kbResults.value = null
}
async function pickHit(h: SearchHit) {
  closeKbSearch()
  if (h.source?.source_type === 'personal') {
    kb.setGroup('mine')
    await kb.openDoc(h.doc_id)
    return
  }
  kb.setGroup('wiki')
  if (!kb.wikiDocs.length) await kb.loadWiki()
  // 词条以 id 为选择键（真实子目录下同名文件可能重复）；后端命中不到时再按标题兜底
  const w = kb.wikiDocs.find((x) => x.id === h.doc_id)
    || (h.title ? kb.wikiDocs.find((x) => (x.wiki_title || '') === h.title) : undefined)
  if (w) kb.selectWiki(w.id)
}

// ---- 后端连接状态点（N17）：绿=已连接 / 红=未连接（展开小卡片重试）/ 灰=探测中 ----
const healthOpen = ref(false)
const healthMeta: Record<string, { t: string; cls: string; dot: string }> = {
  ok: { t: '后端已连接', cls: 'hd-ok', dot: 'hd-dot-ok' },
  down: { t: '后端服务未连接', cls: 'hd-down', dot: 'hd-dot-down' },
  checking: { t: '正在探测后端…', cls: 'hd-checking', dot: 'hd-dot-checking' },
}
function onHealthClick() {
  if (health.state.value === 'down') healthOpen.value = !healthOpen.value
}
async function retryHealth() {
  await health.retry()
  healthOpen.value = false
}
</script>

<template>
  <header ref="barEl" class="topbar" :class="{ 'tb-hero': ui.heroOn }" :style="tbHeroStyle">
    <div class="topbar-inner">
      <div class="mode-toggle" ref="toggleEl">
        <div class="mt-thumb" :style="{ left: thumbs[ui.mode].left + 'px', width: thumbs[ui.mode].width + 'px' }"></div>
        <button class="mt-opt" :class="{ active: ui.mode === 'blog' }" data-mode="blog" @click="ui.goMode('blog')">
          <span class="mt-blogo"><Icon name="blog" :size="11" stroke="2.6" /></span>boke
        </button>
        <button class="mt-opt kb" :class="{ active: ui.mode === 'kb' }" data-mode="kb" @click="ui.goMode('kb')">
          <span class="bi"><Icon name="kb" :size="15" /></span>知识库
        </button>
      </div>

      <!-- 博客三视图导航：不再 v-if 直接摘除（那会让搜索框瞬间左跳，切换像「硬切」）。
           改为常驻 + 宽度/间距/透明度过渡，离开博客模式时把宽度收成 0，搜索框平滑跟进。 -->
      <nav class="top-nav" :class="{ 'nav-off': ui.mode !== 'blog' }" :inert="ui.mode !== 'blog'"
        :aria-hidden="ui.mode !== 'blog' || undefined">
        <button class="nav-item" :class="{ active: ui.blogView === n.k }" v-for="n in blogNavs" :key="n.k"
          @click="ui.setBlogView(n.k)">{{ n.t }}</button>
      </nav>

      <div class="top-search">
        <Icon name="search" :size="15" />
        <input ref="searchInput" :placeholder="ui.mode === 'blog' ? '搜索公开博客…' : '搜索知识库（全部）…'"
          :value="ui.mode === 'blog' ? blog.query : kbQuery"
          @input="onSearch(($event.target as HTMLInputElement).value)"
          @keydown.enter.prevent="ui.mode !== 'blog' && runKbSearch()"
          @keydown.esc="closeKbSearch()" />
        <span class="scope" :class="ui.mode === 'blog' ? 'scope-blog' : 'scope-kb'">
          <Icon name="check" :size="10" stroke="2.4" />{{ ui.mode === 'blog' ? '公开' : (kbScopeLabel || '全部') }}
        </span>
        <span class="kbd">⌘K</span>
        <KbSearchResult v-if="ui.mode === 'kb' && kbSearchOpen" :query="kbQuery" :results="kbResults"
          :loading="kbSearching" :error="kbSearchErr" @pick="pickHit" @close="closeKbSearch" />
      </div>

      <div class="tb-slot"></div>

      <div class="tb-right">
        <Transition name="tb-cluster">
          <div v-if="ui.mode === 'blog'" key="visitor" class="tb-visitor">
            <div class="hd-wrap">
              <button class="hd" :class="healthMeta[health.state.value].cls" :title="healthMeta[health.state.value].t"
                @click="onHealthClick"><span class="hd-dot" :class="healthMeta[health.state.value].dot"></span></button>
              <div v-if="healthOpen" class="hd-card">
                <b>后端服务未连接</b>
                <p>请启动后端服务后重试。</p>
                <button class="btn btn-primary" style="padding:6px 12px;font-size:11.5px" @click="retryHealth">
                  <Icon name="undo" :size="12" />重试
                </button>
              </div>
            </div>
            <button class="vctrl" @click="ui.toggleTheme()" title="切换主题（亮/暗）"><Icon name="moon" :size="17" /></button>
            <div class="fs-seg">
              <button v-for="b in fsBtns" :key="b.k" class="fs-btn" :class="{ active: ui.fs === b.k }"
                :data-fs="b.k" :title="b.t" @click="ui.setFs(b.k)">{{ b.t }}</button>
            </div>
            <button v-if="ui.mode === 'blog'" class="vctrl" :class="{ active: ui.blogPanel }" @click="ui.openBlogPanel(!ui.blogPanel)" title="个性化"><Icon name="gear" :size="17" /></button>
            <!-- 账号入口：登录后显示头像；下拉菜单统一「个人资料 / 个性化设置 / 退出登录」，
                 博客与知识库共用同一组件，行为一致 -->
            <AccountMenu v-if="auth.loggedIn" />
          </div>
          <div v-else key="author" class="tb-author">
            <div class="hd-wrap">
              <button class="hd" :class="healthMeta[health.state.value].cls" :title="healthMeta[health.state.value].t"
                @click="onHealthClick"><span class="hd-dot" :class="healthMeta[health.state.value].dot"></span></button>
              <div v-if="healthOpen" class="hd-card">
                <b>后端服务未连接</b>
                <p>请启动后端服务后重试。</p>
                <button class="btn btn-primary" style="padding:6px 12px;font-size:11.5px" @click="retryHealth">
                  <Icon name="undo" :size="12" />重试
                </button>
              </div>
            </div>
            <div class="plugin-pill" :title="ui.aiDefault === 'deepseek-web' ? '默认服务：DeepSeek 官网（网页端）' : '默认服务：DeepSeek Harness（本地，需启动并接入插件后可用）'">
              <span class="dot"></span>{{ ui.aiDefault === 'deepseek-web' ? 'DeepSeek 官网 · 网页' : 'Harness · 未连接' }}
            </div>
            <span class="auth-role" :class="auth.isAuthor ? 'role-author' : 'role-reader'">
              {{ auth.isAuthor ? '作者' : '阅读者' }}
            </span>
            <button class="icon-btn" :class="{ active: ui.kbRightCollapsed }" @click="ui.toggleKbRight()"
              :title="ui.kbRightCollapsed ? '展开右侧栏' : '收缩右侧栏'"><Icon name="panel-right" :size="16" /></button>
            <button class="icon-btn" @click="ui.toggleTheme()" title="切换主题（亮/暗）"><Icon name="moon" :size="16" /></button>
            <button class="icon-btn" :class="{ active: kb.group === 'settings' }" @click="kb.toggleSettings()" title="设置"><Icon name="gear" :size="16" /></button>
            <!-- 账号入口：与博客模式同款下拉菜单（含退出登录），替换原先「头像 + 独立退出按钮」两个散件 -->
            <AccountMenu />
          </div>
        </Transition>
      </div>
    </div>
  </header>
</template>

<style scoped>
/* 初始页在线：顶栏抬到封面(z60)之上，才能从上方落入「盖过欢迎页」呈现。
   落入的位移/透明度由内联样式按 --hp-text 进度驱动，故此处不再声明 transition（否则会拖尾于滚轮拖动）。 */
.topbar.tb-hero{z-index:70}
/* 后端连接状态点（N17） */
.hd-wrap{position:relative;display:inline-flex}
.hd{width:26px;height:26px;border-radius:9px;display:grid;place-items:center;border:1px solid var(--line);background:var(--surface-3);cursor:default;transition:all var(--dur-fast)}
.hd-down{cursor:pointer}
.hd-down:hover{border-color:#FF375F;box-shadow:0 0 0 3px rgba(255,55,95,.12)}
.hd-dot{width:9px;height:9px;border-radius:50%;flex-shrink:0}
.hd-dot-ok{background:#30D158;box-shadow:0 0 0 3px rgba(48,209,88,.18);animation:hdpulse 2.4s ease-in-out infinite}
.hd-dot-down{background:#FF375F;box-shadow:0 0 0 3px rgba(255,55,95,.15)}
.hd-dot-checking{background:var(--ink-3);animation:hdpulse 1.2s ease-in-out infinite}
@keyframes hdpulse{0%,100%{opacity:1}50%{opacity:.45}}
.hd-card{position:absolute;top:calc(100% + 8px);right:0;z-index:90;width:216px;padding:14px;border-radius:13px;background:var(--surface-4);border:1px solid var(--line);box-shadow:0 20px 48px -14px rgba(20,22,40,.4);display:flex;flex-direction:column;gap:8px}
.hd-card b{font-size:12.5px;color:var(--ink)}
.hd-card p{font-size:11.5px;color:var(--ink-3);line-height:1.6;margin:0}
</style>
