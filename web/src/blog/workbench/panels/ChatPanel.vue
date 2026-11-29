<script setup lang="ts">
// 工作台对话面板：复用知识库侧栏同一套内核与 UI（v2.0 M4），额外接收面板总线上下文。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useWorkspacePanel } from '../usePanelContext'
import type { WorkbenchContext } from '../types'
import { useAiChat } from '@/components/ai/useAiChat'
import AiChatCore from '@/components/ai/AiChatCore.vue'
import AiServicePicker from '@/components/ai/AiServicePicker.vue'
import Icon from '@/components/Ui/Icon'
import { agentOpsApi } from '@/api/agentOps'
import { agentApi, type AgentSessionItem } from '@/api/agent'
import { useUiStore } from '@/stores/ui'

const panel = useWorkspacePanel()
const ui = useUiStore()
const chat = useAiChat({
  storageKey: 'boke.workbench.chat.v1',
  scope: 'unified',
  suggestions: ['总结我最近的记录', '这条收集和哪些文章相关？', '帮我列出待入库的文档'],
})
const showHist = ref(false)
const serverSessions = ref<AgentSessionItem[]>([])
const serverBusy = ref(false)
let offContext: (() => void) | null = null

async function loadServerSessions() {
  if (serverBusy.value) return
  serverBusy.value = true
  try {
    const r = await agentApi.sessions(12, 0)
    serverSessions.value = r.items
  } catch {
    serverSessions.value = [] // 历史是增强能力，失败不影响本地对话
  } finally {
    serverBusy.value = false
  }
}

function toggleHist() {
  showHist.value = !showHist.value
  if (showHist.value) void loadServerSessions()
}

async function openServerSession(s: AgentSessionItem) {
  try {
    const d = await agentApi.session(s.id)
    chat.resumeServerSession(s.id, s.title, d.messages)
    showHist.value = false
  } catch (e) {
    ui.toast(e instanceof Error ? e.message : '会话载入失败')
  }
}

// 管理任务入口（M5）：只列设置里启用的任务；产物为私有记录，不自动发布
const JOBS = [
  { id: 'collect_digest', t: '收集归纳' },
  { id: 'kb_inventory', t: '入库盘点' },
  { id: 'wiki_curate', t: '词条整理' },
] as const
const showJobs = ref(false)
const runningJob = ref('')
const jobEnabled = ref<Record<string, boolean>>({
  collect_digest: true, kb_inventory: true, wiki_curate: true,
})
const jobs = computed(() => JOBS.filter((j) => jobEnabled.value[j.id]))

async function loadJobs() {
  try {
    const o = await agentOpsApi.get()
    jobEnabled.value = { ...jobEnabled.value, ...(o.management || {}) }
  } catch {
    // 读不到设置时保留默认全开，避免入口直接消失
  }
}

async function runJob(id: string) {
  if (runningJob.value) return
  runningJob.value = id
  try {
    const r = await agentOpsApi.runJob(id)
    ui.toast(r.title || '管理任务已完成')
    showJobs.value = false
  } catch (e) {
    ui.toast(e instanceof Error ? e.message : '管理任务执行失败')
  } finally {
    runningJob.value = ''
  }
}

function fmtTs(ts: number): string {
  const d = new Date(ts)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}-${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`
}

function acceptContext(ctx: WorkbenchContext) {
  if (chat.service !== 'boke') chat.pickService('boke')
  chat.attachContext(ctx)
}

onMounted(() => {
  // 注册后总线会把排队中的右键意图立即补投
  offContext = panel.onContext(acceptContext)
  void loadJobs()
})

onBeforeUnmount(() => {
  offContext?.()
})
</script>

<template>
  <div class="chat-panel">
    <div class="cp-head">
      <AiServicePicker :model-value="chat.service" @update:model-value="chat.pickService" />
      <span v-if="chat.isDemo()" class="cp-badge">离线演示</span>
      <span class="cp-spacer" />
      <div class="cp-jobs-wrap">
        <button class="cp-ic" :class="{ on: showJobs }" title="管理任务"
          @click="showJobs = !showJobs">
          <Icon name="list" :size="13" />
        </button>
        <div v-if="showJobs" class="cp-jobs">
          <div v-if="!jobs.length" class="cp-empty">未启用管理任务，可在「设置 · Agent 运维」开启</div>
          <button v-for="j in jobs" :key="j.id" class="cp-job" :disabled="!!runningJob"
            @click="runJob(j.id)">
            <span>{{ j.t }}</span>
            <small>{{ runningJob === j.id ? '执行中…' : '立即执行' }}</small>
          </button>
          <div class="cp-jobs-hint">产物写入私有记录，可在「记录」面板继续整理。</div>
        </div>
      </div>
      <button class="cp-ic" title="新建对话" @click="chat.newChat()">
        <Icon name="plus" :size="13" />
      </button>
      <button class="cp-ic" :class="{ on: showHist }" title="历史对话" @click="toggleHist">
        <Icon name="clock" :size="13" />
      </button>
    </div>

    <div v-if="showHist" class="cp-hist">
      <div v-if="!chat.archives.length" class="cp-empty">暂无历史对话</div>
      <div v-for="a in chat.archives" :key="a.id" class="cp-arch">
        <button class="cp-arch-main" @click="chat.resumeArchive(a); showHist = false">
          <span class="cp-arch-t">{{ a.title }}</span>
          <small>{{ chat.svcName(a.service) }} · {{ fmtTs(a.ts) }}</small>
        </button>
        <button class="cp-ic del" title="删除" @click="chat.deleteArchive(a)">
          <Icon name="close" :size="11" />
        </button>
      </div>
      <div class="cp-sep">服务端会话</div>
      <div v-if="serverBusy" class="cp-empty">读取中…</div>
      <div v-else-if="!serverSessions.length" class="cp-empty">暂无服务端会话</div>
      <div v-for="s in serverSessions" :key="s.id" class="cp-arch">
        <button class="cp-arch-main" @click="openServerSession(s)">
          <span class="cp-arch-t">{{ s.title || '未命名会话' }}</span>
          <small>{{ s.message_count }} 条消息 · {{ s.updated_at.replace('T', ' ') }}</small>
        </button>
      </div>
    </div>

    <div v-if="chat.service === 'deepseek-web'" class="cp-webnote">
      DeepSeek 官网在浏览器中打开更合适：
      <a href="https://chat.deepseek.com" target="_blank" rel="noopener">前往 chat.deepseek.com</a>
    </div>

    <AiChatCore
      :chat="chat"
      empty-title="💬"
      empty-hint="工作台对话。右键网页或趋势仓库「问 Agent」，可把上下文带进这里。"
    />
  </div>
</template>

<style scoped>
.chat-panel{flex:1;min-height:0;display:flex;flex-direction:column}
.cp-head{flex-shrink:0;display:flex;align-items:center;gap:6px;padding:8px 10px 6px;border-bottom:1px solid var(--line)}
.cp-spacer{flex:1}
.cp-badge{font-size:9.5px;font-weight:700;color:#B2500A;background:rgba(255,159,10,.14);padding:2px 7px;border-radius:99px}
.cp-ic{width:26px;height:26px;border-radius:7px;border:1px solid var(--line);background:transparent;color:var(--ink-3);
  display:grid;place-items:center;cursor:pointer;transition:all var(--dur-fast);flex-shrink:0}
.cp-ic:hover,.cp-ic.on{color:var(--brand);border-color:var(--brand);background:color-mix(in srgb,var(--brand) 7%,transparent)}
.cp-ic.del:hover{color:#FF375F;border-color:#FF375F;background:rgba(255,55,95,.06)}
.cp-hist{flex-shrink:0;max-height:180px;overflow:auto;padding:6px 10px;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:4px}
.cp-empty{font-size:11px;color:var(--ink-3);text-align:center;padding:8px 0}
.cp-sep{font-size:10px;color:var(--ink-3);letter-spacing:.04em;padding:8px 0 3px;border-top:1px dashed var(--line);margin-top:4px}
.cp-arch{display:flex;align-items:center;gap:4px}
.cp-arch-main{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px;text-align:left;padding:5px 7px;border-radius:7px;cursor:pointer}
.cp-arch-main:hover{background:color-mix(in srgb,var(--brand) 7%,transparent)}
.cp-arch-t{font-size:11.5px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cp-arch-main small{font-size:9.5px;color:var(--ink-3)}
.cp-webnote{flex-shrink:0;margin:8px 10px 0;padding:8px 10px;border-radius:9px;font-size:11px;
  background:rgba(255,159,10,.1);color:#8A5A00;line-height:1.6}
.cp-webnote a{color:var(--brand);font-weight:700}
.cp-jobs-wrap{position:relative;display:flex}
.cp-jobs{position:absolute;right:0;top:32px;z-index:30;width:208px;padding:6px;
  background:var(--surface);border:1px solid var(--line);border-radius:10px;
  box-shadow:0 10px 28px rgba(20,22,40,.16);display:flex;flex-direction:column;gap:3px}
.cp-job{display:flex;align-items:center;justify-content:space-between;gap:6px;
  padding:7px 8px;border-radius:7px;text-align:left;font-size:11.5px;color:var(--ink);cursor:pointer}
.cp-job:hover{background:color-mix(in srgb,var(--brand) 8%,transparent)}
.cp-job:disabled{opacity:.55;cursor:default}
.cp-job small{font-size:9.5px;color:var(--ink-3)}
.cp-jobs-hint{padding:5px 7px 3px;font-size:9.5px;color:var(--ink-3);line-height:1.5}
</style>
