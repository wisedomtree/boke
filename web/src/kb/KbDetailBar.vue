<script setup lang="ts">
// 知识库二级页统一详情头（第64轮）。
// 复用 .mid-top 的 52px 规格：返回永远在最左，高频主操作紧随其后，标题居中偏左，低频状态/图标操作靠右。
// 为什么单独成组件：记录编辑/阅读、收集预览、词条阅读原先各写一套头（54~110px、返回甚至在最右），
// 收敛到一处后，后续不会再出现「某页头突然变高」或「返回跑到右边」。
import Icon from '@/components/Ui/Icon'

defineProps<{
  title: string
  subtitle?: string
  backTitle?: string
  // wiki 双栏时返回已上移到页签栏最左，详情栏不再重复
  hideBack?: boolean
}>()
defineEmits<{ (e: 'back'): void }>()
</script>

<template>
  <div class="mid-top kdb">
    <button v-if="!hideBack" class="back-btn" :title="backTitle || '返回'" @click="$emit('back')">
      <Icon name="arrow-back" :size="13" />返回
    </button>
    <div v-if="$slots.actions" class="kdb-acts"><slot name="actions" /></div>
    <span v-if="!hideBack && $slots.actions" class="kdb-div"></span>
    <slot name="lead" />
    <div class="kdb-ctx">
      <div class="kdb-ttl" :title="title">{{ title }}</div>
      <div v-if="subtitle" class="kdb-sub" :title="subtitle">{{ subtitle }}</div>
    </div>
    <span class="mt-flex"></span>
    <div v-if="$slots.meta" class="kdb-meta"><slot name="meta" /></div>
  </div>
</template>

<style scoped>
.kdb-acts{display:flex;align-items:center;gap:6px;flex:none}
.kdb-div{width:1px;height:18px;background:var(--line);flex:none;margin:0 2px}
.kdb-ctx{min-width:0;display:flex;flex-direction:column;justify-content:center;gap:1px}
.kdb-ttl{font-size:13.5px;font-weight:800;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:min(420px,40vw)}
.kdb-sub{font-size:10.5px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:min(420px,40vw)}
.kdb-meta{display:flex;align-items:center;gap:7px;flex:none;min-width:0}
</style>
