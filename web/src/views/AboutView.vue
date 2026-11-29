<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { aboutApi } from '@/api/about'
import { renderMarkdown } from '@/utils/markdown'
import { useAccountStore } from '@/stores/account'
import TopBar from '@/components/TopBar.vue'
import BlogLeft from '@/blog/BlogLeft.vue'
import BlogRight from '@/blog/BlogRight.vue'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const account = useAccountStore()
const title = ref('关于')
const content = ref('')
const loading = ref(true)
const html = computed(() => renderMarkdown(content.value))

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
  <div class="page-about" :data-theme="ui.theme">
    <TopBar />
    <div class="ab-stage">
      <!-- 左栏：真实博客侧栏 -->
      <aside class="ab-side"><BlogLeft /></aside>

      <!-- 中列：关于内容 -->
      <main class="ab-main">
        <div class="about-card">
          <div class="about-head">
            <div class="about-ico"><Icon name="blog" :size="18" /></div>
            <div>
              <h1>{{ title }}</h1>
              <div class="about-sub">{{ account.data?.name || 'Boke' }} · 一处沉淀，多形态绽放</div>
            </div>
          </div>
          <div v-if="loading" class="empty"><div class="spin"></div></div>
          <div v-else class="about-body md-doc" v-html="html"></div>
        </div>
      </main>

      <!-- 右栏：真实博客侧栏 -->
      <aside class="ab-side"><BlogRight /></aside>
    </div>
  </div>
</template>

<style scoped>
.page-about{--tb-top:0;--tb-h:58px;--tb-gap:14px;--sw:min(var(--blog-cap,2000px),calc(100% - 2*var(--pad,100px)));--tb-radius:0 0 var(--r-card,14px) var(--r-card,14px);--tb-edge-top:transparent;--tb-shadow:0 1px 2px rgba(31,35,60,.05);min-height:100vh;padding:calc(var(--tb-h,58px) + var(--tb-gap,14px)) 0 80px;background:linear-gradient(160deg,#F4F1FF,#EDF1FF);transition:background var(--dur-mid)}
.page-about[data-theme=dark]{background:#10131D}
.page-about .topbar{background:linear-gradient(180deg,rgba(255,255,255,.09),rgba(255,255,255,0) 40%),color-mix(in srgb,var(--glass-bg) calc(var(--tb-a,1) * 100%),transparent);backdrop-filter:saturate(1.6);-webkit-backdrop-filter:saturate(1.6);border-color:transparent;border-bottom:1px solid var(--line)}
.ab-stage{display:grid;grid-template-columns:var(--b-l,300px) minmax(0,1fr) var(--b-r,300px);gap:var(--gap,14px);align-items:start;max-width:min(var(--blog-cap,2000px),calc(100% - 2*var(--pad,100px)));margin:0 auto;padding-inline:14px}
.ab-side{min-width:0}
.ab-main{min-width:0}
.about-card{background:var(--surface-2);border:1px solid var(--line);border-radius:calc(var(--r-card,14px));box-shadow:var(--paper-shadow);padding:40px 48px}
.about-head{display:flex;align-items:center;gap:14px;padding-bottom:22px;border-bottom:1px solid var(--line);margin-bottom:24px}
.about-ico{width:44px;height:44px;border-radius:13px;background:var(--brand);display:grid;place-items:center;color:#fff;box-shadow:0 10px 20px -8px color-mix(in srgb,var(--brand) 55%,transparent);flex-shrink:0}
.about-ico svg{width:20px;height:20px}
.about-head h1{font-size:24px;font-weight:800;letter-spacing:-.4px}
.about-sub{font-size:12px;color:var(--ink-3);margin-top:3px}
.about-body{max-width:none}
@media(max-width:1100px){.ab-stage{grid-template-columns:var(--b-l,300px) 1fr}.ab-side:last-child{display:none}}
@media(max-width:800px){.ab-stage{grid-template-columns:1fr}.ab-side:first-child{display:none}.about-card{padding:26px 24px}}
</style>
