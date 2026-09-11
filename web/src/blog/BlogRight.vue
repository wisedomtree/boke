<script setup lang="ts">
import { computed } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore, type WidgetPage } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import WidgetBox from '@/components/widgets/WidgetBox.vue'

const blog = useBlogStore()
const ui = useUiStore()
// 当前渲染页（文章详情/关于/首页），决定使用哪套组件方案
const renderPage = computed<WidgetPage>(() =>
  blog.currentPost ? 'detail' : ui.blogView === 'about' ? 'about' : 'home')
const rightWidgets = computed(() =>
  [...ui.widgetsOf(renderPage.value)].filter((w) => w.slot === 'right' && w.enabled).sort((a, b) => a.order - b.order))
</script>

<template>
  <div class="wstack blog-side">
    <div v-for="w in rightWidgets" :key="w.id" class="widget-c">
      <WidgetBox :wid="w" />
    </div>
    <div v-if="rightWidgets.length === 0" class="widget-c">
      <div class="wt"><span class="ic"><Icon name="blog" :size="12" /></span>关于本站</div>
      <div class="about-t">右侧组件已全部隐藏，可在「个性化 → 侧栏组件」中恢复。</div>
    </div>
  </div>
</template>
