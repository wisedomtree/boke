<script setup lang="ts">
// 占位面板的共同骨架：只画内容骨架，不放说明性文案与调试信息——
// 布局阶段让区域结构自己说话，真实面板接入时直接替换本组件内容。
import { computed } from 'vue'

const props = defineProps<{ rows?: number }>()
const rowCount = computed(() => props.rows ?? 5)
const WIDTHS = [92, 74, 86, 63, 80]
function width(n: number) {
  return `${WIDTHS[(n - 1) % WIDTHS.length]}%`
}
</script>

<template>
  <div class="wp" aria-hidden="true">
    <div v-for="n in rowCount" :key="n" class="wp-skel" :style="{ width: width(n) }" />
  </div>
</template>

<style scoped>
.wp{flex:1;min-height:0;overflow:auto;padding:14px 12px;display:flex;flex-direction:column;gap:9px}
.wp-skel{height:9px;border-radius:5px;background:repeating-linear-gradient(90deg,var(--surface-4) 0 12px,transparent 12px 20px);opacity:.8}
</style>
