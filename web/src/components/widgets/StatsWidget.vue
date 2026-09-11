<script setup lang="ts">
// 侧栏组件：文章统计（第29轮 n3 从 WidgetBox 拆分）。
// 数据接口：文章数/分类数来自 blog store；字数为近期文章估算值（自足计算，不依赖接口）。
import { computed, onMounted } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import type { WidgetItem } from '@/stores/ui'

defineProps<{ wid: WidgetItem }>()
const blog = useBlogStore()
const ui = useUiStore()

onMounted(() => { blog.loadMeta() })

const totalWords = computed(() => blog.recent.reduce((s, r) => s + (r.excerpt ? r.excerpt.length * 20 : 0), 0) || 1200)
</script>

<template>
  <div class="wt"><span class="ic"><Icon name="chart" :size="12" /></span>文章统计
    <button class="wt-exp" type="button" title="放大" aria-label="放大文章统计面板"
      @click="ui.openWidgetPopup('stats')"><Icon name="expand" :size="11" /></button>
  </div>
  <div class="ws-grid">
    <div class="ws-cell"><b>{{ blog.meta?.total ?? blog.recent.length }}</b><span>文章</span></div>
    <div class="ws-cell"><b>{{ Math.max(1, Math.round(totalWords / 1000)) }}k</b><span>字数</span></div>
    <div class="ws-cell"><b>{{ blog.categories.length }}</b><span>分类</span></div>
  </div>
</template>

<style scoped>
.ws-grid{display:flex;gap:8px}
.ws-cell{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;padding:10px 4px;border-radius:10px;background:rgba(30,32,50,.04)}
.ws-cell b{font-size:17px;font-weight:800;color:var(--ink)}
.ws-cell span{font-size:10.5px;color:var(--ink-3)}
</style>
