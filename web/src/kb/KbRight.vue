<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { parseToc } from '@/utils/markdown'
import { searchApi } from '@/api/search'
import type { SearchHit } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import SettingsPreview from '@/components/Ui/SettingsPreview.vue'
import AiPanel from '@/components/kb/AiPanel.vue'

const kb = useKbStore()
const ui = useUiStore()

const tab = ref<'toc' | 'ai' | 'rec'>('ai')

const toc = computed(() => {
  if (kb.group !== 'mine' || !kb.current) return []
  return parseToc(kb.current.content || '')
})

function scrollTo(id: string) {
  if (!id) return
  const el = document.getElementById(id)
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

// ---- 推荐 Tab：仅编辑态可见，基于当前文档标题/分类/标签检索收集与 Wiki ----
const showRec = computed(() => kb.group === 'mine' && !!kb.current && kb.editing)
const recHits = ref<SearchHit[]>([])
const recBusy = ref(false)
const recDone = ref(false)
async function loadRec() {
  const c = kb.current
  if (!c) return
  const parts = [c.title, c.category, ...c.tags].filter(Boolean)
  const q = parts.join(' ').trim()
  if (!q) { recHits.value = []; recDone.value = true; return }
  recBusy.value = true
  try {
    const r = await searchApi.unified(q, 'unified')
    recHits.value = r.hits.filter((h) => h.doc_id !== c.id).slice(0, 8)
  } catch { recHits.value = [] }
  recBusy.value = false
  recDone.value = true
}
watch(tab, (t) => { if (t === 'rec') loadRec() })
watch(() => kb.current?.id, () => { if (tab.value === 'rec') loadRec() })
function insertRec(h: SearchHit) {
  kb.requestInsert(`[${h.title}](boke://doc/${h.doc_id})`)
  ui.toast('已插入引用链接')
}
</script>

<template>
  <div class="rp-wrap" style="height:100%;display:flex;flex-direction:column;min-height:0">
    <!-- 设置：右栏实时预览 -->
    <template v-if="kb.group === 'settings'">
      <div class="rp-settings-preview" style="flex:1;min-height:0;overflow-y:auto;padding:18px 16px">
        <SettingsPreview />
      </div>
    </template>

    <template v-else>
    <div class="rp-tabs">
      <button class="rp-tab" :class="{ active: tab === 'toc' }" @click="tab = 'toc'"><Icon name="toc" :size="14" />目录</button>
      <button class="rp-tab" :class="{ active: tab === 'ai' }" @click="tab = 'ai'"><Icon name="chat" :size="14" />AI 对话</button>
      <button v-if="showRec" class="rp-tab" :class="{ active: tab === 'rec' }" @click="tab = 'rec'"><Icon name="star" :size="14" />推荐</button>
    </div>

    <!-- AI 对话（LLMwiki 自动呈现为 AI 管理员；记录侧为 DeepSeek 对话） -->
    <div class="rp-pane" :class="{ active: tab === 'ai' }">
      <AiPanel />
    </div>

    <!-- 推荐：基于当前文档标题/分类/标签检索收集与 Wiki，点击插入引用 -->
    <div class="rp-pane" :class="{ active: tab === 'rec' }">
      <div class="rec">
        <div class="rec-head">
          <b>知识推荐</b>
          <button class="icon-btn" title="刷新" @click="loadRec"><Icon name="undo" :size="13" /></button>
        </div>
        <div class="rec-desc">基于当前文档的标题 / 分类 / 标签，推荐相关收集素材与 Wiki 词条，点击插入引用链接。</div>
        <div v-if="recBusy" class="rec-empty"><div class="spin"></div></div>
        <template v-else-if="recHits.length">
          <button v-for="h in recHits" :key="h.doc_id" class="rec-item" @click="insertRec(h)">
            <span class="rec-k">{{ h.kind }}</span>
            <span class="rec-t">{{ h.title }}</span>
            <span class="rec-s">{{ h.snippet }}</span>
          </button>
        </template>
        <div v-else-if="recDone" class="rec-empty">暂无相关推荐，可先补充标题 / 分类 / 标签后刷新。</div>
      </div>
    </div>

    <!-- 目录 -->
    <div class="rp-pane" :class="{ active: tab === 'toc' }">
      <div class="toc">
        <div class="tt">文档目录</div>
        <template v-if="toc.length">
          <div v-for="t in toc" :key="t.anchor + t.level" class="toc-item" :class="'lv' + t.level" @click="scrollTo(t.anchor)">
            <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ t.text }}</span>
          </div>
        </template>
        <div v-else class="empty" style="padding:24px 6px">
          <div class="big">☰</div>当前文档暂无标题结构
        </div>
      </div>
    </div>
    </template>
  </div>
</template>

<style scoped>
</style>