<script setup lang="ts">
// 设置页中栏顶栏的子页签条：页签定义统一来自 settingsTabs.ts，
// 这里只负责「按当前顶级分类取对应页签组 → 点击写回 store」。
// 没有子页签的分类（账号 / 检索 / 编译 / 基础设施…）不渲染任何东西，顶栏保持零高度。
import { computed } from 'vue'
import { useUiStore, type AiZone, type BlogTab, type PersonalTab, type WidgetPage } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import Icon from '@/components/Ui/Icon'
import {
  AI_TABS, BLOG_TABS, PERSONAL_TABS, SIDEBAR_TABS, resolveSettingsTab, type SubTab,
} from './settingsTabs'

const ui = useUiStore()
const auth = useAuthStore()

const tab = computed(() => resolveSettingsTab(ui.settingsTab, auth.isAuthor))

const tabs = computed<readonly SubTab<string>[]>(() => {
  switch (tab.value) {
    case 'personal': return PERSONAL_TABS
    case 'ai': return AI_TABS
    case 'blog': return BLOG_TABS
    case 'sidebar': return SIDEBAR_TABS
    default: return []
  }
})

// 当前高亮项：每个分类各有一套独立的「当前子页签」，互不覆盖
const active = computed(() => {
  switch (tab.value) {
    case 'personal': return ui.personalTab
    case 'ai': return ui.aiZone
    case 'blog': return ui.blogTab
    case 'sidebar': return ui.widgetPage
    default: return ''
  }
})

function pick(k: string) {
  switch (tab.value) {
    case 'personal': ui.setPersonalTab(k as PersonalTab); break
    case 'ai': ui.setAiZone(k as AiZone); break
    case 'blog': ui.setBlogTab(k as BlogTab); break
    case 'sidebar': ui.setWidgetPage(k as WidgetPage); break
  }
}
</script>

<template>
  <div v-if="tabs.length" class="mid-top set-top">
    <div class="mt-tabs">
      <button v-for="t in tabs" :key="t.k" class="mt-tb" :class="{ active: active === t.k }" @click="pick(t.k)">
        <Icon v-if="t.ic" :name="t.ic" :size="12" />{{ t.t }}
      </button>
    </div>
  </div>
</template>
