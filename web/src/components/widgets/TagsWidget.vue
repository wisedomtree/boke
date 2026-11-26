<script setup lang="ts">
// 侧栏组件：标签云（第29轮 n3 从 WidgetBox 拆分）。
// 数据接口：标签聚合来自 blog store（真实文章统计）；wid 为统一组件接口（max 预留）。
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

onMounted(() => { blog.loadMeta() })
</script>

<template>
  <template v-if="!isDetail">
    <div class="wt"><span class="ic"><Icon name="tag" :size="12" /></span>标签
      <button class="wt-exp" type="button" title="放大" aria-label="放大标签面板"
        @click="ui.openWidgetPopup('tags')"><Icon name="expand" :size="11" /></button>
    </div>
    <div class="tag-cloud">
      <span v-for="t in blog.tags" :key="t.k" class="tag-item" :class="{ hot: t.v >= 2, active: blog.filterTag === t.k }"
        @click="blog.setTag(t.k)">{{ t.k }}</span>
    </div>
    <div v-if="blog.tags.length === 0" class="set-hint" style="padding:4px 2px">暂无标签</div>
  </template>
  <GroupDetail v-else kind="tag" />
</template>
