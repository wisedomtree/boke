<script setup lang="ts">
// 对话共享 UI（v2.0 M4）：消息流 + 能力开关 + 输入区 + 可信度 / 压缩 / 待确认 / 存为记录。
// 只消费 useAiChat 返回的控制器，不直接发请求；知识库侧栏与工作台面板因此行为一致。
import { nextTick, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import AiCapabilityBar from './AiCapabilityBar.vue'
import type { AiChat, AiMsg, PendingWrite } from './useAiChat'

const props = defineProps<{
  chat: AiChat
  suggestions?: string[]
  emptyTitle?: string
  emptyHint?: string
}>()

const ui = useUiStore()
const listEl = ref<HTMLElement | null>(null)
const taEl = ref<HTMLTextAreaElement | null>(null)
const plusOpen = ref(false)
const attachInput = ref<HTMLInputElement | null>(null)

const suggestions = () => props.suggestions?.length ? props.suggestions : props.chat.suggestions

function scrollBottom() {
  nextTick(() => { if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight })
}

function autoResize() {
  const el = taEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = el.scrollHeight + 'px'
  scrollBottom()
}

function onFiles(ev: Event) {
  const el = ev.target as HTMLInputElement
  props.chat.addFiles(Array.from(el.files || []))
  el.value = ''
  plusOpen.value = false
}

function ask(q: string) {
  props.chat.draft = q
  props.chat.send()
}

function send() {
  props.chat.send()
  scrollBottom()
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  }
}

watch(() => props.chat.msgs, scrollBottom, { deep: true })

const TRUST_LABEL: Record<string, string> = { high: '高', medium: '中', low: '低' }
const TRUST_HINT: Record<string, string> = {
  high: '全部来源来自库内原文',
  medium: '含外部来源或推断内容',
  low: '无库内依据或推断为主',
}
const srcTrust = (m: AiMsg, i: number) => (m.sources[i]?.trust || 'library')
const srcLabel = (m: AiMsg, i: number) => {
  const s = m.sources[i]
  return s.source_path || `${s.source_type}#${s.source_chunk_id || s.source_id}`
}

function writeLabel(p: PendingWrite): string {
  const verb = p.name === 'kb_ingest_into_wiki' ? '入库' : '移出 LLMwiki'
  return `${verb}（${String(p.params.source_type || '')}）`
}
</script>

<template>
  <div class="aic">
    <div ref="listEl" class="aic-msg">
      <div v-if="!chat.msgs.length" class="aic-empty">
        <div class="big">{{ emptyTitle || '💬' }}</div>
        <p v-if="emptyHint" class="aic-hint">{{ emptyHint }}</p>
        <p v-else-if="chat.isDemo()" class="aic-hint">
          Boke Agent 当前为<b>离线演示模式</b>（未配置 API Key），检索可用、生成从简。
        </p>
        <p v-else class="aic-hint">会先检索你的知识库，再基于来源回答；可随时开关查库与工具。</p>
        <div v-if="suggestions().length" class="aic-sugg">
          <button v-for="(s, i) in suggestions()" :key="i" class="sugg-chip" @click="ask(s)">
            <Icon name="send" :size="11" />{{ s }}
          </button>
        </div>
      </div>

      <div v-for="(m, i) in chat.msgs" :key="i" class="msg" :class="m.role">
        <div class="ava">{{ m.role === 'user' ? '我' : 'A' }}</div>
        <div class="bubble" :class="{ compressed: m.compressed }">
          <template v-if="m.stream && !m.text && chat.busy"><span class="dot-pub" /> 正在思考…</template>
          <span v-else style="white-space:pre-wrap">{{ m.text }}</span>

          <div v-if="m.contexts?.length" class="ctx-chips">
            <span v-for="(c, ci) in m.contexts" :key="ci" class="chip-ctx">
              <Icon name="link" :size="9" />{{ c.label }}
            </span>
          </div>

          <div v-if="m.degraded" class="degraded">⚠ {{ m.degraded }}</div>

          <div v-if="m.tools.length && ui.aiShowTools" class="cookie">
            <span v-for="(t, ti) in m.tools" :key="ti" class="cm">⚙ {{ t }}</span>
          </div>

          <div v-if="m.pending?.length" class="pending">
            <div v-for="(p, pi) in m.pending" :key="pi" class="pending-row">
              <span class="pending-t">待确认 · {{ writeLabel(p) }}</span>
              <button class="pending-btn ok" @click="chat.approve(m, p, true)">确认</button>
              <button class="pending-btn" @click="chat.approve(m, p, false)">拒绝</button>
            </div>
          </div>

          <div v-if="m.role === 'ai' && m.trust && !m.compressed" class="trust" :class="m.trust"
            :title="TRUST_HINT[m.trust]">
            可信度 {{ TRUST_LABEL[m.trust] }}
          </div>

          <div v-if="m.sources.length" class="sources">
            <span v-for="(s, si) in m.sources" :key="si" class="chip-src"
              :class="srcTrust(m, si)" :title="s.source_content?.slice(0, 160)">
              {{ srcLabel(m, si) }}
            </span>
          </div>

          <div v-if="m.role === 'ai' && !m.stream && m.text && !m.compressed" class="msg-actions">
            <button class="act" @click="chat.saveAsRecord(m)"><Icon name="doc" :size="11" />存为记录</button>
          </div>
        </div>
      </div>
    </div>

    <div class="aic-dock">
      <div v-if="chat.contexts.length || chat.attachments.length" class="dock-chips">
        <span v-for="(c, i) in chat.contexts" :key="'c' + i" class="chip-at ctx">
          <Icon name="link" :size="10" />{{ c.label }}<i @click="chat.contexts.splice(i, 1)">×</i>
        </span>
        <span v-for="(a, i) in chat.attachments" :key="'a' + i" class="chip-at">
          {{ a.name }}<i @click="chat.removeAttachment(i)">×</i>
        </span>
      </div>
      <div class="ai-input">
        <textarea
          ref="taEl"
          v-model="chat.draft"
          class="ai-ta"
          rows="1"
          placeholder="基于你的知识库问点什么…"
          :disabled="chat.busy"
          @input="autoResize"
          @keydown="onKey"
        />
        <div class="ai-bar">
          <span class="ai-bleft">
            <span class="ai-pluswrap">
              <button class="ai-plus" @click="plusOpen = !plusOpen"><Icon name="plus" :size="14" /></button>
              <span v-if="plusOpen" class="ai-pop">
                <button class="pp" @click="attachInput?.click()"><Icon name="doc" :size="12" />添加文件</button>
                <button class="pp" @click="chat.newChat(); plusOpen = false"><Icon name="plus" :size="12" />新建对话</button>
              </span>
            </span>
            <input ref="attachInput" type="file" multiple style="display:none" @change="onFiles" />
            <AiCapabilityBar :caps="chat.caps" :disabled="chat.busy" @toggle="chat.toggleCap" />
          </span>
          <button class="ai-send" :disabled="chat.busy || !chat.draft.trim()" @click="send">
            <Icon name="send" :size="14" />
          </button>
        </div>
      </div>
      <div v-if="chat.compressedTurns" class="dock-note">会话已压缩 {{ chat.compressedTurns }} 轮更早上下文</div>
    </div>
  </div>
</template>

<style scoped>
.aic{flex:1;min-height:0;display:flex;flex-direction:column}
.aic-msg{flex:1;min-height:0;overflow-y:auto;padding:12px 12px 8px;display:flex;flex-direction:column;gap:12px}
.aic-empty{font-size:12px;color:var(--ink-3);text-align:center;margin-top:14px;line-height:1.8}
.aic-empty .big{font-size:32px}
.aic-hint{font-size:11.5px;line-height:1.75;max-width:280px;margin:6px auto 0}
.aic-sugg{display:flex;flex-wrap:wrap;gap:7px;justify-content:center;margin-top:16px}
.sugg-chip{display:inline-flex;align-items:center;gap:6px;padding:7px 13px;border-radius:99px;border:1px solid var(--line);
  background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);color:var(--ink-2);font-size:11.5px;
  font-weight:600;cursor:pointer;transition:all var(--dur-fast)}
.sugg-chip:hover{color:var(--brand);border-color:var(--brand);background:color-mix(in srgb,var(--brand) 6%,transparent);transform:translateY(-1px)}
.msg{display:flex;gap:8px;align-items:flex-start}
.msg .ava{width:22px;height:22px;border-radius:7px;display:grid;place-items:center;font-size:10px;font-weight:800;color:#fff;flex-shrink:0}
.msg.user .ava{background:var(--brand)}
.msg.ai .ava{background:var(--brand)}
.bubble{font-size:12.5px;line-height:1.7;color:var(--ink);background:rgba(30,32,50,.05);padding:8px 11px;border-radius:11px;min-width:0;max-width:100%}
.msg.user .bubble{background:color-mix(in srgb,var(--brand) 9%,transparent);color:var(--brand);margin-left:auto}
.bubble.compressed{opacity:.65;font-style:italic;font-size:11px;background:transparent;border:1px dashed var(--line)}
.dot-pub{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--mint);margin-right:4px}
.ctx-chips{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}
.chip-ctx{display:inline-flex;align-items:center;gap:4px;font-size:10px;color:var(--ink-3);background:color-mix(in srgb,var(--brand) 8%,transparent);padding:1px 7px;border-radius:99px}
.degraded{display:flex;align-items:center;gap:5px;margin-top:6px;font-size:10.5px;color:#B2500A;background:rgba(255,159,10,.12);padding:3px 8px;border-radius:7px}
.cookie{display:flex;flex-direction:column;gap:4px;margin-top:6px}
.cm{font-size:10px;color:var(--ink-3);background:rgba(255,159,10,.12);padding:2px 7px;border-radius:6px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pending{margin-top:6px;display:flex;flex-direction:column;gap:4px}
.pending-row{display:flex;align-items:center;gap:6px;font-size:10.5px;background:rgba(255,159,10,.1);border:1px solid rgba(255,159,10,.3);padding:4px 7px;border-radius:7px}
.pending-t{flex:1;color:#B2500A;font-weight:600}
.pending-btn{border:1px solid var(--line);background:transparent;color:var(--ink-2);border-radius:6px;padding:2px 7px;font-size:10px;cursor:pointer}
.pending-btn.ok{color:#179a3b;border-color:rgba(48,209,88,.4)}
.trust{display:inline-flex;margin-top:6px;font-size:9.5px;font-weight:700;padding:1px 7px;border-radius:99px}
.trust.high{color:#179a3b;background:rgba(48,209,88,.12)}
.trust.medium{color:#B2500A;background:rgba(255,159,10,.14)}
.trust.low{color:#8A5A00;background:rgba(255,159,10,.18)}
.sources{display:flex;gap:5px;flex-wrap:wrap;margin-top:6px}
.chip-src{font-size:10px;padding:2px 7px;border-radius:99px;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip-src.library{color:#179a3b;background:rgba(48,209,88,.12)}
.chip-src.external{color:#B2500A;background:rgba(255,159,10,.14)}
.chip-src.inference{color:#7C3AED;background:rgba(124,58,237,.12)}
.chip-src.none{color:var(--ink-3);background:rgba(30,32,50,.06)}
.msg-actions{display:flex;gap:6px;margin-top:6px}
.act{display:inline-flex;align-items:center;gap:4px;border:1px solid var(--line);background:transparent;color:var(--ink-3);border-radius:7px;padding:3px 8px;font-size:10px;cursor:pointer}
.act:hover{color:var(--brand);border-color:var(--brand)}
.aic-dock{flex-shrink:0;padding:0 12px 12px}
.dock-chips{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:6px}
.chip-at{display:inline-flex;align-items:center;gap:4px;font-size:11px;color:var(--ink-2);background:color-mix(in srgb,var(--brand) 8%,transparent);padding:2px 7px;border-radius:6px}
.chip-at i{font-style:normal;color:#FF375F;cursor:pointer}
.ai-input{border:1px solid var(--line);border-radius:14px;background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);box-sizing:border-box;display:flex;flex-direction:column;transition:border-color var(--dur-fast),box-shadow var(--dur-fast);position:relative}
.ai-input:focus-within{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.ai-ta{width:100%;box-sizing:border-box;resize:none;border:none;outline:none;background:transparent;color:var(--ink);font-size:12.5px;line-height:20px;min-height:20px;max-height:100px;overflow-y:auto;padding:10px 12px 4px;font-family:inherit}
.ai-ta:disabled{opacity:.5}
.ai-bar{display:flex;align-items:center;gap:8px;padding:4px 10px 8px;min-height:34px}
.ai-bleft{display:flex;align-items:center;gap:7px;min-width:0;flex:1;overflow:hidden}
.ai-pluswrap{position:relative;display:inline-flex;flex-shrink:0}
.ai-plus{width:26px;height:26px;border-radius:8px;border:1px solid var(--line);background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);color:var(--ink-2);display:grid;place-items:center;cursor:pointer;transition:all var(--dur-fast)}
.ai-plus:hover{color:var(--brand);border-color:var(--brand)}
.ai-pop{position:absolute;bottom:30px;left:0;z-index:40;min-width:150px;padding:4px;border-radius:11px;background:color-mix(in srgb,var(--paper) calc(var(--l4-a,1) * 100%),transparent);border:1px solid var(--line);box-shadow:0 16px 38px -12px rgba(20,22,40,.34);display:flex;flex-direction:column;gap:2px}
.ai-pop button{display:flex;align-items:center;gap:7px;padding:7px 10px;border-radius:7px;font-size:12px;font-weight:600;color:var(--ink);cursor:pointer;text-align:left}
.ai-pop button:hover{background:color-mix(in srgb,var(--brand) 9%,transparent);color:var(--brand)}
.ai-send{width:30px;height:30px;border-radius:9px;border:none;display:grid;place-items:center;color:#fff;background:var(--brand);cursor:pointer;transition:all var(--dur-fast);flex-shrink:0}
.ai-send:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 4px 12px -4px color-mix(in srgb,var(--brand) 60%,transparent)}
.ai-send:disabled{opacity:.4;cursor:default}
.dock-note{font-size:10px;color:var(--ink-3);text-align:right;padding:5px 2px 0}
</style>
