<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useKbStore } from '@/stores/kb'
import { aboutApi } from '@/api/about'
import { renderMarkdown } from '@/utils/markdown'
import { useAccountStore } from '@/stores/account'
import Icon from '@/components/Ui/Icon'
import { useL2Glass } from '@/composables/useL2Glass'

const ui = useUiStore()
const account = useAccountStore()
const auth = useAuthStore()
const kb = useKbStore()
const title = ref('关于')
const content = ref('')
// 有缓存则首帧直接是终态（loading=false）：中区补间量到的就是正文的真实高度，
// 不会出现「先缩到加载态、正文到了再长高」的二次跳变（见 api/about.ts 的说明）
const cached = aboutApi.peek()
if (cached) { title.value = cached.title; content.value = cached.content }
const loading = ref(!cached)
const html = computed(() => renderMarkdown(content.value))

// N16：关于页空态——内容为空时引导去博客设置（关于）中编辑
function editAbout() {
  if (!auth.isAuthor) { ui._pendingKb = true; auth.gateOpen = true; return }
  ui.goMode('kb')
  kb.openSettings()
  ui.setBlogTab('about')
}

onMounted(async () => {
  if (cached) loading.value = false
  else {
    try {
      const a = await aboutApi.get()
      title.value = a.title
      content.value = a.content
    } catch { /* 保持默认 */ }
    loading.value = false
  }
  if (!account.ready) account.load()
})

// 图层2 玻璃（可选，默认关）：关于卡片与首页中栏同为「博客中间区域」的内容面，一并补齐覆盖面。
const abEl = ref<HTMLElement | null>(null)
useL2Glass(abEl)
</script>

<template>
  <div ref="abEl" class="ab-card mid-face" data-mid-face="about">
    <!-- .mid-body：内容只负责显隐；矩形补间由 .mid-face + useMidMorph 负责 -->
    <div class="mid-body">
    <div class="about-head">
      <div class="about-ico"><Icon name="blog" :size="18" /></div>
      <div>
        <h1>{{ title }}</h1>
        <div class="about-sub">{{ account.data?.name || 'Boke' }} · 一处沉淀，多形态绽放</div>
      </div>
    </div>
    <div v-if="loading" class="empty"><div class="spin"></div></div>
    <div v-else-if="!content.trim()" class="ab-empty">
      <div class="big">🖋</div>
      <div>还没有填写「关于」内容。</div>
      <div class="es-sub">在博客设置 →「关于」中填写自我介绍、联系信息等。</div>
      <button class="btn btn-ghost es-btn" @click="editAbout"><Icon name="pencil" :size="13" />去填写</button>
    </div>
    <div v-else class="about-body md-doc" v-html="html"></div>
    </div>
  </div>
</template>

<style scoped>
.ab-card{background:var(--surface-2);border:1px solid var(--glass-edge);border-radius:var(--r-wid);box-shadow:var(--sh-card),var(--glass-glow,0 0 0 0 transparent);padding:40px 48px}
.about-head{display:flex;align-items:center;gap:14px;padding-bottom:22px;border-bottom:1px solid var(--line);margin-bottom:24px}
.about-ico{width:44px;height:44px;border-radius:13px;background:var(--brand);display:grid;place-items:center;color:#fff;box-shadow:0 10px 20px -8px color-mix(in srgb,var(--brand) 55%,transparent);flex-shrink:0}
.about-ico svg{width:20px;height:20px}
.about-head h1{font-size:var(--fs-xl);font-weight:800;letter-spacing:-.4px;color:var(--ink)}
.about-sub{font-size:var(--fs-xs);color:var(--ink-3);margin-top:3px}
.about-body{max-width:none}
.ab-empty{display:flex;flex-direction:column;align-items:center;gap:10px;padding:44px 20px;text-align:center;color:var(--ink-2);font-size:var(--fs-sm)}
.ab-empty .big{font-size:var(--fs-2xl)}
.es-sub{font-size:var(--fs-xs);color:var(--ink-3);line-height:1.7}
.es-btn{margin-top:8px}
@media(max-width:800px){.ab-card{padding:26px 24px}}
</style>
