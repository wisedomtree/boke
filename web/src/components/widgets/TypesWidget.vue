<script setup lang="ts">
// 侧栏组件：内容形态筛选（第29轮 n3 从 WidgetBox 拆分）。
// 数据接口：形态清单存 wid.config.types（作者层可编辑），缺省回退 DEFAULT_TYPES。
import { computed, onMounted } from 'vue'
import { useBlogStore } from '@/stores/blog'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import GroupDetail from './GroupDetail.vue'
import type { WidgetItem } from '@/stores/ui'
import { DEFAULT_TYPES, type TypeOption } from './registry'

const props = defineProps<{ wid: WidgetItem; mode?: 'inline' | 'detail' }>()
const blog = useBlogStore()
const ui = useUiStore()
const isDetail = computed(() => props.mode === 'detail')

onMounted(() => { blog.loadMeta() })

const typeOptions = computed(
  () => (props.wid.config?.types as TypeOption[] | undefined) || DEFAULT_TYPES)
</script>

<template>
  <template v-if="!isDetail">
    <div class="wt"><span class="ic"><Icon name="doc" :size="12" /></span>内容形态
      <button class="wt-exp" type="button" title="放大" aria-label="放大内容形态面板"
        @click="ui.openWidgetPopup('types')"><Icon name="expand" :size="11" /></button>
    </div>
    <div class="tag-cloud">
      <span v-for="w in typeOptions" :key="w.k" class="r-type" :class="{ active: blog.filterType === w.k }"
        @click="blog.setType(w.k)">{{ w.ico }} {{ w.k }}</span>
    </div>
  </template>
  <GroupDetail v-else kind="type" />
</template>
