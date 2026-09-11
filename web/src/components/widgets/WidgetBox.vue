<script setup lang="ts">
// 侧栏组件渲染器（第29轮 n3 动态化）：按 registry.component 动态挂载，自身不承载任何组件实现。
// 消费方（BlogLeft/BlogRight/SettingsBlog/SettingsPreview）接口不变：props { wid: WidgetItem }。
import { computed } from 'vue'
import { widgetDef } from './registry'
import type { WidgetItem } from '@/stores/ui'

const props = defineProps<{ wid: WidgetItem }>()
const comp = computed(() => widgetDef(props.wid.id)?.component)
</script>

<template>
  <component :is="comp" v-if="comp" :wid="wid" />
</template>
