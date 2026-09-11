<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useUiStore, type BlogView, type Fs } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import { useAccountStore } from '@/stores/account'
import { useAuthStore } from '@/stores/auth'
import { useKbStore } from '@/stores/kb'
import { searchApi } from '@/api/search'
import type { SearchHit, SearchResp } from '@/api/types'
import { useBackendHealth } from '@/composables/useBackendHealth'
import Icon from './Ui/Icon'
import type { IconName } from './Ui/Icon'
import KbSearchResult from './Ui/KbSearchResult.vue'

const ui = useUiStore()
const blog = useBlogStore()
const account = useAccountStore()
const auth = useAuthStore()
const kb = useKbStore()
const health = useBackendHealth()
// 博客三视图：就地切换（不走路由），顺序 首页 / 关于 / 展示
const blogNavs: { k: BlogView; t: string }[] = [
  { k: 'home', t: '首页' },
  { k: 'about', t: '关于' },
  { k: 'showcase', t: '展示' },
]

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

// ---- 顶栏随初始页联动：初始页在线时顶栏收起，随滚动进度从上方滑下（盖过封面 z60）----
const tbHeroStyle = computed(() => {
  if (!ui.heroOn) return {}
  const p = ui.hero
  if (p <= 0.001) return { opacity: '0', transform: 'translateX(-50%) translateY(-110%)', pointerEvents: 'none' as const }
  // easeOutQuad：开头滚动略缓、随后迅速下落到底
  const e = 1 - Math.pow(1 - p, 2.2)
  return {
    opacity: String(e),
    transform: `translateX(-50%) translateY(${(-(1 - e) * 110).toFixed(2)}%)`,
    pointerEvents: e < 0.35 ? ('none' as const) : ('auto' as const),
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
    kbResults.value = await searchApi.unified(q)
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
  const w = kb.wikiDocs.find((x) => x.id === h.doc_id)
  if (w) kb.selectWiki(w.name)
  else if (h.title) kb.selectWiki(h.title)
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

// ---- 博客侧账号入口（P11）：登录后显示头像按钮。作者直达知识库账号设置（改头像/资料）；
//      reader 无知识库权限，在博客层打开设置弹窗（个人资料 + 初始页音乐）。访客不显示（登录走「知识库」入口） ----
function openAccount() {
  if (!auth.loggedIn) return
  if (auth.isAuthor) {
    ui.setSettingsTab('account')
    ui.goMode('kb')
    kb.openSettings()
    return
  }
  ui.setSettingsTab('account')
  ui.openReaderSettings()
}
</script>

<template>
  <header class="topbar" :class="{ 'tb-hero': ui.heroOn }" :style="tbHeroStyle">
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

      <nav class="top-nav" v-if="ui.mode === 'blog'">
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
          <Icon name="check" :size="10" stroke="2.4" />{{ ui.mode === 'blog' ? '公开' : '全部' }}
        </span>
        <span class="kbd">⌘K</span>
        <KbSearchResult v-if="ui.mode === 'kb' && kbSearchOpen" :query="kbQuery" :results="kbResults"
          :loading="kbSearching" :error="kbSearchErr" @pick="pickHit" @close="closeKbSearch" />
      </div>

      <div class="tb-slot"></div>

      <div class="tb-right">
        <template v-if="ui.mode === 'blog'">
          <div class="tb-visitor">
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
            <button v-if="auth.loggedIn" class="avatar" :title="auth.isAuthor ? '账号设置（改头像/资料）' : '账号与个性化设置'" @click="openAccount()">
              <img v-if="account.hasAvatar" :src="account.avatarUrl" alt="avatar" />
              <span v-else class="av-in">{{ auth.user?.username?.[0]?.toUpperCase() || account.data?.name?.[0] || '萤' }}</span>
            </button>
          </div>
        </template>
        <template v-else>
          <div class="tb-author" style="display:flex;align-items:center;gap:8px">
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
            <button class="icon-btn" @click="ui.toggleTheme()" title="切换主题（亮/暗）"><Icon name="moon" :size="16" /></button>
            <button class="icon-btn" :class="{ active: kb.group === 'settings' }" @click="kb.toggleSettings()" title="设置"><Icon name="gear" :size="16" /></button>
            <button class="avatar" title="账号设置" @click="ui.setSettingsTab('account'); kb.openSettings()">
              <img v-if="account.hasAvatar" :src="account.avatarUrl" alt="avatar" />
              <span v-else class="av-in">{{ auth.user?.username?.[0]?.toUpperCase() || account.data?.name?.[0] || '萤' }}</span>
            </button>
            <button class="icon-btn" title="退出登录" @click="auth.logout()"><Icon name="logout" :size="16" /></button>
          </div>
        </template>
      </div>
    </div>
  </header>
</template>

<style scoped>
/* 初始页在线：顶栏抬到封面(z60)之上，才能随下滑「盖过欢迎页」呈现 */
.topbar.tb-hero{z-index:70}
/* 后端连接状态点（N17） */
.hd-wrap{position:relative;display:inline-flex}
.hd{width:26px;height:26px;border-radius:9px;display:grid;place-items:center;border:1px solid var(--line);background:var(--paper);cursor:default;transition:all var(--dur-fast)}
.hd-down{cursor:pointer}
.hd-down:hover{border-color:#FF375F;box-shadow:0 0 0 3px rgba(255,55,95,.12)}
.hd-dot{width:9px;height:9px;border-radius:50%;flex-shrink:0}
.hd-dot-ok{background:#30D158;box-shadow:0 0 0 3px rgba(48,209,88,.18);animation:hdpulse 2.4s ease-in-out infinite}
.hd-dot-down{background:#FF375F;box-shadow:0 0 0 3px rgba(255,55,95,.15)}
.hd-dot-checking{background:var(--ink-3);animation:hdpulse 1.2s ease-in-out infinite}
@keyframes hdpulse{0%,100%{opacity:1}50%{opacity:.45}}
.hd-card{position:absolute;top:calc(100% + 8px);right:0;z-index:90;width:216px;padding:14px;border-radius:13px;background:var(--paper);border:1px solid var(--line);box-shadow:0 20px 48px -14px rgba(20,22,40,.4);display:flex;flex-direction:column;gap:8px}
.hd-card b{font-size:12.5px;color:var(--ink)}
.hd-card p{font-size:11.5px;color:var(--ink-3);line-height:1.6;margin:0}
</style>
