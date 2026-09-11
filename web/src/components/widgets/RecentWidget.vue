<script setup lang="ts">
// 侧栏组件：最新发表（第29轮 n3 从 WidgetBox 拆分）。
// 数据接口：文章列表来自 blog store.recent；点击行为经 ui.toast 提示（后续可接 openPost）。
import { onMounted } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import type { WidgetItem } from '@/stores/ui'

defineProps<{ wid: WidgetItem }>()
const blog = useBlogStore()
const ui = useUiStore()

onMounted(() => { blog.loadMeta() })

// T26 需求④：分类色块降饱和（与 PostCard.catGrad 保持一致）
// 第31轮：图标背景改为「品牌渐变」，跟随主题色（紫→蓝→青绿），不再使用固定分类色
const emoji: Record<string, string> = { article: '📘', project: '🚀', video: '🎬', music: '🎵', link: '🔗' }
const typeL: Record<string, string> = { article: '文章', project: '项目', video: '视频', music: '音乐', link: '链接' }
function grad() { return 'linear-gradient(135deg,var(--brand),var(--brand-2))' }
function short(s: string) { return (s || '').slice(5, 10).replace('-', '-') }
</script>

<template>
  <div class="wt"><span class="ic"><Icon name="clock" :size="12" /></span>最新发表
    <button class="wt-exp" type="button" title="放大" aria-label="放大最新发表面板"
      @click="ui.openWidgetPopup('recent')"><Icon name="expand" :size="11" /></button>
  </div>
  <div class="br-recent">
    <div v-for="p in blog.recent" :key="p.id" class="br-item" @click="ui.toast('打开文章：' + p.title)">
      <div class="bd" :style="{ background: grad() }">{{ emoji[p.content_type] || '📄' }}</div>
      <div>
        <div class="bt">{{ p.title }}</div>
        <div class="bm">{{ short(p.updated_at) }} · {{ typeL[p.content_type] || p.content_type }}</div>
      </div>
    </div>
    <div v-if="blog.recent.length === 0" class="bm" style="padding:6px">暂无文章</div>
  </div>
</template>
