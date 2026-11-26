<script setup lang="ts">
import { computed, onMounted, ref, type ComponentPublicInstance } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore, type WidgetPage } from '@/stores/ui'
import { useAccountStore } from '@/stores/account'
import type { AccountLink } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import WidgetBox from '@/components/widgets/WidgetBox.vue'
import { useL2Glass } from '@/composables/useL2Glass'

const blog = useBlogStore()
const ui = useUiStore()
const account = useAccountStore()

// 当前渲染页（文章详情/关于/首页），决定使用哪套组件方案
const renderPage = computed<WidgetPage>(() =>
  blog.currentPost ? 'detail' : ui.blogView === 'about' ? 'about' : 'home')
const leftWidgets = computed(() =>
  [...ui.widgetsOf(renderPage.value)].filter((w) => w.slot === 'left' && w.enabled).sort((a, b) => a.order - b.order))
const nameInitial = computed(() => {
  const n = (account.data?.name || '?').trim()
  return n ? n[0] : '?'
})

const socials: { k: 'github' | 'rss' | 'mail'; t: string }[] = [
  { k: 'github', t: 'GitHub' },
  { k: 'rss', t: 'RSS' },
  { k: 'mail', t: 'Email' },
]
// 可展示的社交链接：按「展示」开关过滤
const shownLinks = computed(() => account.links.filter((l) => l.show && !!l.url))

function openLink(l: AccountLink) {
  if (!l.url) { ui.toast(`尚未配置 ${l.label || l.id} 链接，可在知识库设置中填写`); return }
  window.open(l.url, '_blank', 'noopener')
}
function linkIcon(id: string): string {
  return socials.some((s) => s.k === id) ? id : 'link'
}

onMounted(() => {
  if (!blog.meta) blog.loadMeta()
  if (!account.ready) account.load()
})

// 图层2 玻璃（可选，默认关）：作用于左栏所有卡片（资料卡 + 组件卡）。用 id→元素 的表收集 v-for 卡片。
const profileEl = ref<HTMLElement | null>(null)
const cardEls = ref<Record<string, HTMLElement>>({})
function setCard(id: string, el: Element | ComponentPublicInstance | null) {
  const e = el as HTMLElement | null
  if (e) cardEls.value[id] = e
  else delete cardEls.value[id]
}
useL2Glass(() => [profileEl.value, ...leftWidgets.value.map((w) => cardEls.value[w.id])])
</script>

<template>
  <div class="blog-side">
    <div ref="profileEl" class="lcard w-prof">
      <div class="w-ava" :data-style="account.data?.avatar_style || 'ring'">
        <img v-if="account.hasAvatar" :src="account.avatarUrl" alt="avatar" />
        <span v-else class="face">{{ nameInitial }}</span>
      </div>
      <div class="w-name">{{ account.data?.name || '…' }}</div>
      <div class="w-bio">{{ account.data?.bio || '…' }}</div>
      <div class="w-social">
        <a v-for="l in shownLinks" :key="l.id" :title="l.label || l.id" @click="openLink(l)">
          <Icon :name="linkIcon(l.id)" :size="15" />
        </a>
      </div>
    </div>

    <!-- 第53轮：组件换套用 TransitionGroup——移出者留在原槽位向左侧滑出，其余上移补位；
         插入者先占位（FLIP 让下方下移让位），自身延迟一拍从左侧滑入（动画见 app.css 的 wset-*） -->
    <TransitionGroup name="wset-l" tag="div" class="wgroup">
      <div v-for="w in leftWidgets" :key="w.id" class="lcard" :ref="(el) => setCard(w.id, el)">
        <WidgetBox :wid="w" />
      </div>
    </TransitionGroup>
  </div>
</template>
