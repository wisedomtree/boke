<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { wikiApi, type Ledger } from '@/api/llmwiki'
import { agentApi } from '@/api/agent'
import type { SourceRef } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import DualTrack from '@/components/Ui/DualTrack.vue'

const kb = useKbStore()
const ui = useUiStore()

const tab = ref<'log' | 'chat'>('log')
const ledger = ref<Ledger>({ records: [], collects: [] })
const loading = ref(true)
const busy = ref('')

async function loadLedger() {
  loading.value = true
  try { ledger.value = await wikiApi.ledger() } catch { ledger.value = { records: [], collects: [] } }
  loading.value = false
}
onMounted(loadLedger)

const enteredRecords = computed(() => ledger.value.records.filter((r) => r.in_wiki))
const pendingRecords = computed(() => ledger.value.records.filter((r) => !r.in_wiki))
const enteredCollects = computed(() => ledger.value.collects.filter((c) => c.in_wiki))
const pendingCollects = computed(() => ledger.value.collects.filter((c) => !c.in_wiki))
const countEntered = computed(() => enteredRecords.value.length + enteredCollects.value.length)
const chunkTotal = computed(() => kb.wikiDocs.reduce((s, w) => s + (w.chunk_count || 0), 0))

async function ingest(source: 'record' | 'collect', id: string, path: string, name: string) {
  busy.value = `in:${id}`
  try {
    const r = await wikiApi.ingestSource(source, id, path)
    ui.toast(`已进入知识库：「${name}」（${r.chunk_count} 分块）`)
    await Promise.all([loadLedger(), kb.loadWiki()])
  } catch { ui.toast('摄入失败') }
  busy.value = ''
}
async function evict(source: 'record' | 'collect', id: string, path: string, name: string) {
  if (!window.confirm(`从知识库移除「${name}」？`)) return
  busy.value = `ev:${id}`
  try {
    await wikiApi.evictSource(source, id, path)
    ui.toast(`已移除「${name}」`)
    await Promise.all([loadLedger(), kb.loadWiki()])
  } catch { ui.toast('移除失败') }
  busy.value = ''
}

// ---- RAG 对话（scope=llmwiki）----
interface Msg { role: 'user' | 'ai'; text: string; sources: SourceRef[]; stream: boolean }
const msgs = ref<Msg[]>([])
const draft = ref('')
const chatBusy = ref(false)
const listEl = ref<HTMLElement | null>(null)
const cancelFn = ref<(() => void) | null>(null)
function scrollBottom() { nextTick(() => { if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight }) }
function send() {
  const q = draft.value.trim()
  if (!q || chatBusy.value) return
  draft.value = ''
  msgs.value.push({ role: 'user', text: q, sources: [], stream: false })
  const ai: Msg = { role: 'ai', text: '', sources: [], stream: true }
  msgs.value.push(ai)
  chatBusy.value = true
  scrollBottom()
  cancelFn.value = agentApi.askStream({ query: q, scope: 'llmwiki', mode: 'balanced', skill: 'wiki_maintain' }, (ev) => {
    if (ev.type === 'sources') ai.sources = ev.sources
    else if (ev.type === 'delta') ai.text += ev.text
    else if (ev.type === 'done') { if (!ai.text) ai.text = ev.answer; ai.sources = ev.sources }
    scrollBottom()
  }, () => { chatBusy.value = false; ai.stream = false; scrollBottom() },
  (e) => { chatBusy.value = false; ai.stream = false; ai.text = ai.text || `出错了：${e.message}`; scrollBottom() })
}
onUnmounted(() => cancelFn.value?.())
</script>

<template>
  <div class="aa">
    <div class="aa-head">
      <span class="aa-logo"><Icon name="kb" :size="14" /></span>
      <div class="aa-tit-min">
        <b>AI 管理员</b>
        <span class="aa-sub">LangChain 智能体 · 维护 LLMwiki（整理日志 + RAG）</span>
      </div>
    </div>

    <div class="aa-tabs">
      <button class="aa-tab" :class="{ active: tab === 'log' }" @click="tab = 'log'">
        <Icon name="doc" :size="12" />整理日志
        <span class="aa-num">{{ countEntered }}</span>
      </button>
      <button class="aa-tab" :class="{ active: tab === 'chat' }" @click="tab = 'chat'">
        <Icon name="chat" :size="12" />RAG 对话
      </button>
    </div>

    <!-- ============ 整理日志：记录/收集 → 已进入知识库 ============ -->
    <template v-if="tab === 'log'">
      <div class="aa-stats">
        <div class="aa-stat"><b>{{ countEntered }}</b><span>已进入</span></div>
        <div class="aa-stat"><b>{{ chunkTotal }}</b><span>分块</span></div>
        <div class="aa-stat"><b>{{ pendingRecords.length + pendingCollects.length }}</b><span>待挑选</span></div>
      </div>

      <!-- 记录 -->
      <div class="aa-sec-t">记录 · 我写的</div>
      <div class="aa-list">
        <div v-for="r in enteredRecords" :key="'in' + r.id" class="aa-row">
          <span class="aa-dot on"></span>
          <span class="aa-nm" :title="r.title">{{ r.title }}</span>
          <DualTrack :indexed="true" :compiled="r.compiled" />
          <button class="aa-btn ev" title="从知识库移除" :disabled="!!busy" @click="evict('record', r.id, '', r.title)">
            <Icon name="close" :size="11" />
          </button>
        </div>
        <div v-for="r in pendingRecords" :key="'pd' + r.id" class="aa-row">
          <span class="aa-dot"></span>
          <span class="aa-nm" :title="r.title">{{ r.title }}</span>
          <button class="aa-btn in" :disabled="!!busy" @click="ingest('record', r.id, '', r.title)">
            <Icon name="plus" :size="11" />
          </button>
        </div>
        <div v-if="!loading && ledger.records.length === 0" class="aa-empty">暂无记录可整理</div>
      </div>

      <!-- 收集 -->
      <div class="aa-sec-t">收集 · 不是我写的</div>
      <div class="aa-list">
        <div v-for="c in enteredCollects" :key="'in' + c.path" class="aa-row">
          <span class="aa-dot on"></span>
          <span class="aa-nm" :title="c.name">{{ c.name }}</span>
          <DualTrack :indexed="true" :compiled="c.compiled" />
          <button class="aa-btn ev" title="从知识库移除" :disabled="!!busy" @click="evict('collect', '', c.path, c.name)">
            <Icon name="close" :size="11" />
          </button>
        </div>
        <div v-for="c in pendingCollects" :key="'pd' + c.path" class="aa-row">
          <span class="aa-dot"></span>
          <span class="aa-nm" :title="c.name">{{ c.name }}</span>
          <button class="aa-btn in" :disabled="!!busy" @click="ingest('collect', '', c.path, c.name)">
            <Icon name="plus" :size="11" />
          </button>
        </div>
        <div v-if="!loading && ledger.collects.length === 0" class="aa-empty">暂无收集可整理</div>
      </div>
      <div class="aa-hint">绿点 = 已进入知识库（对应 LLMwiki 词条）。＋ 挑选进入，× 移除。可增量管理、随时再出入。</div>
    </template>

    <!-- ============ RAG 对话 ============ -->
    <template v-else>
      <div class="aa-chatwrap">
        <div class="aa-msg" ref="listEl">
          <div v-if="msgs.length === 0" class="aa-empty" style="padding:20px 8px">
            <div class="big">🧠</div>
            基于 LLMwiki 检索（RAG）提问<br /><span class="aa-sub2">「有没有总结过 RAG 混合检索？」</span>
          </div>
          <div v-for="(m, i) in msgs" :key="i" class="msg" :class="m.role">
            <div class="ava">{{ m.role === 'user' ? '我' : 'A' }}</div>
            <div class="bubble">
              <template v-if="m.stream && !m.text && chatBusy"><span class="dot-pub"></span> 正在检索…</template>
              <span v-else style="white-space:pre-wrap">{{ m.text }}</span>
              <div v-if="m.sources.length" class="sources">
                <span v-for="(s, si) in m.sources" :key="si" class="chip-src">{{ s.source_type }}#{{ (s.source_chunk_id || 1) }}</span>
              </div>
            </div>
          </div>
        </div>
        <div class="aa-input">
          <textarea v-model="draft" placeholder="向 LLMwiki 提问…" rows="2" :disabled="chatBusy"
            @keydown.enter.exact.prevent="send"></textarea>
          <button class="aa-send" :disabled="chatBusy || !draft.trim()" @click="send"><Icon name="send" :size="14" /></button>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.aa{height:100%;display:flex;flex-direction:column;min-height:0}
.aa-head{display:flex;align-items:center;gap:9px;padding:12px 14px;border-bottom:1px solid var(--line)}
.aa-logo{width:28px;height:28px;border-radius:9px;display:grid;place-items:center;color:#fff;background:var(--brand);flex-shrink:0}
.aa-logo svg{width:14px;height:14px}
.aa-tit-min{min-width:0}
.aa-tit-min b{font-size:12.5px;color:var(--ink)}
.aa-sub{display:block;font-size:10px;color:var(--ink-3);margin-top:1px}
.aa-sub2{font-size:10.5px;color:var(--ink-3)}
.dot-pub{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--mint)}
.aa-tabs{display:flex;gap:3px;padding:8px 10px;border-bottom:1px solid var(--line)}
.aa-tab{display:inline-flex;align-items:center;gap:5px;padding:6px 12px;border-radius:9px;font-size:11.5px;font-weight:700;color:var(--ink-2);background:rgba(30,32,50,.04);border:1px solid transparent;cursor:pointer}
.aa-tab.active{background:color-mix(in srgb,var(--brand) 10%,transparent);color:var(--brand)}
.aa-num{font-size:10px;background:color-mix(in srgb,var(--brand) 16%,transparent);color:var(--brand);padding:1px 6px;border-radius:99px}
.aa-stats{display:flex;gap:6px;padding:10px 12px;flex-shrink:0}
.aa-stat{flex:1;background:rgba(30,32,50,.03);border:1px solid var(--line);border-radius:10px;padding:8px;text-align:center}
.aa-stat b{display:block;font-size:16px;font-weight:800;color:var(--brand)}
.aa-stat span{font-size:10px;color:var(--ink-3)}
.aa-sec-t{font-size:10.5px;font-weight:800;color:var(--ink-3);letter-spacing:.4px;padding:8px 12px 4px}
.aa-list{display:flex;flex-direction:column;gap:2px;padding:0 8px;max-height:34vh;overflow-y:auto}
.aa-row{display:flex;align-items:center;gap:8px;padding:6px 8px;border-radius:8px;font-size:12px}
.aa-row:hover{background:rgba(30,32,50,.04)}
.aa-dot{width:7px;height:7px;border-radius:50%;background:rgba(30,32,50,.16);flex-shrink:0}
.aa-dot.on{background:var(--mint)}
.aa-nm{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--ink-2)}
.aa-btn{width:20px;height:20px;border-radius:6px;border:none;display:grid;place-items:center;flex-shrink:0;cursor:pointer;opacity:.7}
.aa-btn:hover:not(:disabled){opacity:1}
.aa-btn.in{background:rgba(48,209,88,.16);color:#179a3b}
.aa-btn.ev{background:rgba(255,55,95,.12);color:#FF375F}
.aa-btn:disabled{opacity:.35;cursor:default}
.aa-empty{font-size:11px;color:var(--ink-3);padding:12px 8px}
.aa-hint{font-size:10.5px;color:var(--ink-3);line-height:1.6;padding:10px 12px;border-top:1px solid var(--line);margin-top:auto}
/* RAG 对话 */
.aa-chatwrap{flex:1;min-height:0;display:flex;flex-direction:column}
.aa-msg{flex:1;min-height:0;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:12px}
.msg{display:flex;gap:8px;align-items:flex-start}
.msg .ava{width:22px;height:22px;border-radius:7px;display:grid;place-items:center;font-size:10px;font-weight:800;color:#fff;flex-shrink:0}
.msg.user .ava{background:var(--brand)}
.msg.ai .ava{background:var(--brand)}
.bubble{font-size:12.5px;line-height:1.7;color:var(--ink);background:rgba(30,32,50,.05);padding:8px 11px;border-radius:11px;min-width:0}
.msg.user .bubble{background:color-mix(in srgb,var(--brand) 9%,transparent);color:var(--brand);margin-left:auto}
.sources{display:flex;gap:5px;flex-wrap:wrap;margin-top:6px}
.chip-src{font-size:10px;color:#179a3b;background:rgba(48,209,88,.12);padding:2px 7px;border-radius:99px}
.aa-input{position:relative;padding:10px 12px;border-top:1px solid var(--line);flex-shrink:0}
.aa-input textarea{width:100%;box-sizing:border-box;resize:none;height:52px;padding:9px 40px 24px 10px;border:1px solid var(--line);border-radius:12px;font-size:12.5px;line-height:1.6;outline:none;background:var(--surface-3);color:var(--ink)}
.aa-input textarea:focus{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.aa-send{position:absolute;right:19px;bottom:17px;width:28px;height:28px;border-radius:9px;border:none;display:grid;place-items:center;color:#fff;background:var(--brand);cursor:pointer;transition:all var(--dur-fast)}
.aa-send:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 4px 12px -4px color-mix(in srgb,var(--brand) 60%,transparent)}
.aa-send:disabled{opacity:.4;cursor:default}
</style>
