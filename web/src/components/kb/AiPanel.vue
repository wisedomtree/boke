<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { agentApi, type AgentStatus } from '@/api/agent'
import type { SourceRef } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import AiAdmin from './AiAdmin.vue'
import { embedApi, syncEmbedBounds } from '@/utils/deepseekEmbed'

const kb = useKbStore()
const ui = useUiStore()

// N24/N15：Agent 运行时状态（demo vs 真实 LLM/embedder）+ 空会话建议问题
const agentStatus = ref<AgentStatus | null>(null)
const isDemo = computed(() => agentStatus.value?.mode === 'demo')
const SUGGESTIONS = [
  '我写过哪些技术笔记？',
  '整理一下我的知识库里关于「检索」的内容',
  '把 https://example.com 收藏进知识库',
  '帮我看看最近更新过的记录',
]
function ask(q: string) {
  if (service.value !== 'boke') { pickService('boke'); queueMicrotask(() => { draft.value = q; send() }); return }
  draft.value = q
  send()
}

// ---- 记录侧 AI 对话服务：Boke Agent（本地 RAG，首选）/ Harness（未来连接器）/ 官网（网页）----
export interface AiService {
  id: 'boke' | 'dsh' | 'deepseek-web'
  name: string
  kind: 'agent' | 'connector' | 'web'
  desc: string
  online: boolean
  url?: string
}
const SERVICES: AiService[] = [
  { id: 'boke', name: 'Boke Agent', kind: 'agent', desc: '本地 RAG 检索助手 · 基于你的知识库回答', online: true },
  { id: 'dsh', name: 'DeepSeek Harness', kind: 'connector', desc: '本地 WebUI 服务 · 需启动 harness 并靠插件连接', online: false },
  { id: 'deepseek-web', name: 'DeepSeek 官网', kind: 'web', desc: '免费澄清概念与聊天（在浏览器引导式打开）', online: true, url: 'https://chat.deepseek.com' },
]
const svcName = (i: AiService['id']) => SERVICES.find((s) => s.id === i)?.name || i
const webUrl = computed(() => ui.aiWebUrl || SERVICES[2].url || '')

const group = computed(() => kb.group)
const isAdmin = computed(() => group.value === 'wiki')

// ---- 会话模型（sessionStorage 会话级保存：刷新不丢，本机运行内可回看历史）----
interface Msg { role: 'user' | 'ai'; text: string; tools: string[]; sources: SourceRef[]; stream: boolean }
interface Archive { id: string; service: AiService['id']; title: string; msgs: Msg[]; ts: number }
interface HistData { service: AiService['id']; msgs: Msg[]; archives: Archive[] }

const HKEY = 'boke-ai-session'
function loadHist(): HistData | null {
  try {
    const d = JSON.parse(sessionStorage.getItem(HKEY) || 'null')
    if (d && Array.isArray(d.archives)) return d as HistData
  } catch { /* ignore */ }
  return null
}
function saveHist() {
  try {
    sessionStorage.setItem(HKEY, JSON.stringify({ service: service.value, msgs: msgs.value, archives: archives.value }))
  } catch { /* ignore */ }
}

// 默认对话服务读「AI 设置」；历史/非法配置回退到 Boke Agent
const AI_IDS: AiService['id'][] = ['boke', 'dsh', 'deepseek-web']
const service = ref<AiService['id']>(AI_IDS.includes(ui.aiDefault) ? ui.aiDefault : 'boke')
const msgs = ref<Msg[]>([])
const archives = ref<Archive[]>([])
const draft = ref('')
const attachments = ref<{ name: string; size: number }[]>([])
const busy = ref(false)
const listEl = ref<HTMLElement | null>(null)
const cancelFn = ref<(() => void) | null>(null)

onMounted(() => {
  const h = loadHist()
  if (h) {
    if (AI_IDS.includes(h.service)) service.value = h.service
    msgs.value = Array.isArray(h.msgs) ? h.msgs : []
    archives.value = Array.isArray(h.archives) ? h.archives : []
    scrollBottom()
  }
  // N24：探测 Agent 运行时状态（真实 LLM vs 离线 demo）——用于知情提示
  agentApi.status().then((s) => { agentStatus.value = s }).catch(() => { agentStatus.value = null })
})

// ---- DeepSeek 官网内嵌（Electron 壳 WebContentsView 承载）+ 浏览器回退 ----
const webHost = ref<HTMLElement | null>(null)
let rafId = 0
function syncLoop() {
  // 壳内实时贴合宿主元素（滚动/窗口变化都跟随）
  if (service.value !== 'deepseek-web' || !embedApi.isElectron) { embedApi.unmount(); return }
  syncEmbedBounds(webHost.value)
  rafId = requestAnimationFrame(syncLoop)
}
watch(service, (s) => {
  cancelAnimationFrame(rafId)
  if (s === 'deepseek-web' && embedApi.isElectron) {
    nextTick(() => { embedApi.mount(); rafId = requestAnimationFrame(syncLoop) })
  } else {
    embedApi.unmount()
  }
})
onUnmounted(() => { cancelAnimationFrame(rafId); embedApi.unmount() })

// ---- 头部功能菜单 / 右侧滑出面板（切换服务 / 历史对话）----
const fnOpen = ref(false)
const panel = ref<'' | 'svc' | 'hist'>('')
const plusOpen = ref(false)
const attachInput = ref<HTMLInputElement | null>(null)

function toggleFn() { fnOpen.value = !fnOpen.value }

function scrollBottom() { nextTick(() => { if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight }) }

function addFiles(ev: Event) {
  const el = ev.target as HTMLInputElement
  const files = Array.from(el.files || [])
  for (const f of files) attachments.value.push({ name: f.name, size: f.size })
  el.value = ''
  plusOpen.value = false
  if (files.length) ui.toast(`已附加 ${files.length} 个文件（随消息发送）`)
}
function send() {
  if (service.value === 'dsh') { ui.toast('DeepSeek Harness 尚未连接，请先启动本地服务'); return }
  const q = draft.value.trim()
  if (!q || busy.value) return
  const attachNote = attachments.value.length ? `\n\n[已附加文件：${attachments.value.map((a) => a.name).join('、')}]` : ''
  draft.value = ''
  attachments.value = []
  msgs.value.push({ role: 'user', text: q + attachNote, tools: [], sources: [], stream: false })
  const ai: Msg = { role: 'ai', text: '', tools: [], sources: [], stream: true }
  msgs.value.push(ai)
  busy.value = true
  scrollBottom()

  // 记录侧 Boke Agent：统一检索个人层（收集无独立索引，避免 collect scope 后端未实现导致恒空）
  const scope = 'personal'
  cancelFn.value = agentApi.askStream({ query: q, scope, mode: 'balanced', skill: 'general_qa' }, (ev) => {
    if (ev.type === 'tool_call') { ai.tools.push(`${ev.name} → ${ev.result_summary || '完成'}`) }
    else if (ev.type === 'sources') ai.sources = ev.sources
    else if (ev.type === 'delta') ai.text += ev.text
    else if (ev.type === 'done') { if (!ai.text) ai.text = ev.answer; ai.sources = ev.sources; saveHist() }
    scrollBottom()
  }, () => { busy.value = false; ai.stream = false; saveHist(); scrollBottom() },
  (e) => { busy.value = false; ai.stream = false; ai.text = ai.text || `出错了：${e.message}`; scrollBottom() })
}
// 把当前会话归档进历史（如有内容），并清空
function archiveCurrent() {
  const firstUser = msgs.value.find((m) => m.role === 'user')
  if (!firstUser) return
  archives.value.unshift({
    id: `ar-${Date.now().toString(36)}`,
    service: service.value,
    title: firstUser.text.replace(/\s+/g, ' ').slice(0, 26) || '（空会话）',
    msgs: JSON.parse(JSON.stringify(msgs.value)) as Msg[],
    ts: Date.now(),
  })
  saveHist()
}
function newChat() {
  archiveCurrent()
  msgs.value = []
  attachments.value = []
  draft.value = ''
  saveHist()
  fnOpen.value = false
}
function openHist() { fnOpen.value = false; panel.value = 'hist' }
function pickService(id: AiService['id']) {
  if (id === service.value) { panel.value = ''; return }
  archiveCurrent()
  service.value = id
  msgs.value = []
  draft.value = ''
  attachments.value = []
  saveHist()
  panel.value = ''
}
function resumeArchive(a: Archive) {
  archiveCurrent()
  service.value = a.service
  msgs.value = JSON.parse(JSON.stringify(a.msgs)) as Msg[]
  archives.value = archives.value.filter((x) => x.id !== a.id)
  saveHist()
  panel.value = ''
  ui.toast(`已恢复对话：${svcName(a.service)}`);
}
function deleteArchive(a: Archive) {
  archives.value = archives.value.filter((x) => x.id !== a.id)
  saveHist()
}
function clearChat() {
  msgs.value = []
  attachments.value = []
  plusOpen.value = false
}
const fmtTs = (ts: number) => {
  const d = new Date(ts)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}-${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`
}
onUnmounted(() => { cancelFn.value?.() })

// ---- 输入框自适应高度：随内容增高，最高 5 行正文，第 6 行放功能键 ----
const taEl = ref<HTMLTextAreaElement | null>(null)
function autoResize() {
  const el = taEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = el.scrollHeight + 'px'
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}
</script>

<template>
  <div class="ai-wrap">
    <!-- AI 管理员（LLMwiki） -->
    <AiAdmin v-if="isAdmin" />

    <template v-else>
      <!-- 仅左上功能按钮（去整栏）：logo+箭头 → 弹出直选三服务（在用绿点）+ 新建 / 历史 -->
      <div class="ai-head">
        <span class="ai-fnwrap">
          <button class="ai-fn" @click="toggleFn">
            <span class="ai-logo" :class="service">{{ svcName(service).slice(0, 1) }}</span>
            <span class="ai-fn-arr"><Icon name="arrow-r" :size="10" /></span>
          </button>
          <span v-if="isDemo && service === 'boke'" class="ai-demo" title="未配置 API Key，当前为离线演示模式">
            <span class="ai-demo-ic">DEMO</span>演示模式
          </span>
          <span v-if="fnOpen" class="ai-pop fn">
            <span class="pp-title">切换服务</span>
            <button v-for="s in SERVICES" :key="s.id" class="pp svc" :class="{ on: service === s.id }" @click="pickService(s.id)">
              <span class="ai-logo sm" :class="s.id">{{ s.name.slice(0, 1) }}</span>
              <span class="pp-bd"><b>{{ s.name }}</b><i>{{ s.desc }}</i></span>
              <span v-if="service === s.id" class="pp-dot" title="当前使用"></span>
            </button>
            <span class="pp-div"></span>
            <button class="pp" @click="newChat"><Icon name="plus" :size="12" />新建对话</button>
            <button class="pp" @click="openHist"><Icon name="clock" :size="12" />历史对话<small>{{ archives.length }}</small></button>
          </span>
        </span>
      </div>

      <!-- Boke Agent：消息区 + 输入/加号/发送 -->
      <div v-if="service === 'boke'" class="ai-dsh">
        <div class="ai-msg" ref="listEl">
          <div v-if="msgs.length === 0" class="ai-empty">
            <div class="big">🤖</div>
            <template v-if="isDemo">
              Boke Agent 当前为<b>离线演示模式</b>（未配置 API Key），检索能力可用，LLM 生成将被简化。<br />
              前往「设置 → AI」填入 DeepSeek API Key 后即可体验完整问答。
            </template>
            <template v-else>
              Boke Agent 会检索你的知识库（个人层 + LLMwiki）后回答。
            </template>
            <div class="ai-sugg">
              <button v-for="(s, i) in SUGGESTIONS" :key="i" class="sugg-chip" @click="ask(s)"><Icon name="send" :size="11" />{{ s }}</button>
            </div>
          </div>
          <div v-for="(m, i) in msgs" :key="i" class="msg" :class="m.role">
            <div class="ava">{{ m.role === 'user' ? '我' : 'A' }}</div>
            <div class="bubble">
              <template v-if="m.stream && !m.text && busy"><span class="dot-pub"></span> 正在思考…</template>
              <span v-else style="white-space:pre-wrap">{{ m.text }}</span>
              <div v-if="m.tools.length && ui.aiShowTools" class="cookie"><span v-for="(t, ti) in m.tools" :key="ti" class="cm">⚙ {{ t }}</span></div>
              <div v-if="m.sources.length" class="sources">
                <span v-for="(s, si) in m.sources" :key="si" class="chip-src">{{ s.source_type }}#{{ (s.source_chunk_id || 1) }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 输入区：加号入框 + 发送重排（flow 布局，不再压边界）+ 自适应增高（5 行后滚动，第 6 行功能键） -->
        <div class="ai-dock">
          <div class="ai-input">
            <textarea ref="taEl" v-model="draft" placeholder="基于你的知识库问点什么…" rows="1"
              :disabled="busy" class="ai-ta"
              @input="autoResize" @keydown.enter.exact.prevent="send"></textarea>
            <div class="ai-bar">
              <span class="ai-bleft">
                <span class="ai-pluswrap">
                  <button class="ai-plus" @click="plusOpen = !plusOpen"><Icon name="plus" :size="14" /></button>
                  <span v-if="plusOpen" class="ai-pop">
                    <button class="pp" @click="attachInput?.click()"><Icon name="doc" :size="12" />添加文件</button>
                    <button class="pp" @click="newChat"><Icon name="plus" :size="12" />新建对话</button>
                  </span>
                </span>
                <input ref="attachInput" type="file" multiple style="display:none" @change="addFiles" />
                <span v-if="attachments.length" class="ai-att">
                  <span v-for="(a, i) in attachments" :key="i" class="chip-at">{{ a.name }}<i @click="attachments.splice(i, 1)">×</i></span>
                </span>
              </span>
              <button class="ai-send" :disabled="busy || !draft.trim()" @click="send"><Icon name="send" :size="14" /></button>
            </div>
          </div>
        </div>
      </div>

      <!-- Harness：未连接 -->
      <div v-else-if="service === 'dsh'" class="ai-web">
        <div class="ai-empty-box">
          <div class="big">🔌</div>
          <b>DeepSeek Harness 未连接</b>
          <p>启动本地 harness（WebUI）并通过插件接入 Boke 后即可对话。<br />在此之前可切换到 Boke Agent 直接基于知识库提问，或使用 DeepSeek 官网。</p>
          <button class="btn btn-ghost" @click="pickService('boke')"><Icon name="link" :size="13" />改用 Boke Agent 提问</button>
        </div>
      </div>

      <!-- 官网：壳内以内嵌 WebContentsView 呈现（扫码登录，免切浏览器）；网页回退为浏览器打开 -->
      <div v-else class="ai-web">
        <template v-if="embedApi.isElectron">
          <div ref="webHost" class="ai-ds-host"></div>
          <div class="ai-ds-tip">
            <Icon name="link" :size="12" />DeepSeek 官网已内嵌于此。首次使用请扫码登录；登录态会保留，无需反复授权。
          </div>
        </template>
        <div v-else class="ai-web-empty">
          <div class="big">🌐</div>
          <b>DeepSeek 官网</b>
          <p>官网受 Cloudflare 保护，在普通浏览器中无法内嵌。<br />点击下方按钮在浏览器中访问并使用它。</p>
          <a class="btn btn-primary" :href="webUrl" target="_blank" rel="noopener" style="padding:9px 16px;font-size:12.5px">
            <Icon name="link" :size="14" />在浏览器打开 DeepSeek 官网
          </a>
          <button class="btn btn-ghost" @click="pickService('boke')"><Icon name="link" :size="13" />改用 Boke Agent 提问</button>
        </div>
      </div>
    </template>

    <!-- 右侧滑出面板：历史对话 -->
    <transition name="slide">
      <div v-if="panel === 'hist'" class="ai-over">
        <div class="ao-head">
          <b>历史对话</b>
          <button class="icon-btn" @click="panel = ''"><Icon name="close" :size="14" /></button>
        </div>
        <div class="ao-body">
          <div v-if="archives.length === 0" class="ao-empty">暂无历史对话。<br />切换服务或点「新建对话」时，当前会话会归档到这里。</div>
          <div v-for="a in archives" :key="a.id" class="ao-item hist">
            <button class="ao-resume" @click="resumeArchive(a)">
              <span class="ao-dot" :class="a.service"></span>
              <span class="ao-bd">
                <b>{{ a.title }}</b>
                <small>{{ svcName(a.service) }} · {{ fmtTs(a.ts) }} · {{ a.msgs.length }} 条</small>
              </span>
            </button>
            <button class="icon-btn" title="删除" @click="deleteArchive(a)"><Icon name="close" :size="13" /></button>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<style scoped>
.ai-wrap{height:100%;display:flex;flex-direction:column;min-height:0;position:relative;isolation:isolate}
.ai-head{display:flex;align-items:center;justify-content:flex-start;padding:9px 11px 2px}
.ai-fnwrap{position:relative;display:inline-flex;flex-shrink:0}
.ai-fn{display:inline-flex;align-items:center;gap:4px;padding:3px 6px 3px 3px;border-radius:10px;border:1px solid transparent;background:transparent;cursor:pointer;transition:all var(--dur-fast)}
.ai-fn:hover{border-color:rgba(94,92,230,.3);background:rgba(94,92,230,.05)}
.ai-fn-arr{display:grid;place-items:center;color:var(--ink-3)}
.ai-fn-arr svg{transform:rotate(90deg)}
/* 三服务统一为品牌系：Boke Agent=紫 / Harness=蓝 / 官网=青 */
.ai-logo{width:28px;height:28px;border-radius:9px;display:grid;place-items:center;color:#fff;font-weight:800;font-size:13px;background:linear-gradient(135deg,var(--brand),color-mix(in srgb, var(--brand) 70%, var(--brand-2)))}
.ai-logo.dsh{background:linear-gradient(135deg,var(--brand-2),color-mix(in srgb, var(--brand-2) 68%, var(--brand-3)))}
.ai-logo.deepseek-web{background:linear-gradient(135deg,var(--brand-3),color-mix(in srgb, var(--brand-3) 70%, var(--brand-2)))}
.ai-tit-min{min-width:0}
.ai-tit-min b{font-size:12.5px;color:var(--ink)}
.ai-sub{font-size:10.5px;color:var(--ink-3)}
.dot-pub{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--mint)}
.ai-fnwrap .ai-pop{top:32px;left:0;right:auto;bottom:auto}
/* N24：演示模式徽标 */
.ai-demo{display:inline-flex;align-items:center;gap:5px;margin-left:8px;font-size:10px;font-weight:700;
  color:#B2500A;background:rgba(255,159,10,.16);border:1px solid rgba(255,159,10,.35);
  padding:3px 8px;border-radius:99px;cursor:default;vertical-align:middle}
.ai-demo-ic{font-size:8.5px;font-weight:900;letter-spacing:.4px;background:#FF9F0A;color:#fff;
  padding:1px 5px;border-radius:99px}
.ai-empty{font-size:12px;color:var(--ink-3);text-align:center;margin-top:14px;line-height:1.8}
.ai-empty .big{font-size:32px}
/* N15：空会话建议问题 */
.ai-sugg{display:flex;flex-wrap:wrap;gap:7px;justify-content:center;margin-top:16px}
.sugg-chip{display:inline-flex;align-items:center;gap:6px;padding:7px 13px;border-radius:99px;
  border:1px solid var(--line);background:var(--paper);color:var(--ink-2);font-size:11.5px;font-weight:600;
  cursor:pointer;transition:all var(--dur-fast)}
.sugg-chip:hover{color:var(--brand);border-color:var(--brand);background:rgba(94,92,230,.06);transform:translateY(-1px)}
.sugg-chip svg{width:11px;height:11px;opacity:.7}
.ai-pop{position:absolute;z-index:40;min-width:168px;padding:4px;border-radius:11px;background:var(--paper);border:1px solid var(--line);box-shadow:0 16px 38px -12px rgba(20,22,40,.34);display:flex;flex-direction:column;gap:2px}
.ai-pop button{display:flex;align-items:center;gap:7px;padding:7px 10px;border-radius:7px;font-size:12px;font-weight:600;color:var(--ink);cursor:pointer;text-align:left}
.ai-pop button:hover{background:rgba(94,92,230,.09);color:var(--brand)}
.ai-pop button small{font-size:10px;font-weight:700;color:var(--ink-3);background:rgba(30,32,50,.06);padding:0 7px;border-radius:99px;margin-left:auto}
.ai-pop svg{width:12px;height:12px}
/* 弹出菜单：服务直选（在用绿点）*/
.ai-fnwrap .ai-pop.fn{width:252px;padding:6px}
.pp-title{font-size:10px;font-weight:800;color:var(--ink-3);padding:2px 6px 4px;letter-spacing:.3px}
.pp.svc{align-items:flex-start;gap:8px;padding:7px 8px}
.pp.svc .ai-logo.sm{width:24px;height:24px;border-radius:8px;font-size:11px}
.pp-bd{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
.pp-bd b{font-size:12px;font-weight:700;color:var(--ink)}
.pp-bd i{font-style:normal;font-size:10px;color:var(--ink-3);line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.pp.svc.on{background:rgba(48,209,88,.08)}
.pp.svc.on b{color:var(--mint)}
.pp-dot{width:9px;height:9px;border-radius:50%;background:var(--mint);box-shadow:0 0 0 3px rgba(48,209,88,.18);flex-shrink:0;align-self:center;margin-left:2px}
.pp-div{height:1px;background:var(--line);margin:4px 2px}

/* 消息区 */
.ai-msg{flex:1;min-height:0;overflow-y:auto;padding:12px 12px 8px;display:flex;flex-direction:column;gap:12px}
.ai-empty{font-size:12px;color:var(--ink-3);text-align:center;margin-top:14px;line-height:1.8}
.ai-empty .big{font-size:32px}
.msg{display:flex;gap:8px;align-items:flex-start}
.msg .ava{width:22px;height:22px;border-radius:7px;display:grid;place-items:center;font-size:10px;font-weight:800;color:#fff;flex-shrink:0}
.msg.user .ava{background:var(--brand)}
.msg.ai .ava{background:linear-gradient(135deg,var(--brand),var(--brand-2))}
.bubble{font-size:12.5px;line-height:1.7;color:var(--ink);background:rgba(30,32,50,.05);padding:8px 11px;border-radius:11px;min-width:0}
.msg.user .bubble{background:rgba(94,92,230,.09);color:var(--brand);margin-left:auto}
.cookie{display:flex;flex-direction:column;gap:4px;margin-top:6px}
.cm{font-size:10px;color:var(--ink-3);background:rgba(255,159,10,.12);padding:2px 7px;border-radius:6px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sources{display:flex;gap:5px;flex-wrap:wrap;margin-top:6px}
.chip-src{font-size:10px;color:#179a3b;background:rgba(48,209,88,.12);padding:2px 7px;border-radius:99px}

/* 输入区：圆角容器内 textarea（最高 5 行正文）+ 第 6 行功能键栏 */
.ai-dock{flex-shrink:0;padding:0 12px 12px}
.ai-input{border:1px solid var(--line);border-radius:14px;background:var(--paper);box-sizing:border-box;display:flex;flex-direction:column;transition:border-color var(--dur-fast),box-shadow var(--dur-fast)}
.ai-input:focus-within{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.12)}
.ai-ta{width:100%;box-sizing:border-box;resize:none;border:none;outline:none;background:transparent;color:var(--ink);font-size:12.5px;line-height:20px;min-height:20px;max-height:100px;overflow-y:auto;padding:10px 12px 4px;font-family:inherit}
.ai-ta:disabled{opacity:.5}
.ai-bar{display:flex;align-items:center;gap:8px;padding:4px 10px 8px;min-height:34px}
.ai-bleft{display:flex;align-items:center;gap:7px;min-width:0;flex:1}
.ai-pluswrap{position:relative;display:inline-flex;flex-shrink:0}
.ai-plus{width:26px;height:26px;border-radius:8px;border:1px solid var(--line);background:var(--paper);color:var(--ink-2);display:grid;place-items:center;cursor:pointer;transition:all var(--dur-fast)}
.ai-plus:hover{color:var(--brand);border-color:var(--brand)}
.ai-bar .ai-pop{bottom:30px;left:0;top:auto}
.ai-att{display:flex;gap:4px;flex-wrap:wrap;min-width:0}
.ai-send{width:30px;height:30px;border-radius:9px;border:none;display:grid;place-items:center;color:#fff;background:var(--brand);cursor:pointer;transition:all var(--dur-fast);flex-shrink:0}
.ai-send:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 4px 12px -4px rgba(94,92,230,.6)}
.ai-send:disabled{opacity:.4;cursor:default}
.chip-at{display:inline-flex;align-items:center;gap:4px;font-size:11px;color:var(--ink-2);background:rgba(94,92,230,.08);padding:2px 7px;border-radius:6px}
.chip-at i{font-style:normal;color:#FF375F;cursor:pointer}

/* 服务态 */
.ai-dsh,.ai-web{flex:1;min-height:0;display:flex;flex-direction:column}
.ai-ds-host{flex:1;min-height:0;border:1px solid var(--line);border-radius:14px;overflow:hidden;background:var(--paper);margin:0 12px 8px}
.ai-ds-tip{font-size:10.5px;color:var(--ink-3);display:flex;align-items:center;gap:5px;padding:0 12px 12px}
.ai-empty-box,.ai-web-empty{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;padding:26px;text-align:center}
.ai-empty-box .big,.ai-web-empty .big{font-size:34px}
.ai-empty-box b,.ai-web-empty b{font-size:13px;color:var(--ink)}
.ai-empty-box p,.ai-web-empty p{font-size:11.5px;color:var(--ink-3);line-height:1.7;max-width:240px}
.ai-web-empty p{margin-bottom:6px}

/* 右侧滑出面板 */
.ai-over{position:absolute;top:0;right:0;bottom:0;width:258px;z-index:30;background:var(--paper);border-left:1px solid var(--line);box-shadow:-18px 0 40px -22px rgba(20,22,40,.5);display:flex;flex-direction:column;min-height:0}
.ao-head{display:flex;align-items:center;justify-content:space-between;padding:13px 14px;border-bottom:1px solid var(--line);font-size:13px;font-weight:800;color:var(--ink)}
.ao-body{flex:1;min-height:0;overflow-y:auto;padding:9px;display:flex;flex-direction:column;gap:6px}
.ao-item{display:flex;align-items:center;gap:9px;padding:9px 10px;border:1px solid var(--line);border-radius:11px;background:var(--paper);cursor:pointer;text-align:left;transition:all var(--dur-fast)}
.ao-item:hover{border-color:rgba(94,92,230,.35)}
.ao-item.active{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.12)}
.ao-item .ai-logo{width:26px;height:26px;font-size:12px;flex-shrink:0}
.ao-bd{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
.ao-bd b{font-size:12.5px;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ao-bd small{font-size:10px;color:var(--ink-3);line-height:1.4}
.ao-on{color:var(--brand);flex-shrink:0}
.ao-hint{font-size:10.5px;color:var(--ink-3);line-height:1.6;padding:4px 4px 0}
.ao-empty{font-size:11.5px;color:var(--ink-3);text-align:center;padding:22px 10px;line-height:1.7}
.ao-item.hist{align-items:center}
.ao-resume{display:flex;align-items:center;gap:9px;flex:1;min-width:0;background:none;border:none;cursor:pointer;text-align:left}
.ao-dot{width:9px;height:9px;border-radius:50%;background:linear-gradient(135deg,var(--brand),color-mix(in srgb, var(--brand) 70%, var(--brand-2)));flex-shrink:0}
.ao-dot.dsh{background:linear-gradient(135deg,var(--brand-2),color-mix(in srgb, var(--brand-2) 68%, var(--brand-3)))}
.ao-dot.deepseek-web{background:linear-gradient(135deg,var(--brand-3),color-mix(in srgb, var(--brand-3) 70%, var(--brand-2)))}

.slide-enter-active,.slide-leave-active{transition:transform var(--dur-mid) var(--ease-out),opacity var(--dur-mid) ease}
.slide-enter-from,.slide-leave-to{transform:translateX(100%);opacity:0}
.slide-enter-to,.slide-leave-from{transform:translateX(0);opacity:1}
</style>
