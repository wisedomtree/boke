<script setup lang="ts">
// Milkdown/Crepe 编辑器（D-1/D-4/D-6 落点）：对外契约与 EditorVditor 完全一致，
// 数据层走 ProseMirror 事务（消除 Vditor 版 DOM Range hack，见设计文档 §5.3）。
// 关键 API（v7 实测）：
//   - crepe.on(l => l.markdownUpdated((_, md) => ...))  同步 markdown → v-model
//   - crepe.editor.action(ctx => ctx.get(editorViewCtx)) 取 EditorView（选区/事务）
//   - ctx.get(parserCtx)(md)                              remark 解析 md → ProseMirror Node
//   - undo/redo 为 (state, dispatch) 命令，直接以 view.state/dispatch 调用
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Crepe } from '@milkdown/crepe'
import '@milkdown/crepe/theme/common/style.css'
import './editorTheme.css'
import { editorViewCtx, parserCtx } from '@milkdown/kit/core'
import { undo, redo } from '@milkdown/kit/prose/history'
import { TextSelection } from '@milkdown/kit/prose/state'
import type { EditorView } from '@milkdown/kit/prose/view'
import { useUiStore } from '@/stores/ui'
import { useKbStore } from '@/stores/kb'
import { agentApi } from '@/api/agent'
import { searchApi } from '@/api/search'
import { http } from '@/api/client'
import { wordCount } from '@/utils/markdown'
import type { SearchHit } from '@/api/types'
import Icon from '@/components/Ui/Icon'

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{
  (e: 'update:modelValue', v: string): void
  (e: 'change', v: string): void
}>()

const ui = useUiStore()
const kb = useKbStore()
const el = ref<HTMLElement | null>(null)
const fs = ref(false)                 // 全屏（自绘顶栏按钮切换）
let crepe: Crepe | null = null

const wc = computed(() => wordCount(props.modelValue || ''))

onMounted(async () => {
  if (!el.value) return
  crepe = new Crepe({
    root: el.value,
    defaultValue: props.modelValue || '',
    features: {
      // D-2：全项目渲染栈无公式需求，关闭 Latex（存量 $$ 显示为文本，与读取端一致）
      [Crepe.Feature.Latex]: false,
      // 关闭 Crepe 自带浮动格式栏（英文且与下方 AI 浮动栏位置冲突），格式操作走 slash 菜单 + 输入规则
      [Crepe.Feature.Toolbar]: false,
    },
    featureConfigs: {
      [Crepe.Feature.ImageBlock]: {
        // 图片上传复用现有 /api/upload/image（返回 { url }），保持 ![]() 相对路径语义
        onUpload: async (file) => {
          const res = await http.upload<{ url: string }>('/upload/image', file)
          return res.url
        },
      },
      [Crepe.Feature.Placeholder]: {
        text: '输入内容，或输入 / 唤出命令菜单',
      },
      [Crepe.Feature.BlockEdit]: {
        // slash 菜单中文化：DeepPartial 下只覆盖 label，图标沿用默认
        textGroup: {
          label: '文本',
          text: { label: '正文' },
          h1: { label: '标题 1' },
          h2: { label: '标题 2' },
          h3: { label: '标题 3' },
          h4: { label: '标题 4' },
          h5: { label: '标题 5' },
          h6: { label: '标题 6' },
          quote: { label: '引用' },
          divider: { label: '分割线' },
        },
        listGroup: {
          label: '列表',
          bulletList: { label: '无序列表' },
          orderedList: { label: '有序列表' },
          taskList: { label: '任务列表' },
        },
        advancedGroup: {
          label: '高级',
          image: { label: '图片' },
          codeBlock: { label: '代码块' },
          table: { label: '表格' },
        },
      },
    },
  })
  // 编辑器内容 → v-model：markdownUpdated 在每次文档变化后同步 markdown（无 debounce，保持 dirty 实时性）
  crepe.on((l) => l.markdownUpdated((_ctx, md) => {
    emit('update:modelValue', md)
    emit('change', md)
  }))
  await crepe.create()
  document.addEventListener('selectionchange', onSelectionChange)
  window.addEventListener('scroll', onScrollHide, true)
  window.addEventListener('resize', onScrollHide)
  // 块手柄由插件在 rAF 中挂载，create 后下一个帧再抓取 DOM 节点
  requestAnimationFrame(() => {
    scrollRoot = el.value?.querySelector<HTMLElement>('.milkdown') ?? null
    blockHandle = el.value?.querySelector<HTMLElement>('.milkdown-block-handle') ?? null
    lastScrollTop = scrollRoot?.scrollTop ?? 0
    scrollRoot?.addEventListener('scroll', onScrollFollow)
  })
})

onBeforeUnmount(() => {
  document.removeEventListener('selectionchange', onSelectionChange)
  window.removeEventListener('scroll', onScrollHide, true)
  window.removeEventListener('resize', onScrollHide)
  scrollRoot?.removeEventListener('scroll', onScrollFollow)
  scrollRoot = null
  blockHandle = null
  if (followTimer) { clearTimeout(followTimer); followTimer = null }
  void crepe?.destroy()
  crepe = null
})

// ---- 顶栏：撤销 / 重做 / 全屏 / 字数（复用玻璃按钮样式） ----
function runUndo() { runCmd(undo) }
function runRedo() { runCmd(redo) }
function runCmd(cmd: (state: Parameters<typeof undo>[0], dispatch?: Parameters<typeof undo>[1]) => boolean) {
  if (!crepe) return
  crepe.editor.action((ctx) => {
    const view = ctx.get(editorViewCtx)
    cmd(view.state, view.dispatch)
  })
}
function toggleFs() { fs.value = !fs.value }

// 全屏时 Esc 退出
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && fs.value) fs.value = false
}

// ---- 选中文本浮动工具栏（AI 写作 + 引用检索）：UI 复用 Vditor 版，数据层走 ProseMirror ----
type SelAction = 'polish' | 'continue' | 'translate' | 'fix'
const ACTIONS: { k: SelAction; t: string }[] = [
  { k: 'polish', t: '润色' },
  { k: 'continue', t: '续写' },
  { k: 'translate', t: '翻译' },
  { k: 'fix', t: '纠错' },
]
const selBar = ref<{ x: number; y: number; text: string; flip: boolean } | null>(null)
const selBusy = ref<SelAction | ''>('')
const selResult = ref<{ text: string; action: SelAction } | null>(null)
const refOpen = ref(false)
const refQuery = ref('')
const refHits = ref<SearchHit[]>([])
const refBusy = ref(false)
let savedFrom = 0            // ProseMirror 选区位置（替代 Vditor 的 DOM Range）
let savedTo = 0
let refTimer: ReturnType<typeof setTimeout> | null = null

function hideSelBar() {
  selBar.value = null
  selResult.value = null
  refOpen.value = false
  refQuery.value = ''
  refHits.value = []
  if (refTimer) { clearTimeout(refTimer); refTimer = null }
}

// 选区事件：编辑器内非空选区 → 以 ProseMirror state 定位浮动栏
function onSelectionChange() {
  if (!ui.editorAiTools) { hideSelBar(); return }
  if (selResult.value || refOpen.value) return
  const sel = window.getSelection()
  if (!sel || sel.isCollapsed || !sel.rangeCount) { hideSelBar(); return }
  if (!el.value || !el.value.contains(sel.getRangeAt(0).commonAncestorContainer)) { hideSelBar(); return }
  if (!crepe) return
  const view = crepe.editor.action((ctx) => ctx.get(editorViewCtx))
  const st = view.state.selection
  if (st.empty) { hideSelBar(); return }
  const text = view.state.doc.textBetween(st.from, st.to, '\n', '\n').trim()
  if (!text) { hideSelBar(); return }
  const a = view.coordsAtPos(st.from)
  const b = view.coordsAtPos(st.to)
  if (!a || !b) { hideSelBar(); return }
  savedFrom = st.from
  savedTo = st.to
  selBar.value = { x: (a.left + b.right) / 2, y: a.top, text, flip: a.top < 90 }
}
function onScrollHide() { hideSelBar() }

// ---- 块手柄滚动跟随：milkdown 插件不监听自身滚动，滚动时手柄会停留在旧绝对坐标上 ----
// 按 scrollTop 增量同步 top，使手柄贴着当前块同步位移（滚动期间挂 .mk-following 取消过渡，
// 滚动停止 80ms 后恢复平滑吸附；后续 mousemove 由插件节流重新计算绝对坐标，天然收敛）
let scrollRoot: HTMLElement | null = null
let blockHandle: HTMLElement | null = null
let lastScrollTop = 0
let followTimer: ReturnType<typeof setTimeout> | null = null

function onScrollFollow() {
  const root = scrollRoot
  const h = blockHandle
  if (!root || !h) return
  const st = root.scrollTop
  const dy = st - lastScrollTop
  lastScrollTop = st
  if (h.dataset.show !== 'true' || !dy) return
  const t = parseFloat(h.style.top)
  if (!Number.isFinite(t)) return
  h.classList.add('mk-following')
  h.style.top = `${t - dy}px`
  if (followTimer) clearTimeout(followTimer)
  followTimer = setTimeout(() => h.classList.remove('mk-following'), 80)
}

// ---- 写作动作：skill=writing，结果可替换 / 插入（与 Vditor 版 prompt 完全一致） ----
function buildQuery(action: SelAction, text: string): string {
  const map: Record<SelAction, string> = {
    polish: `请润色以下文本，保持原意，使表达更流畅、专业、简洁：\n\n${text}`,
    continue: `请基于以下文本续写，保持语气与风格一致，自然衔接：\n\n${text}`,
    translate: `请翻译以下文本，保持原意与语气：\n\n${text}`,
    fix: `请纠正以下文本的语法、用词与标点错误，输出修正后的完整版本：\n\n${text}`,
  }
  return map[action]
}
async function runAction(action: SelAction) {
  if (!selBar.value) return
  selBusy.value = action
  try {
    const r = await agentApi.ask({ query: buildQuery(action, selBar.value.text), scope: 'personal', skill: 'writing' })
    selResult.value = { text: r.answer.trim(), action }
  } catch {
    ui.toast('AI 写作失败，请检查 API 配置')
  }
  selBusy.value = ''
}

// 替换 / 插入：parserCtx 解析 AI 产出为 ProseMirror Node，经事务写入（D-4，替代 DOM hack）
function applyResult(mode: 'replace' | 'insert') {
  if (!selResult.value || !crepe) return
  crepe.editor.action((ctx) => {
    const view = ctx.get(editorViewCtx)
    const parser = ctx.get(parserCtx)
    const frag = parser(selResult.value!.text)
    let tr = view.state.tr
    if (mode === 'replace') {
      // 以保存的选区重建 TextSelection，避免点击浮动栏后 DOM 选区漂移
      tr = tr.setSelection(TextSelection.create(view.state.doc, savedFrom, savedTo))
    }
    view.dispatch(tr.replaceSelectionWith(frag).scrollIntoView())
    view.focus()
  })
  hideSelBar()
  ui.toast(mode === 'replace' ? '已替换选中文本' : '已插入到光标处')
}

// ---- 引用检索：搜索知识库 → 插入 [title](boke://doc/id)（remark 原样保留任意 scheme） ----
function openRef() {
  refOpen.value = true
  refQuery.value = ''
  refHits.value = []
  void refSearch()
}
function onRefInput() {
  if (refTimer) clearTimeout(refTimer)
  refTimer = setTimeout(() => void refSearch(), 300)
}
async function refSearch() {
  const q = refQuery.value.trim()
  if (!q) { refHits.value = []; return }
  refBusy.value = true
  try {
    const r = await searchApi.unified(q, 'unified')
    refHits.value = r.hits.slice(0, 8)
  } catch { refHits.value = [] }
  refBusy.value = false
}
function insertRef(hit: SearchHit) {
  insertMarkdown(`[${hit.title}](boke://doc/${hit.doc_id})`)
  hideSelBar()
  ui.toast('已插入引用链接')
}

// ---- 对外能力：插入 markdown（引用插入 / pendingInsert 共用），契约与 EditorVditor 对齐 ----
function insertMarkdown(md: string) {
  if (!crepe) return
  crepe.editor.action((ctx) => {
    const view = ctx.get(editorViewCtx)
    const parser = ctx.get(parserCtx)
    const frag = parser(md)
    view.dispatch(view.state.tr.replaceSelectionWith(frag).scrollIntoView())
    view.focus()
  })
}
function focus() {
  crepe?.editor.action((ctx) => ctx.get(editorViewCtx).focus())
}
defineExpose({ insertMarkdown, focus })

// 右栏「推荐」请求插入引用：消费 pendingInsert 后清除（与 Vditor 版一致）
watch(() => kb.pendingInsert, (t) => {
  if (!t) return
  insertMarkdown(t)
  kb.clearPendingInsert()
})
</script>

<template>
  <div class="editor-milkdown-shell" :class="{ 'is-fs': fs }">
    <!-- 自绘精简顶栏（替换 Vditor 12 按钮）：撤销 / 重做 / 全屏 / 字数 -->
    <div class="mk-topbar">
      <button class="mk-tb-btn" title="撤销 (Ctrl+Z)" @click="runUndo"><Icon name="undo" :size="14" /></button>
      <button class="mk-tb-btn" title="重做 (Ctrl+Y)" @click="runRedo"><Icon name="redo" :size="14" /></button>
      <span class="mk-tb-sep"></span>
      <button class="mk-tb-btn" :title="fs ? '退出全屏 (Esc)' : '全屏'" @click="toggleFs">
        <Icon name="expand" :size="14" />
      </button>
      <span class="mk-tb-count">{{ wc }} 字</span>
    </div>
    <div ref="el" class="editor-milkdown" @keydown="onKeydown"></div>
  </div>

  <!-- 选中文本浮动工具栏：AI 写作（润色/续写/翻译/纠错）+ 引用检索（样式与 Vditor 版一致） -->
  <Teleport to="body">
    <div v-if="selBar" class="sel-toolbar" :class="{ flip: selBar.flip }"
      :style="{ left: selBar.x + 'px', top: selBar.y + 'px' }" @mousedown.prevent>
      <template v-if="!selResult && !refOpen">
        <button v-for="a in ACTIONS" :key="a.k" class="st-btn" :disabled="!!selBusy" @click="runAction(a.k)">
          <span v-if="selBusy === a.k" class="st-spin"></span>{{ a.t }}
        </button>
        <span class="st-sep"></span>
        <button class="st-btn" :disabled="!!selBusy" @click="openRef"><Icon name="link" :size="12" />引用</button>
      </template>

      <!-- 写作结果面板：预览 + 替换/插入 -->
      <div v-else-if="selResult" class="st-result">
        <div class="st-res-head">
          <b>{{ ACTIONS.find((a) => a.k === selResult?.action)?.t }}结果</b>
          <button class="st-x" @click="selResult = null"><Icon name="close" :size="12" /></button>
        </div>
        <div class="st-res-body">{{ selResult.text }}</div>
        <div class="st-res-ops">
          <button class="btn btn-ghost" @click="applyResult('replace')">替换选中</button>
          <button class="btn btn-primary" @click="applyResult('insert')">插入到光标</button>
        </div>
      </div>

      <!-- 引用检索面板：搜索知识库 → 点击插入引用链接 -->
      <div v-else class="st-ref">
        <div class="st-ref-input">
          <Icon name="search" :size="12" />
          <input v-model="refQuery" placeholder="搜索记录 / 收集 / Wiki…" @input="onRefInput" @keydown.enter="refSearch" />
        </div>
        <div v-if="refBusy" class="st-ref-empty"><div class="st-spin"></div></div>
        <div v-else-if="refHits.length" class="st-ref-list">
          <button v-for="h in refHits" :key="h.doc_id" class="st-ref-item" @click="insertRef(h)">
            <span class="st-ref-k">{{ h.kind }}</span>
            <span class="st-ref-t">{{ h.title }}</span>
          </button>
        </div>
        <div v-else class="st-ref-empty">输入关键词检索知识库</div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
/* 编辑容器：flex 撑满父级；isolation 防止渲染残留溢出（与 Vditor 版同思路） */
.editor-milkdown-shell {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  position: relative;
  z-index: 0;
  isolation: isolate;
}
.editor-milkdown {
  flex: 1;
  min-height: 0;
  position: relative;
}
/* 全屏：容器脱离文档流覆盖视口 */
.editor-milkdown-shell.is-fs {
  position: fixed;
  inset: 0;
  z-index: 90;
  background: var(--paper);
}

/* ---- 自绘精简顶栏：玻璃按钮 ---- */
.mk-topbar {
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 6px 12px;
  border-bottom: 1px solid var(--line);
  background: color-mix(in srgb, var(--paper) 82%, transparent);
  backdrop-filter: blur(20px) saturate(1.6);
  -webkit-backdrop-filter: blur(20px) saturate(1.6);
}
.mk-tb-btn {
  width: 28px;
  height: 28px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  color: var(--ink-2);
  cursor: pointer;
  transition: background var(--dur-fast), color var(--dur-fast);
}
.mk-tb-btn:hover { background: color-mix(in srgb, var(--brand) 10%, transparent); color: var(--brand); }
.mk-tb-btn:active { transform: scale(0.94); }
.mk-tb-sep { width: 1px; height: 16px; background: var(--line); margin: 0 6px; }
.mk-tb-count {
  margin-left: auto;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-3);
  white-space: nowrap;
}

/* ---- 选中文本浮动工具栏（Teleport 到 body，fixed 定位；样式与 Vditor 版一致） ---- */
.sel-toolbar {
  position: fixed;
  z-index: 9999;
  transform: translate(-50%, -100%);
  margin-top: -10px;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 4px;
  border-radius: 99px;
  background: var(--paper);
  border: 1px solid var(--line);
  box-shadow: 0 14px 34px -10px rgba(20, 22, 40, 0.34);
}
.sel-toolbar.flip { transform: translate(-50%, 0); margin-top: 10px; }
.st-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 11px;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 700;
  color: var(--ink-2);
  cursor: pointer;
  white-space: nowrap;
}
.st-btn:hover:not(:disabled) { color: var(--brand); background: rgba(94, 92, 230, 0.09); }
.st-btn:disabled { opacity: 0.5; cursor: default; }
.st-btn svg { width: 12px; height: 12px; }
.st-sep { width: 1px; height: 16px; background: var(--line); margin: 0 3px; }
.st-spin {
  width: 11px;
  height: 11px;
  border: 2px solid rgba(94, 92, 230, 0.25);
  border-top-color: var(--brand);
  border-radius: 50%;
  animation: st-rot 0.7s linear infinite;
  display: inline-block;
}
@keyframes st-rot { to { transform: rotate(360deg); } }

/* 写作结果面板 */
.st-result {
  position: absolute;
  top: calc(100% + 8px);
  left: 50%;
  transform: translateX(-50%);
  width: min(360px, 80vw);
  border-radius: 12px;
  background: var(--paper);
  border: 1px solid var(--line);
  box-shadow: 0 18px 44px -12px rgba(20, 22, 40, 0.38);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.st-res-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  font-size: 12px;
  color: var(--ink-2);
  border-bottom: 1px solid var(--line);
}
.st-res-head b { flex: 1; }
.st-x {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  display: grid;
  place-items: center;
  color: var(--ink-3);
  cursor: pointer;
}
.st-x:hover { color: #ff375f; background: rgba(255, 55, 95, 0.09); }
.st-res-body {
  max-height: 220px;
  overflow-y: auto;
  padding: 12px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ink);
  white-space: pre-wrap;
  word-break: break-word;
}
.st-res-ops { display: flex; gap: 8px; padding: 10px 12px; border-top: 1px solid var(--line); }
.st-res-ops .btn { flex: 1; justify-content: center; }

/* 引用检索面板 */
.st-ref {
  position: absolute;
  top: calc(100% + 8px);
  left: 50%;
  transform: translateX(-50%);
  width: min(300px, 76vw);
  border-radius: 12px;
  background: var(--paper);
  border: 1px solid var(--line);
  box-shadow: 0 18px 44px -12px rgba(20, 22, 40, 0.38);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.st-ref-input {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 9px 12px;
  border-bottom: 1px solid var(--line);
  color: var(--ink-3);
}
.st-ref-input input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  font-size: 12.5px;
  background: transparent;
  color: var(--ink);
}
.st-ref-list { max-height: 240px; overflow-y: auto; padding: 4px; }
.st-ref-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 9px;
  border-radius: 8px;
  font-size: 12px;
  color: var(--ink);
  cursor: pointer;
  text-align: left;
}
.st-ref-item:hover { background: rgba(94, 92, 230, 0.09); color: var(--brand); }
.st-ref-k {
  flex-shrink: 0;
  font-size: 9px;
  font-weight: 800;
  color: var(--ink-3);
  background: rgba(30, 32, 50, 0.07);
  padding: 2px 6px;
  border-radius: 5px;
  text-transform: uppercase;
}
.st-ref-t { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.st-ref-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 18px;
  font-size: 11.5px;
  color: var(--ink-3);
}
</style>
