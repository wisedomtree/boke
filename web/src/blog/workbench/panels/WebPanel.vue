<script setup lang="ts">
// 网页面板（M6）：抓取网页正文 → 只读预览 → 带入对话。
// 外部内容一律不可信：仅按纯文本展示，不渲染 HTML；不自动轮询。
import { onMounted, ref } from 'vue'
import { useWorkspacePanel } from '../usePanelContext'
import { workbenchApi, type PageExtract } from '../../../api/workbench'

const panel = useWorkspacePanel()
const input = ref('')
const question = ref('')
const page = ref<PageExtract | null>(null)
const loading = ref(false)
const error = ref('')

async function open(url?: string) {
  const target = (url ?? input.value).trim()
  if (!target) return
  loading.value = true
  error.value = ''
  try {
    page.value = await workbenchApi.page(target)
    input.value = page.value.final_url || target
  } catch (e) {
    page.value = null
    error.value = e instanceof Error ? e.message : '抓取失败'
  } finally {
    loading.value = false
  }
}

function ask() {
  if (!page.value) return
  panel.workspace.sendContext('chat', {
    kind: 'ask',
    question: question.value.trim() || `请总结这个网页的要点：${page.value.url}`,
    attachment: { kind: 'web', url: page.value.final_url || page.value.url,
                  title: page.value.title, fetchedAt: page.value.fetched_at },
  })
}

onMounted(() => {
  const p = panel.params
  if (p && 'url' in p) void open(p.url)
})
</script>

<template>
  <div class="wp">
    <div class="wp-bar">
      <input v-model="input" class="wp-url" type="url" placeholder="粘贴网页链接，回车抓取"
             @keyup.enter="open()" />
      <button class="wp-go" type="button" :disabled="loading" @click="open()">
        {{ loading ? '读取中' : '打开' }}
      </button>
    </div>

    <p v-if="error" class="wp-msg err">{{ error }}</p>
    <p v-else-if="!page" class="wp-msg">
      输入一个公开网页链接，抓取正文后可在对话里继续追问。内容为外部不可信数据，只读展示。
    </p>

    <template v-else>
      <div class="wp-head">
        <span class="wp-badge">外部 · 只读</span>
        <span class="wp-ts">{{ page.fetched_at.replace('T', ' ') }}</span>
      </div>
      <a class="wp-title" :href="page.final_url || page.url" target="_blank" rel="noreferrer noopener">
        {{ page.title || page.final_url }}
      </a>
      <div class="wp-ask">
        <input v-model="question" class="wp-q" placeholder="针对这页内容提问（可留空）"
               @keyup.enter="ask" />
        <button type="button" @click="ask">带到对话</button>
      </div>
      <pre class="wp-text">{{ page.text.slice(0, 8000) }}{{ page.truncated ? '\n…（已截断）' : '' }}</pre>
    </template>
  </div>
</template>

<style scoped>
.wp{flex:1;min-height:0;display:flex;flex-direction:column;gap:9px;padding:12px;overflow:auto}
.wp-bar{display:flex;gap:7px;flex-shrink:0}
.wp-url,.wp-q{flex:1;min-width:0;font-size:11.5px;color:var(--ink);background:var(--surface-2);border:1px solid var(--line);border-radius:8px;padding:5px 8px;outline:none}
.wp-url:focus,.wp-q:focus{border-color:color-mix(in srgb,var(--brand) 45%,transparent)}
.wp-go{font-size:11.5px;color:var(--brand);background:color-mix(in srgb,var(--brand) 9%,transparent);border:1px solid color-mix(in srgb,var(--brand) 30%,transparent);border-radius:8px;padding:4px 10px;cursor:pointer;flex-shrink:0}
.wp-go:disabled{opacity:.6;cursor:default}
.wp-msg{font-size:12px;color:var(--ink-3);line-height:1.7;margin:0}
.wp-msg.err{color:#c2453f}
.wp-head{display:flex;align-items:center;gap:8px}
.wp-badge{font-size:10px;color:var(--ink-3);border:1px solid var(--line);border-radius:99px;padding:1px 7px}
.wp-ts{font-size:10px;color:var(--ink-3);margin-left:auto}
.wp-title{font-size:13px;font-weight:700;color:var(--ink);text-decoration:none;line-height:1.5}
.wp-title:hover{color:var(--brand);text-decoration:underline}
.wp-ask{display:flex;gap:7px}
.wp-ask button{font-size:11px;color:var(--brand);background:transparent;border:1px solid color-mix(in srgb,var(--brand) 30%,transparent);border-radius:8px;padding:4px 9px;cursor:pointer;flex-shrink:0}
.wp-text{margin:0;font-size:11.5px;line-height:1.7;color:var(--ink-2);white-space:pre-wrap;word-break:break-word;background:var(--surface-2);border:1px solid var(--line);border-radius:8px;padding:10px}
</style>
