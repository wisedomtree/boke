// 对话共享内核（v2.0 M4）：知识库侧栏与工作台对话面板共用同一套会话 / 流式 / 可信度 /
// 能力开关 / 上下文压缩 / 保存为记录逻辑。宿主只负责外壳（服务切换、历史面板、网页内嵌）。
import { onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { agentApi, type AgentStatus, type StreamEvent } from '@/api/agent'
import { agentOpsApi } from '@/api/agentOps'
import { kbApi } from '@/api/kb'
import type { SourceRef } from '@/api/types'
import { useUiStore } from '@/stores/ui'
import type { Attachment, WorkbenchContext } from '@/blog/workbench/types'

export type AiServiceId = 'boke' | 'dsh' | 'deepseek-web'
export const AI_IDS: AiServiceId[] = ['boke', 'dsh', 'deepseek-web']

export interface AiService {
  id: AiServiceId
  name: string
  kind: 'agent' | 'connector' | 'web'
  desc: string
  online: boolean
  url?: string
}
export const AI_SERVICES: AiService[] = [
  { id: 'boke', name: 'Boke Agent', kind: 'agent', desc: '本地 RAG 检索助手 · 基于你的知识库回答', online: true },
  { id: 'dsh', name: 'DeepSeek Harness', kind: 'connector', desc: '本地 WebUI 服务 · 需启动 harness 并靠插件连接', online: false },
  { id: 'deepseek-web', name: 'DeepSeek 官网', kind: 'web', desc: '免费澄清概念与聊天（在浏览器引导式打开）', online: true, url: 'https://chat.deepseek.com' },
]

export type Trust = 'high' | 'medium' | 'low'
export interface PendingWrite { name: string; params: Record<string, unknown> }
export interface ChatContext { kind: 'web' | 'repo' | 'doc'; label: string; question?: string }

export interface AiMsg {
  role: 'user' | 'ai'
  text: string
  tools: string[]
  sources: SourceRef[]
  stream: boolean
  trust?: Trust
  degraded?: string
  pending?: PendingWrite[]
  contexts?: ChatContext[]
  compressed?: boolean
}
export interface AiArchive {
  id: string
  service: AiServiceId
  title: string
  msgs: AiMsg[]
  ts: number
}

export interface Capabilities {
  library: boolean
  web: boolean
  tools: boolean
  workflow: boolean
}
const DEFAULT_CAPS: Capabilities = { library: true, web: false, tools: true, workflow: false }

interface Stored {
  service: AiServiceId
  msgs: AiMsg[]
  archives: AiArchive[]
  caps?: Capabilities
  compressedTurns?: number
  /** 服务端会话 id（P0）：刷新/重开后续聊同一会话，历史也可在服务端回放 */
  sessionId?: string
}

export interface AiChatOptions {
  /** 会话存储键：不同宿主互不串话（sessionStorage） */
  storageKey: string
  /** 查库开时使用的检索范围 */
  scope?: 'personal' | 'unified' | 'llmwiki'
  suggestions?: string[]
}

export function useAiChat(opts: AiChatOptions) {
  const ui = useUiStore()
  const service = ref<AiServiceId>('boke')
  const msgs = ref<AiMsg[]>([])
  const archives = ref<AiArchive[]>([])
  const draft = ref('')
  const attachments = ref<{ name: string; size: number }[]>([])
  const contexts = ref<ChatContext[]>([])
  const busy = ref(false)
  const compressedTurns = ref(0)
  const sessionId = ref('')
  const caps = ref<Capabilities>({ ...DEFAULT_CAPS })
  const agentStatus = ref<AgentStatus | null>(null)
  const contextCfg = ref({ enabled: true, maxTurns: 12, keepTurns: 4, maxTokens: 6000 })
  const cancelFn = ref<(() => void) | null>(null)

  const isDemo = () => agentStatus.value?.mode === 'demo'

  function load(): Stored | null {
    try {
      const d = JSON.parse(sessionStorage.getItem(opts.storageKey) || 'null') as Stored | null
      if (d && Array.isArray(d.msgs) && Array.isArray(d.archives)) return d
    } catch {
      /* ignore */
    }
    return null
  }

  function saveHist() {
    try {
      const data: Stored = {
        service: service.value, msgs: msgs.value, archives: archives.value,
        caps: caps.value, compressedTurns: compressedTurns.value,
        sessionId: sessionId.value,
      }
      sessionStorage.setItem(opts.storageKey, JSON.stringify(data))
    } catch {
      /* ignore */
    }
  }

  // 初始化：默认服务读设置，历史记录优先恢复
  if (AI_IDS.includes(ui.aiDefault as AiServiceId)) service.value = ui.aiDefault as AiServiceId
  const stored = load()
  if (stored) {
    if (AI_IDS.includes(stored.service)) service.value = stored.service
    msgs.value = stored.msgs
    archives.value = stored.archives
    compressedTurns.value = stored.compressedTurns || 0
    sessionId.value = stored.sessionId || ''
    if (stored.caps) caps.value = { ...DEFAULT_CAPS, ...stored.caps }
  }

  function svcName(id: AiServiceId): string {
    return AI_SERVICES.find((s) => s.id === id)?.name || id
  }

  // ---- 流式发送 ----
  function send() {
    if (service.value === 'dsh') { ui.toast('DeepSeek Harness 尚未连接，请先启动本地服务'); return }
    if (service.value !== 'boke') return
    const q = draft.value.trim()
    if (!q || busy.value) return
    const attachNote = attachments.value.length
      ? `\n\n[已附加文件：${attachments.value.map((a) => a.name).join('、')}]` : ''
    const ctxNote = contexts.value.length
      ? '\n\n' + contexts.value.map((c) => `【上下文】${c.label}${c.question ? '：' + c.question : ''}`).join('\n')
      : ''
    const sentContexts = contexts.value.slice()
    draft.value = ''
    attachments.value = []
    contexts.value = []
    msgs.value.push({
      role: 'user', text: q + attachNote, tools: [], sources: [], stream: false,
      contexts: sentContexts,
    })
    const ai: AiMsg = { role: 'ai', text: '', tools: [], sources: [], stream: true }
    msgs.value.push(ai)
    busy.value = true

    cancelFn.value?.()
    cancelFn.value = agentApi.askStream(
      {
        query: q + ctxNote,
        scope: opts.scope || 'unified',
        mode: 'balanced',
        skill: 'general_qa',
        capabilities: { ...caps.value },
        sessionId: sessionId.value || undefined,
      },
      (ev: StreamEvent) => applyEvent(ai, ev),
      () => {
        busy.value = false
        ai.stream = false
        if (ai.pending?.length) ui.toast('有写操作待确认（未执行）')
        compact()
        saveHist()
      },
      (e) => {
        busy.value = false
        ai.stream = false
        ai.text = ai.text || `出错了：${e.message}`
        saveHist()
      },
    )
  }

  function applyEvent(ai: AiMsg, ev: StreamEvent) {
    if (ev.type === 'begin') {
      if (ev.degraded_reason) ai.degraded = ev.degraded_reason
      if (ev.session_id) sessionId.value = ev.session_id
    } else if (ev.type === 'tool_call') {
      ai.tools.push(`${ev.name} → ${ev.result_summary || '完成'}`)
      if (ev.need_approval) {
        ai.pending = ai.pending || []
        ai.pending.push({ name: ev.name, params: ev.params })
      }
    } else if (ev.type === 'sources') {
      ai.sources = ev.sources
      if (!ai.trust) ai.trust = answerTrust(ev.sources)
    } else if (ev.type === 'delta') {
      ai.text += ev.text
    } else if (ev.type === 'done') {
      if (!ai.text) ai.text = ev.answer
      if (ev.sources?.length) ai.sources = ev.sources
      ai.trust = ev.trust || ai.trust || answerTrust(ai.sources)
      if (ev.degraded_reason) ai.degraded = ev.degraded_reason
      if (ev.session_id) sessionId.value = ev.session_id
    }
  }

  function answerTrust(srcs: SourceRef[]): Trust {
    if (!srcs.length) return 'low'
    return srcs.every((s) => (s.trust || 'library') === 'library') ? 'high' : 'medium'
  }

  async function approve(msg: AiMsg, item: PendingWrite, ok: boolean) {
    try {
      const r = await agentApi.approve({ name: item.name, params: item.params, approve: ok })
      msg.pending = (msg.pending || []).filter((x) => x !== item)
      if (ok && !r.applied) ui.toast(r.message || '已确认')
      else ui.toast(ok ? '已确认执行' : '已拒绝，未做任何修改')
      saveHist()
    } catch (e) {
      ui.toast(e instanceof Error ? e.message : '操作失败')
    }
  }

  // ---- 会话管理 ----
  function archiveCurrent() {
    const firstUser = msgs.value.find((m) => m.role === 'user')
    if (!firstUser) return
    archives.value.unshift({
      id: `ar-${Date.now().toString(36)}`,
      service: service.value,
      title: firstUser.text.replace(/\s+/g, ' ').slice(0, 26) || '（空会话）',
      msgs: JSON.parse(JSON.stringify(msgs.value)) as AiMsg[],
      ts: Date.now(),
    })
    saveHist()
  }

  function newChat() {
    archiveCurrent()
    msgs.value = []
    attachments.value = []
    contexts.value = []
    draft.value = ''
    compressedTurns.value = 0
    sessionId.value = ''
    saveHist()
  }

  function pickService(id: AiServiceId) {
    if (id === service.value) return
    archiveCurrent()
    service.value = id
    msgs.value = []
    attachments.value = []
    contexts.value = []
    draft.value = ''
    compressedTurns.value = 0
    sessionId.value = ''
    saveHist()
  }

  function resumeArchive(a: AiArchive) {
    archiveCurrent()
    service.value = a.service
    msgs.value = JSON.parse(JSON.stringify(a.msgs)) as AiMsg[]
    archives.value = archives.value.filter((x) => x.id !== a.id)
    compressedTurns.value = 0
    sessionId.value = ''
    saveHist()
    ui.toast(`已恢复对话：${svcName(a.service)}`)
  }

  /** 载入服务端会话（P0）：消息来自 `GET /api/agent/sessions/{id}`，之后继续提问会复用该 session_id。 */
  function resumeServerSession(sessionIdValue: string, title: string,
                              messages: { role: string; content: string; trust?: string
                                          sources?: SourceRef[] }[]) {
    archiveCurrent()
    msgs.value = messages
      .filter((m) => m.role !== 'system')
      .map<AiMsg>((m) => ({
        role: m.role === 'assistant' ? 'ai' : 'user',
        text: m.content, tools: [], sources: m.sources || [], stream: false,
        trust: m.trust as Trust | undefined,
      }))
    service.value = 'boke'
    compressedTurns.value = 0
    sessionId.value = sessionIdValue
    saveHist()
    ui.toast(`已载入会话：${title}`)
  }

  function deleteArchive(a: AiArchive) {
    archives.value = archives.value.filter((x) => x.id !== a.id)
    saveHist()
  }

  function clearChat() {
    msgs.value = []
    attachments.value = []
    contexts.value = []
    compressedTurns.value = 0
    sessionId.value = ''
  }

  function addFiles(files: File[]) {
    for (const f of files) attachments.value.push({ name: f.name, size: f.size })
    if (files.length) ui.toast(`已附加 ${files.length} 个文件（随消息发送）`)
  }

  function removeAttachment(i: number) {
    attachments.value.splice(i, 1)
  }

  /** 工作台右键「问 Agent」：把上下文挂到输入区，用户确认后发送 */
  function attachContext(ctx: WorkbenchContext) {
    if (ctx.kind === 'ask') {
      const label = ctx.attachment
        ? ctx.attachment.kind === 'web'
          ? `网页《${ctx.attachment.title || ctx.attachment.url}》`
          : `仓库 ${ctx.attachment.owner}/${ctx.attachment.name}`
        : '对话上下文'
      contexts.value.push({ kind: ctx.attachment?.kind === 'repo' ? 'repo' : 'web', label, question: ctx.question })
      if (!draft.value.trim()) draft.value = ctx.question
      ui.toast('已把上下文加入对话')
    } else if (ctx.kind === 'open-web') {
      contexts.value.push({ kind: 'web', label: `网页《${ctx.title || ctx.url}》` })
    }
  }

  // ---- 前端会话层压缩：保留最近 N 轮，更早折叠为摘要（本期后端不参与） ----
  function countTurns(list: AiMsg[]): number {
    return list.filter((m) => m.role === 'user' && !m.compressed).length
  }

  function compact() {
    const cfg = contextCfg.value
    if (!cfg.enabled) return
    const turns = countTurns(msgs.value)
    if (turns <= cfg.maxTurns) return
    let excess = turns - Math.max(0, cfg.keepTurns)
    let removed = 0
    while (excess > 0) {
      const ui0 = msgs.value.findIndex((m) => m.role === 'user' && !m.compressed)
      if (ui0 < 0) break
      // 一轮 = 该用户消息 + 紧随其后的 AI 回复（若存在）
      let end = ui0 + 1
      if (msgs.value[end]?.role === 'ai') end += 1
      msgs.value.splice(ui0, end - ui0)
      removed += 1
      excess -= 1
    }
    if (removed) {
      compressedTurns.value += removed
      msgs.value.unshift({
        role: 'ai', text: `已压缩 ${compressedTurns.value} 轮更早对话的上下文`,
        tools: [], sources: [], stream: false, compressed: true,
      })
    }
  }

  // ---- 保存为私有记录（对话产物落库） ----
  async function saveAsRecord(msg: AiMsg) {
    const firstUser = msgs.value.find((m) => m.role === 'user')
    const question = firstUser?.text?.trim() || '对话记录'
    try {
      const doc = await kbApi.create({
        kind: 'note',
        title: question.replace(/\s+/g, ' ').slice(0, 40) || '对话记录',
        content: [
          `## 问题\n${question}`,
          `## 回答\n${msg.text}`,
          msg.sources.length
            ? `## 来源\n${msg.sources.map((s) => `- ${s.source_type}/${s.source_path || s.source_id}`).join('\n')}`
            : '',
        ].filter(Boolean).join('\n\n'),
        content_type: 'article',
        tags: ['AI 对话'],
        category: '',
        public: false,
        source: 'agent-chat',
      })
      ui.toast(`已保存为私有记录${doc?.id ? ' · ' + doc.id.slice(0, 8) : ''}`)
    } catch (e) {
      ui.toast(e instanceof Error ? e.message : '保存失败')
    }
  }

  function toggleCap(key: keyof Capabilities) {
    caps.value = { ...caps.value, [key]: !caps.value[key] }
  }

  watch(caps, saveHist, { deep: true })

  onMounted(() => {
    agentApi.status().then((s) => { agentStatus.value = s }).catch(() => { agentStatus.value = null })
    agentOpsApi.get().then((o) => { contextCfg.value = { ...contextCfg.value, ...o.context } }).catch(() => { /* 用默认 */ })
    agentOpsApi.capabilities().then((c) => {
      const d = c.defaultSwitches
      if (d) caps.value = { ...caps.value, ...d }
      if (!stored) caps.value = { ...DEFAULT_CAPS, ...d }
    }).catch(() => { /* 用默认 */ })
  })

  onUnmounted(() => { cancelFn.value?.(); saveHist() })

  // 用 reactive 包一层：模板与宿主脚本都能直接读写（ref 自动解包），
  // 避免 chat.draft = '...' 这种赋值写坏 ref 对象。
  return reactive({
    service, msgs, archives, draft, attachments, contexts, busy, compressedTurns,
    caps, agentStatus, contextCfg, sessionId, suggestions: opts.suggestions || [],
    isDemo, svcName, send, approve, newChat, pickService, resumeArchive,
    resumeServerSession, deleteArchive,
    clearChat, addFiles, removeAttachment, attachContext, compact, saveAsRecord, toggleCap,
    saveHist,
  })
}

export type AiChat = ReturnType<typeof useAiChat>

// 供宿主把 Attachment 转成简单提示文本（当前后端不抓取附件正文）
export function attachmentLabel(a: Attachment): string {
  return a.kind === 'web' ? a.title || a.url : `${a.owner}/${a.name}`
}
