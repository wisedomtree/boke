<script setup lang="ts">
// 侧栏组件：目录（第29轮 n3 从 WidgetBox 拆分）。
// 数据接口：联动 blog store.currentPost——目录事实来源为 post.toc，缺省由内容解析（parseToc）兜底。
import { computed } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import TocPanel from '@/components/Ui/TocPanel.vue'
import type { WidgetItem } from '@/stores/ui'
import { parseToc } from '@/utils/markdown'

defineProps<{ wid: WidgetItem }>()
const blog = useBlogStore()
const ui = useUiStore()

const tocOfCurrent = computed(() => {
  const p = blog.currentPost
  if (!p) return []
  if (Array.isArray(p.toc) && p.toc.length > 0) return p.toc
  return parseToc(p.content || '')
})
</script>

<template>
  <div class="wt"><span class="ic"><Icon name="toc" :size="12" /></span>目录
    <button class="wt-exp" type="button" title="放大" aria-label="放大数据目录面板"
      @click="ui.openWidgetPopup('toc')"><Icon name="expand" :size="11" /></button>
  </div>
  <TocPanel v-if="blog.currentPost" :toc="tocOfCurrent" />
  <div v-else class="set-hint" style="padding:4px 2px">打开一篇文章后，这里会显示它的目录。</div>
</template>
