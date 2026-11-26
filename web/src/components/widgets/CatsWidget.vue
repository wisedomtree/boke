<script setup lang="ts">
// 侧栏组件：分类（第29轮 n3 从 WidgetBox 拆分）。
// 数据接口：分类聚合来自 blog store（真实文章统计，不写死）；wid 为统一组件接口（max/showCount 预留）。
import { computed, onMounted } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import GroupDetail from './GroupDetail.vue'
import type { WidgetItem } from '@/stores/ui'

const props = defineProps<{ wid: WidgetItem; mode?: 'inline' | 'detail' }>()
const blog = useBlogStore()
const ui = useUiStore()
const isDetail = computed(() => props.mode === 'detail')

// loadMeta 幂等守卫在 store 内：多组件并发挂载只发一次请求
onMounted(() => { blog.loadMeta() })

const maxCat = computed(() => Math.max(1, ...blog.categories.map((c) => c.v)))
</script>

<template>
  <template v-if="!isDetail">
    <div class="wt"><span class="ic"><Icon name="cat" :size="12" /></span>分类
      <button class="wt-exp" type="button" title="放大" aria-label="放大分类面板"
        @click="ui.openWidgetPopup('cats')"><Icon name="expand" :size="11" /></button>
    </div>
    <div v-for="c in blog.categories" :key="c.k" class="cat-row" :class="{ active: blog.filterCat === c.k }"
      @click="blog.setCat(blog.filterCat === c.k ? '' : c.k)">
      <span class="nm">{{ c.k }}</span>
      <span class="bar"><i :style="{ width: Math.max(8, Math.round(c.v / maxCat) * 8) + '%' }"></i></span>
      <span class="cc">{{ c.v }}</span>
    </div>
    <div v-if="blog.categories.length === 0" class="set-hint" style="padding:4px 2px">暂无分类</div>
  </template>
  <GroupDetail v-else kind="cat" />
</template>
