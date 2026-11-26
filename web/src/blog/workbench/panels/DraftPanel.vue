<script setup lang="ts">
// 记录便签：随手记录 = 知识库中的一篇私有文档（kind=note / public=false），不另建存储。
// 自动保存（防抖）+ 关闭/隐藏前 flush；后端不可用时降级到 localStorage，恢复后自动补写。
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { kbApi } from '../../../api/kb'
import type { DocOut } from '../../../api/types'
import { useWorkspacePanel } from '../usePanelContext'

const panel = useWorkspacePanel()

const DOC_KEY = 'boke.workbench.draft.doc.v1'
const LOCAL_KEY = 'boke.workbench.draft.local.v1'
const SAVE_DELAY = 800

const docId = ref('')
const version = ref(0)
const title = ref('')
const content = ref('')
const loading = ref(true)
const saving = ref(false)
const savedAt = ref('')
const error = ref('')
let timer: number | null = null

// 同一时刻只允许一个保存请求；期间的新输入合并到下一轮
let inflight = false
let dirty = false

const words = computed(() => content.value.replace(/\s/g, '').length)
const status = computed(() => {
  if (loading.value) return '读取中…'
  if (error.value) return error.value
  if (saving.value) return '保存中…'
  if (savedAt.value) return `已保存 ${savedAt.value}`
  return content.value.trim() ? '等待保存' : '输入即自动保存'
})

function nowLabel(): string {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function readLocal(): { docId?: string; title?: string; content?: string } | null {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_KEY) || 'null')
  } catch {
    return null
  }
}

function writeLocal() {
  try {
    localStorage.setItem(LOCAL_KEY, JSON.stringify({
      docId: docId.value, title: title.value, content: content.value,
    }))
  } catch {
    // 隐私模式/配额满：只保留在内存
  }
}

function clearLocal() {
  try {
    localStorage.removeItem(LOCAL_KEY)
  } catch {
    /* ignore */
  }
}

function rememberDocId(id: string) {
  try {
    if (id) localStorage.setItem(DOC_KEY, id)
    else localStorage.removeItem(DOC_KEY)
  } catch {
    /* ignore */
  }
}

function applyDoc(doc: DocOut) {
  docId.value = doc.id
  version.value = doc.version ?? 0
  title.value = doc.title
  content.value = doc.content
  rememberDocId(doc.id)
}

async function load() {
  loading.value = true
  error.value = ''
  const params = panel.params as { docId?: string } | undefined
  let id = params?.docId || ''
  if (!id) {
    try {
      id = localStorage.getItem(DOC_KEY) || ''
    } catch {
      id = ''
    }
  }
  if (id) {
    try {
      applyDoc(await kbApi.get(id))
      clearLocal()
      loading.value = false
      return
    } catch {
      // 文档被删除/无权限：丢弃 id，继续尝试本地暂存
      rememberDocId('')
    }
  }
  const local = readLocal()
  if (local?.content || local?.title) {
    title.value = local.title || ''
    content.value = local.content || ''
    error.value = '后端不可用，已恢复本地暂存'
  }
  loading.value = false
}

const payload = () => ({
  kind: 'note' as const,
  title: title.value.trim() || '随手记录',
  content: content.value,
  content_type: 'article' as const,
  tags: [],
  category: '',
  public: false,
  source: 'workbench',
  ...(docId.value ? { version: version.value } : {}),
})

async function flush() {
  if (timer !== null) {
    window.clearTimeout(timer)
    timer = null
  }
  if (!dirty || inflight || loading.value) return
  if (!content.value.trim() && !title.value.trim()) return
  inflight = true
  dirty = false
  saving.value = true
  error.value = ''
  try {
    const doc = docId.value
      ? await kbApi.update(docId.value, payload())
      : await kbApi.create(payload())
    applyDoc(doc)
    savedAt.value = nowLabel()
    clearLocal()
  } catch {
    error.value = '保存失败，已本地暂存'
    writeLocal()
  } finally {
    inflight = false
    saving.value = false
    if (dirty) schedule()
  }
}

function schedule() {
  dirty = true
  if (timer !== null) window.clearTimeout(timer)
  timer = window.setTimeout(flush, SAVE_DELAY)
}

watch([title, content], (next, prev) => {
  // 首次加载赋值的两次变化不触发保存
  if (loading.value) return
  if (next[0] === prev[0] && next[1] === prev[1]) return
  schedule()
})

// 面板被隐藏（聚焦模式/窄视口）时立即落盘，避免切走丢内容
watch(() => panel.visible, (v) => {
  if (!v) flush()
})

onMounted(load)

onBeforeUnmount(() => {
  if (timer !== null) window.clearTimeout(timer)
  if (dirty) {
    writeLocal()
    void flush()
  }
})
</script>

<template>
  <div class="draft-panel">
    <div class="draft-head">
      <input
        v-model="title"
        class="draft-title"
        placeholder="标题（可留空）"
        maxlength="120"
        :disabled="loading"
      />
      <span class="draft-status" :class="{ warn: !!error }">{{ status }}</span>
    </div>
    <textarea
      v-model="content"
      class="draft-body"
      placeholder="随手写点什么…&#10;&#10;内容会自动保存为知识库中的私有记录，不会公开。"
      :disabled="loading"
    />
    <div class="draft-foot">
      <span>{{ words }} 字</span>
      <span v-if="docId" class="draft-id">已存入知识库 · 记录 {{ docId.slice(0, 8) }}</span>
      <span v-else>尚未保存</span>
    </div>
  </div>
</template>

<style scoped>
.draft-panel{flex:1;min-height:0;display:flex;flex-direction:column;gap:8px;padding:10px 12px}
.draft-head{display:flex;align-items:center;gap:8px}
.draft-title{flex:1;min-width:0;border:1px solid var(--line);background:var(--surface-2);color:var(--ink);border-radius:8px;padding:7px 10px;font-size:13px;font-weight:600;outline:none}
.draft-title:focus{border-color:color-mix(in srgb,var(--accent,#3B82F6) 55%,var(--line))}
.draft-status{flex:0 0 auto;font-size:11px;color:var(--ink-3)}
.draft-status.warn{color:var(--warn,#B45309)}
.draft-body{flex:1;min-height:120px;resize:none;border:1px solid var(--line);background:var(--surface-2);color:var(--ink);border-radius:10px;padding:12px;font-size:13px;line-height:1.7;outline:none}
.draft-body:focus{border-color:color-mix(in srgb,var(--accent,#3B82F6) 42%,var(--line))}
.draft-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:11px;color:var(--ink-3)}
.draft-id{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
</style>
