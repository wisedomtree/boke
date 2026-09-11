<script setup lang="ts">
import { computed } from 'vue'
import { useBlogStore } from '@/stores/blog'
import type { DocListItem } from '@/api/types'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useKbStore } from '@/stores/kb'
import Icon from '@/components/Ui/Icon'

const props = defineProps<{ post: DocListItem }>()
const blog = useBlogStore()
const ui = useUiStore()
const auth = useAuthStore()
const kb = useKbStore()

// N23：作者快速编辑——从博客卡片直达知识库编辑态
function quickEdit(ev: MouseEvent) {
  ev.stopPropagation()
  if (!auth.isAuthor) { ui._pendingKb = true; auth.gateOpen = true; return }
  ui.goMode('kb')
  kb.setGroup('mine')
  void kb.openDoc(props.post.id)   // openDoc 默认进入编辑
}

const typeMeta: Record<string, { l: string; c: string }> = {
  article: { l: '文章', c: 'pill-blue' },
  project: { l: '项目', c: 'pill-pink' },
  video: { l: '视频', c: 'pill-mint' },
  music: { l: '音乐', c: 'pill-teal' },
  link: { l: '链接', c: 'pill-warm' },
}
const catGrad = { 技术: '#0A84FF', 设计: '#FF375F', 生活: '#FF9F0A', 偏好: '#30B0C7' } as Record<string, string>
const emoji: Record<string, string> = {
  article: '📘', project: '🚀', video: '🎬', music: '🎵', link: '🔗',
}
// 克制化卡片头：去掉「分类色 × 品牌色」的彩色双色混合，改用单一色相的柔化处理——
// 深色走「低对比单色洗染 + 白字」，浅色走「低饱和彩纸 + 深字」，整体更简约、降噪
// T26 需求④：混色比例同步调低（浅 24/12 → 16/8，深 66/40 → 56/34），配合基色降饱和
const grad = computed(() => {
  const base = catGrad[props.post.category] || '#5E5CE6'
  if (ui.theme === 'dark') {
    return `linear-gradient(135deg, color-mix(in srgb, ${base} 56%, #000), color-mix(in srgb, ${base} 34%, #16172a))`
  }
  return `linear-gradient(135deg, color-mix(in srgb, ${base} 16%, var(--paper)), color-mix(in srgb, ${base} 8%, var(--paper)))`
})
const meta = computed(() => props.post.content_type as string)
const tm = computed(() => typeMeta[props.post.content_type] || typeMeta.article)
// 标题下方简介：取后端 excerpt，清洗 markdown 记号；为空时给出中性占位
const intro = computed(() => {
  const raw = (props.post.excerpt || '').trim()
  const clean = raw
    .replace(/[#>*`~]{1,6}/g, ' ')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/\s+/g, ' ')
    .trim()
  return clean || '点击进入阅读全文，了解详情。'
})

function open() {
  if (props.post.content_type === 'music') { ui.toast('原型：正在播放'); return }
  if (props.post.content_type === 'link') { ui.toast('原型：外部链接'); return }
  // 就地打开：详情显示在博客中栏，右侧目录组件联动
  blog.openPost(props.post.id)
}
function shortDate(s: string) {
  return (s || '').slice(5, 10).replace('-', '-')
}
// 卡片头背景：有封面则用封面图（cover 为 /api/images/... 相对路径），否则回退分类渐变
const headStyle = computed(() => {
  if (props.post.cover) {
    return { backgroundImage: `url(${props.post.cover})`, backgroundSize: 'cover', backgroundPosition: 'center' }
  }
  return { background: grad.value }
})
</script>

<template>
  <article class="ccard" :class="{ 'has-cover': !!post.cover, 'cols-2': ui.layout === 'cols-2' }" @click="open">
    <button v-if="auth.isAuthor" class="cc-edit" title="在知识库中编辑" @click="quickEdit"><Icon name="pencil" :size="12" /></button>
    <div class="cchead" :style="headStyle">
      <template v-if="post.content_type === 'video' && !post.cover">
        <div class="vthumb"><div class="vplay"><Icon name="play" :size="16" stroke="0" /></div></div>
        <div class="vbar"><i></i></div>
      </template>
      <span v-else-if="!post.cover" class="emo">📄</span>
      <span class="bt">{{ tm.l }}</span>
      <span v-if="post.cover" class="cc-times">封面</span>
    </div>
    <div class="cb">
      <div class="row">
        <span class="pill" :class="tm.c">{{ tm.l }}</span>
        <span class="pill pill-gray" style="margin-left:auto">{{ post.category }}</span>
      </div>
      <h4>{{ post.title }}</h4>
      <p class="cd">{{ intro }}</p>
      <div class="meta">
        <span class="m"><Icon name="calendar" :size="12" />{{ shortDate(post.updated_at) }}</span>
        <span class="m"><Icon name="eye" :size="12" />{{ post.public ? '公开' : '私密' }}</span>
      </div>
    </div>
  </article>
</template>

<style scoped>
/* N23：快速编辑入口——悬停卡片时浮现右上角铅笔 */
.ccard{position:relative}
.cc-edit{position:absolute;top:10px;right:10px;z-index:3;width:26px;height:26px;border-radius:8px;
  display:grid;place-items:center;color:#fff;background:rgba(20,22,40,.42);backdrop-filter:blur(6px);
  border:1px solid rgba(255,255,255,.28);cursor:pointer;opacity:0;transform:translateY(-3px);
  transition:opacity var(--dur-fast) ease,transform var(--dur-fast) ease,background var(--dur-fast) ease}
.ccard:hover .cc-edit{opacity:1;transform:none}
.cc-edit:hover{background:rgba(94,92,230,.85)}
.cc-times{position:absolute;bottom:9px;right:10px;font-size:10px;font-weight:700;background:rgba(0,0,0,.32);backdrop-filter:blur(6px);padding:2px 8px;border-radius:99px;color:#fff}
</style>
