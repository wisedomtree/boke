<script setup lang="ts">
import { computed, ref, type ComponentPublicInstance } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore, type WidgetPage } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import WidgetBox from '@/components/widgets/WidgetBox.vue'
import { useL2Glass } from '@/composables/useL2Glass'

const blog = useBlogStore()
const ui = useUiStore()
// 当前渲染页（文章详情/关于/首页），决定使用哪套组件方案
const renderPage = computed<WidgetPage>(() =>
  blog.currentPost ? 'detail' : ui.blogView === 'about' ? 'about' : 'home')
const rightWidgets = computed(() =>
  [...ui.widgetsOf(renderPage.value)].filter((w) => w.slot === 'right' && w.enabled).sort((a, b) => a.order - b.order))

// 图层2 玻璃（可选，默认关）：作用于右栏所有组件卡片
const cardEls = ref<Record<string, HTMLElement>>({})
function setCard(id: string, el: Element | ComponentPublicInstance | null) {
  const e = el as HTMLElement | null
  if (e) cardEls.value[id] = e
  else delete cardEls.value[id]
}
useL2Glass(() => rightWidgets.value.map((w) => cardEls.value[w.id]))
</script>

<template>
  <div class="wstack blog-side">
    <!-- 第53轮：与左栏同构的组件换套（向右侧滑出/滑入），空态卡留在组外不被卷进过渡 -->
    <TransitionGroup name="wset-r" tag="div" class="wgroup">
      <div v-for="w in rightWidgets" :key="w.id" class="widget-c" :ref="(el) => setCard(w.id, el)">
        <WidgetBox :wid="w" />
      </div>
    </TransitionGroup>
    <div v-if="rightWidgets.length === 0" class="widget-c">
      <div class="wt"><span class="ic"><Icon name="blog" :size="12" /></span>关于本站</div>
      <div class="about-t">右侧组件已全部隐藏，可在「个性化 → 侧栏组件」中恢复。</div>
    </div>
  </div>
</template>
