<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, toRefs, watch } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import AiAdmin from './AiAdmin.vue'
import AiChatCore from '@/components/ai/AiChatCore.vue'
import { AI_SERVICES, useAiChat, type AiArchive, type AiServiceId } from '@/components/ai/useAiChat'
import { embedApi, syncEmbedBounds } from '@/utils/deepseekEmbed'

const kb = useKbStore()
const ui = useUiStore()

// N24/N15：Agent 运行时状态（demo vs 真实 LLM/embedder）+ 空会话建议问题
const SUGGESTIONS = [
  '我写过哪些技术笔记？',
  '整理一下我的知识库里关于「检索」的内容',
  '把 https://example.com 收藏进知识库',
  '帮我看看最近更新过的记录',
]
// v2.0 M4：会话 / 流式 / 可信度 / 能力开关 / 压缩统一走共享内核，工作台对话面板复用同一份
const chat = useAiChat({ storageKey: 'boke-ai-session', scope: 'personal', suggestions: SUGGESTIONS })
const { service, archives, draft } = toRefs(chat)
const isDemo = computed(() => chat.isDemo())
const svcName = chat.svcName
const webUrl = computed(() => ui.aiWebUrl || AI_SERVICES[2].url || '')

const group = computed(() => kb.group)
const isAdmin = computed(() => group.value === 'wiki')

function ask(q: string) {
  if (service.value !== 'boke') { pickService('boke'); queueMicrotask(() => { draft.value = q; chat.send() }); return }
  draft.value = q
  chat.send()
}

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

function toggleFn() { fnOpen.value = !fnOpen.value }

function newChat() { chat.newChat(); fnOpen.value = false }
function openHist() { fnOpen.value = false; panel.value = 'hist' }
function pickService(id: AiServiceId) { chat.pickService(id); panel.value = '' }
function resumeArchive(a: AiArchive) { chat.resumeArchive(a); panel.value = '' }
const deleteArchive = chat.deleteArchive

const fmtTs = (ts: number) => {
  const d = new Date(ts)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}-${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`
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
            <button v-for="s in AI_SERVICES" :key="s.id" class="pp svc" :class="{ on: service === s.id }" @click="pickService(s.id)">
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

      <!-- Boke Agent：共享对话内核（消息 / 能力开关 / 输入 / 可信度 / 待确认） -->
      <div v-if="service === 'boke'" class="ai-dsh">
        <AiChatCore :chat="chat" :suggestions="SUGGESTIONS" empty-title="🤖" />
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
.ai-fnwrap .ai-pop{top:32px;left:0;right:auto;bottom:auto}
/* N24：演示模式徽标 */
.ai-demo{display:inline-flex;align-items:center;gap:5px;margin-left:8px;font-size:10px;font-weight:700;
  color:#B2500A;background:rgba(255,159,10,.16);border:1px solid rgba(255,159,10,.35);
  padding:3px 8px;border-radius:99px;cursor:default;vertical-align:middle}
.ai-demo-ic{font-size:8.5px;font-weight:900;letter-spacing:.4px;background:#FF9F0A;color:#fff;
  padding:1px 5px;border-radius:99px}
.ai-pop{position:absolute;z-index:40;min-width:168px;padding:4px;border-radius:11px;background:color-mix(in srgb,var(--paper) calc(var(--l4-a,1) * 100%),transparent);border:1px solid var(--line);box-shadow:0 16px 38px -12px rgba(20,22,40,.34);display:flex;flex-direction:column;gap:2px}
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

/* 服务态 */
.ai-dsh,.ai-web{flex:1;min-height:0;display:flex;flex-direction:column}
.ai-ds-host{flex:1;min-height:0;border:1px solid var(--line);border-radius:14px;overflow:hidden;background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);margin:0 12px 8px}
.ai-ds-tip{font-size:10.5px;color:var(--ink-3);display:flex;align-items:center;gap:5px;padding:0 12px 12px}
.ai-empty-box,.ai-web-empty{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;padding:26px;text-align:center}
.ai-empty-box .big,.ai-web-empty .big{font-size:34px}
.ai-empty-box b,.ai-web-empty b{font-size:13px;color:var(--ink)}
.ai-empty-box p,.ai-web-empty p{font-size:11.5px;color:var(--ink-3);line-height:1.7;max-width:240px}
.ai-web-empty p{margin-bottom:6px}

/* 右侧滑出面板 */
.ai-over{position:absolute;top:0;right:0;bottom:0;width:258px;z-index:30;background:color-mix(in srgb,var(--paper) calc(var(--l4-a,1) * 100%),transparent);border-left:1px solid var(--line);box-shadow:-18px 0 40px -22px rgba(20,22,40,.5);display:flex;flex-direction:column;min-height:0}
.ao-head{display:flex;align-items:center;justify-content:space-between;padding:13px 14px;border-bottom:1px solid var(--line);font-size:13px;font-weight:800;color:var(--ink)}
.ao-body{flex:1;min-height:0;overflow-y:auto;padding:9px;display:flex;flex-direction:column;gap:6px}
.ao-item{display:flex;align-items:center;gap:9px;padding:9px 10px;border:1px solid var(--line);border-radius:11px;background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);cursor:pointer;text-align:left;transition:all var(--dur-fast)}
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
