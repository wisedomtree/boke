<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { blogApi } from '@/api/blog'
import { renderMarkdown, wordCount, parseToc } from '@/utils/markdown'
import { useUiStore } from '@/stores/ui'
import type { BlogPost } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import TocPanel from '@/components/Ui/TocPanel.vue'

const route = useRoute()
const router = useRouter()
const ui = useUiStore()
const post = ref<BlogPost | null>(null)
const loading = ref(true)
const html = computed(() => (post.value ? renderMarkdown(post.value.content) : ''))
const meta = computed(() => post.value)
const toc = computed(() => {
  if (!post.value) return []
  if (Array.isArray(post.value.toc) && post.value.toc.length > 0) return post.value.toc
  return parseToc(post.value.content)
})

onMounted(async () => {
  try {
    post.value = await blogApi.post(String(route.params.id))
  } catch { post.value = null }
  loading.value = false
})
function short(s: string) { return (s || '').slice(0, 10) }
</script>

<template>
  <div class="page-post" :data-theme="ui.theme">
    <div class="pp-wrap">
      <aside class="pp-toc">
        <TocPanel v-if="post && toc.length > 0" :toc="toc" />
      </aside>

      <div class="post-card">
        <button class="btn btn-primary back" @click="router.push('/')"><Icon name="arrow-back" :size="15" />返回</button>
        <div v-if="loading" class="empty"><div class="spin"></div></div>
        <template v-else-if="post">
          <div class="pc-head">
            <div class="post-tags">
              <span class="pill pill-blue">{{ meta?.content_type }}</span>
              <span v-for="t in post.tags" :key="t" class="pill pill-gray">{{ t }}</span>
            </div>
            <h1>{{ post.title }}</h1>
            <div class="pc-met">
              <span class="m"><Icon name="calendar" :size="13" />{{ short(post.updated_at) }}</span>
              <span class="m"><Icon name="doc" :size="13" />{{ wordCount(post.content) }} 字 · {{ post.read_minutes }} 分钟</span>
              <span class="m"><Icon name="cat" :size="13" />{{ post.category }}</span>
            </div>
          </div>
          <div class="pc-body md-doc" v-html="html"></div>
        </template>
        <div v-else class="empty"><div class="big">🔒</div>文章不存在或未公开</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page-post{min-height:100vh;padding:48px 28px 80px;background:#f4f1ff;transition:background var(--dur-mid)}
.page-post[data-theme=dark]{background:#10131D}
.pp-wrap{max-width:1280px;margin:0 auto;display:flex;gap:24px;justify-content:center;align-items:flex-start}
.pp-toc{width:220px;flex-shrink:0;position:sticky;top:48px;align-self:flex-start}
.back{margin-bottom:20px}
.post-card{max-width:720px;width:100%;background:var(--surface-2);border:1px solid var(--line);border-radius:16px;box-shadow:var(--paper-shadow);padding:44px 52px}
.pc-head{border-bottom:1px solid var(--line);padding-bottom:22px;margin-bottom:24px}
.post-tags{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.pc-head h1{font-size:30px;font-weight:800;letter-spacing:-.6px;line-height:1.3;margin-bottom:14px;color:var(--ink)}
.pc-met{display:flex;gap:18px;font-size:12px;color:var(--ink-3)}
.pc-met .m{display:flex;align-items:center;gap:5px}
@media(max-width:1100px){.pp-toc{display:none}}
@media(max-width:720px){.post-card{padding:26px 24px}}
</style>
