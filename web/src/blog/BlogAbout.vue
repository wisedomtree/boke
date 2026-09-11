<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useKbStore } from '@/stores/kb'
import { aboutApi } from '@/api/about'
import { renderMarkdown } from '@/utils/markdown'
import { useAccountStore } from '@/stores/account'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const account = useAccountStore()
const auth = useAuthStore()
const kb = useKbStore()
const title = ref('关于')
const content = ref('')
const loading = ref(true)
const html = computed(() => renderMarkdown(content.value))

// N16：关于页空态——内容为空时引导去博客设置（关于）中编辑
function editAbout() {
  if (!auth.isAuthor) { ui._pendingKb = true; auth.gateOpen = true; return }
  ui.goMode('kb')
  kb.openSettings()
  ui.setBlogTab('about')
}

onMounted(async () => {
  try {
    const a = await aboutApi.get()
    title.value = a.title
    content.value = a.content
  } catch { /* 保持默认 */ }
  loading.value = false
  if (!account.ready) account.load()
})
</script>

<template>
  <div class="ab-card">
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
</template>

<style scoped>
.ab-card{background:var(--paper);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);padding:40px 48px}
.about-head{display:flex;align-items:center;gap:14px;padding-bottom:22px;border-bottom:1px solid var(--line);margin-bottom:24px}
.about-ico{width:44px;height:44px;border-radius:13px;background:var(--brand);display:grid;place-items:center;color:#fff;box-shadow:0 10px 20px -8px rgba(94,92,230,.55);flex-shrink:0}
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
