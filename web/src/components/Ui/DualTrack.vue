<script setup lang="ts">
import { computed } from 'vue'

// 双轨状态：索引轨 + 编译轨。
//  - LLMwiki：indexed 缺省，用 status(pending/indexing/ready/failed) 推导索引轨。
//  - 收集：   给定 indexed(bool, 是否已进入 LLMwiki) + compiled。
// chip 变体用于宽上下文（卡片/头部/日志），dot 变体用于窄列表（左栏）。
const props = withDefaults(defineProps<{
  status?: string          // LLMwiki 用：pending|indexing|ready|failed
  indexed?: boolean        // 收集用：是否已进入 LLMwiki（索引轨）
  compiled?: boolean       // 编译轨：是否已生成整理词条
  variant?: 'chip' | 'dot'
}>(), { status: 'pending', indexed: undefined, compiled: false, variant: 'chip' })

const INDEX: Record<string, { t: string; c: string }> = {
  pending: { t: '待索引', c: 'gray' },
  indexing: { t: '索引中', c: 'blue' },
  ready: { t: '已索引', c: 'blue' },
  failed: { t: '失败', c: 'red' },
}
// 索引轨是否"已就绪/已收录"——只有此时才展示编译轨
const activeIdx = computed(() => {
  if (typeof props.indexed === 'boolean') return props.indexed
  return props.status === 'ready' || props.status === 'indexing'
})
const idx = computed(() => {
  if (typeof props.indexed === 'boolean') {
    return props.indexed ? { t: '已收录', c: 'blue' } : { t: '待收录', c: 'gray' }
  }
  return INDEX[props.status] || { t: props.status, c: 'gray' }
})
const cmp = computed(() => (props.compiled ? { t: '已编译', c: 'green' } : { t: '未编译', c: 'orange' }))
</script>

<template>
  <span v-if="variant === 'chip'" class="dt">
    <span class="dt-chip" :class="idx.c"><i class="dt-dot" :class="idx.c"></i>{{ idx.t }}</span>
    <span v-if="activeIdx" class="dt-chip" :class="cmp.c"><i class="dt-dot" :class="cmp.c"></i>{{ cmp.t }}</span>
  </span>
  <span v-else class="dt-dots">
    <i class="dt-dot" :class="idx.c" :title="idx.t"></i>
    <i v-if="activeIdx" class="dt-dot" :class="cmp.c" :title="cmp.t"></i>
  </span>
</template>

<style scoped>
.dt{display:inline-flex;align-items:center;gap:4px;flex-shrink:0}
.dt-chip{display:inline-flex;align-items:center;gap:4px;font-size:10px;font-weight:700;padding:1px 7px;border-radius:99px;white-space:nowrap}
.dt-chip.gray{color:#6b6d82;background:rgba(30,32,50,.07)}
.dt-chip.blue{color:#0A84FF;background:rgba(10,132,255,.12)}
.dt-chip.green{color:#179a3b;background:rgba(48,209,88,.14)}
.dt-chip.orange{color:#c97a08;background:rgba(255,159,10,.14)}
.dt-chip.red{color:#FF375F;background:rgba(255,55,95,.12)}
.dt-dot{width:6px;height:6px;border-radius:50%;flex-shrink:0;display:inline-block}
.dt-dot.gray{background:#9A9BB0}
.dt-dot.blue{background:#0A84FF}
.dt-dot.green{background:var(--mint,#30D158)}
.dt-dot.orange{background:#FF9F0A}
.dt-dot.red{background:#FF375F}
.dt-dots{display:inline-flex;align-items:center;gap:3px;flex-shrink:0}
.dt-dots .dt-dot.blue{animation:dtpulse 1.2s ease-in-out infinite}
@keyframes dtpulse{50%{opacity:.35}}
</style>