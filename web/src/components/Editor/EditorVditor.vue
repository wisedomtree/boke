<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Vditor from 'vditor'
import 'vditor/dist/index.css'
// 本地引入中文语言包：vditor 默认按 lang 从 CDN 拉取 i18n（无网/内网环境会 404 导致编辑器空白），
// 这里预置到 window.VditorI18n 并以 options.i18n 传入，Vditor 检测到 i18n 后跳过 CDN 请求。
import 'vditor/dist/js/i18n/zh_CN.js'
import { useUiStore } from '@/stores/ui'
import { useKbStore } from '@/stores/kb'
import { agentApi } from '@/api/agent'
import { searchApi } from '@/api/search'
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
const gutter = ref<HTMLElement | null>(null)
const gutterIn = ref<HTMLElement | null>(null)
let vd: Vditor | null = null
let internal = false

// ---- 左侧行号 gutter：视觉块锚定 ----
// IR/wysiwyg 模式下源行与视觉块并非 1:1（`# 标题` 一行渲染为大标题块、列表项吸收空行、
// 连续文本行合并为同一段落等），逐源行等距排数字必然错位。
// 改为：扫描 .vditor-reset 的渲染块，按每个块的真实渲染位置定位数字，标注该块的起始源行号。
type GutterAnchor = { line: number; y: number }
const gutterAnchors = ref<GutterAnchor[]>([])
const gutterScroll = ref(0)
let rebuildTimer: ReturnType<typeof setTimeout> | null = null
let domObs: MutationObserver | null = null

function scheduleRebuild(delay = 120) {
  if (rebuildTimer) clearTimeout(rebuildTimer)
  rebuildTimer = setTimeout(rebuildGutter, delay)
}

// 解析 md 源文：返回每个视觉块的起始源行号（顺序与渲染块一一对应）
function sourceBlockStarts(value: string): number[] {
  const lines = (value || '').split('\n')
  const starts: number[] = []
  let inFence = false, inPara = false, inQuote = false, inTable = false
  for (let i = 0; i < lines.length; i++) {
    const t = lines[i].trim()
    if (/^(```|~~~)/.test(t)) { // 围栏代码块：整体一块
      if (!inFence) starts.push(i + 1)
      inFence = !inFence; inPara = inQuote = inTable = false
      continue
    }
    if (inFence) continue
    if (!t) { inPara = inQuote = inTable = false; continue }
    if (/^([-*+]|\d{1,9}[.)])\s+/.test(t)) { starts.push(i + 1); inPara = true; inQuote = inTable = false; continue }
    if (/^#{1,6}(\s|$)/.test(t)) { starts.push(i + 1); inPara = true; inQuote = inTable = false; continue }
    if (/^>/.test(t)) { // 连续引用行合并为一个块
      if (!inQuote) starts.push(i + 1)
      inQuote = true; inPara = inTable = false
      continue
    }
    if (/^\|.*\|/.test(t)) { // 表格：整体一块
      if (!inTable) starts.push(i + 1)
      inTable = true; inPara = inQuote = false
      continue
    }
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(t)) { starts.push(i + 1); inPara = inQuote = inTable = false; continue }
    if (!inPara) { starts.push(i + 1); inPara = true; inQuote = inTable = false }
  }
  return starts
}

// 收集编辑区渲染块（文档顺序）：p/h1-h6/table/pre/hr/blockquote 各一块，列表逐 li 一块
function collectBlocks(root: HTMLElement): HTMLElement[] {
  const out: HTMLElement[] = []
  const walk = (parent: HTMLElement) => {
    for (const child of Array.from(parent.children)) {
      const c = child as HTMLElement
      const tag = c.tagName
      if (/^H[1-6]$/.test(tag) || tag === 'P' || tag === 'TABLE' || tag === 'PRE' || tag === 'HR' || tag === 'BLOCKQUOTE') {
        out.push(c)
      } else if (tag === 'UL' || tag === 'OL') {
        c.querySelectorAll('li').forEach((li) => out.push(li as HTMLElement))
      } else if (c.children.length) {
        walk(c)
      }
    }
  }
  walk(root)
  return out
}

function rebuildGutter() {
  rebuildTimer = null
  const reset = el.value?.querySelector('.vditor-reset') as HTMLElement | null
  // sv 分屏模式编辑侧为纯文本框（无渲染块对应关系），隐藏数字避免误导
  if (!reset || el.value?.querySelector('.vditor-sv')) { gutterAnchors.value = []; return }
  const value = (() => { try { return vd?.getValue() ?? '' } catch { return props.modelValue || '' } })()
  const starts = sourceBlockStarts(value)
  const blocks = collectBlocks(reset)
  const n = Math.min(starts.length, blocks.length)
  if (!n) { gutterAnchors.value = []; return }
  // 找 reset 的滚动容器，把块的视口位置换算为内容坐标（gutter 随 scrollTop 平移）
  let sp: HTMLElement | null = reset.parentElement
  while (sp) {
    const cs = getComputedStyle(sp)
    if (/(auto|scroll)/.test(cs.overflowY) && sp.scrollHeight > sp.clientHeight) break
    sp = sp.parentElement
  }
  const baseTop = reset.getBoundingClientRect().top
  const anchors: GutterAnchor[] = []
  for (let i = 0; i < n; i++) {
    const y = blocks[i].getBoundingClientRect().top - baseTop + (sp?.scrollTop || 0)
    anchors.push({ line: starts[i], y: Math.max(0, y) })
  }
  gutterAnchors.value = anchors
}
function onEditorScroll(e: Event) {
  const t = e.target as HTMLElement
  if (t && typeof t.scrollTop === 'number' && t.scrollHeight > t.clientHeight) {
    gutterScroll.value = t.scrollTop
  }
}
function onGutterResize() { scheduleRebuild(200) }

// vditor 的类型声明已在全局注册 window.VditorI18n（ITips）
const I18N_ZH = window.VditorI18n

onMounted(() => {
  if (!el.value) return
  vd = new Vditor(el.value, {
    value: props.modelValue || '',
    mode: 'ir',                            // 即时渲染：支持直接输入 `---` 等 md 语法实时转换，流畅度更佳
    preview: { mode: 'both' },
    theme: ui.theme === 'dark' ? 'dark' : 'classic',
    lang: 'zh_CN',
    i18n: I18N_ZH,                         // 本地语言包，避免运行时请求 unpkg CDN
    height: '100%',
    cache: { enable: false },
    toolbar: [
      'emoji', 'headings', 'bold', 'italic', 'strike',
      '|', 'list', 'ordered-list', 'check', 'quote', 'line',
      '|', 'code', 'inline-code', 'link', 'table', 'image', 'upload',
      '|', 'undo', 'redo', '|', 'fullscreen', 'outline',
      // mode 子工具栏必须是对象数组（字符串会触发 Vditor TypeError 导致编辑器初始化崩溃）
      { name: 'mode', tip: '切换编辑模式', toolbar: [
        { name: 'wysiwyg', tip: '所见即所得' },
        { name: 'ir', tip: '即时渲染' },
        { name: 'sv', tip: '分屏预览' },
      ] },
    ],
    upload: {
      url: '/api/upload/image',
      fieldName: 'file',
      max: 8 * 1024 * 1024,
      accept: 'image/*',
      handler: (files: File[]): string | null => {
        const f = files[0]
        if (!f) return null
        const fd = new FormData()
        fd.append('file', f)
        fetch('/api/upload/image', { method: 'POST', body: fd })
          .then((r) => r.json())
          .then((d: { url?: string }) => {
            if (d?.url) vd?.insertValue(`![](${d.url})`)
          })
          .catch(() => { /* 上传失败静默 */ })
        return null
      },
    },
    input(value: string) {
      internal = true
      scheduleRebuild(120)
      emit('update:modelValue', value)
      emit('change', value)
    },
  })
  rebuildGutter()
  scheduleRebuild(350) // 初次内容渲染可能异步，延迟兜底一次
  el.value?.addEventListener('scroll', onEditorScroll, true)
  // 模式切换/动态渲染兜底：观察编辑区 DOM 结构变化后重建锚点
  domObs = new MutationObserver(() => scheduleRebuild(160))
  domObs.observe(el.value, { childList: true, subtree: true })
  document.addEventListener('selectionchange', onSelectionChange)
  document.addEventListener('scroll', onScrollHide, true)
  window.addEventListener('resize', onScrollHide)
  window.addEventListener('resize', onGutterResize)
})

watch(() => props.modelValue, (v) => {
  if (vd && !internal && v !== vd.getValue()) {
    vd.setValue(v || '')
    scheduleRebuild(60)
  }
  internal = false
})
watch(() => ui.theme, (t) => {
  vd?.setTheme(t === 'dark' ? 'dark' : 'classic')
  scheduleRebuild(200)
})
// 右栏「推荐」请求插入引用：消费 pendingInsert 后清除
watch(() => kb.pendingInsert, (t) => {
  if (!t) return
  vd?.insertValue(t)
  vd?.focus()
  kb.clearPendingInsert()
})

onBeforeUnmount(() => {
  vd?.destroy()
  vd = null
  if (rebuildTimer) { clearTimeout(rebuildTimer); rebuildTimer = null }
  domObs?.disconnect()
  domObs = null
  el.value?.removeEventListener('scroll', onEditorScroll, true)
  document.removeEventListener('selectionchange', onSelectionChange)
  document.removeEventListener('scroll', onScrollHide, true)
  window.removeEventListener('resize', onScrollHide)
  window.removeEventListener('resize', onGutterResize)
})

// ---- 选中文本浮动工具栏（AI 写作助手 + 引用检索）----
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
let savedRange: Range | null = null
let refTimer: ReturnType<typeof setTimeout> | null = null

function isInsideEditor(): boolean {
  const sel = window.getSelection()
  if (!sel || !sel.rangeCount) return false
  return el.value ? el.value.contains(sel.getRangeAt(0).commonAncestorContainer) : false
}

function hideSelBar() {
  selBar.value = null
  selResult.value = null
  refOpen.value = false
  refQuery.value = ''
  refHits.value = []
  savedRange = null
  if (refTimer) { clearTimeout(refTimer); refTimer = null }
}

function onSelectionChange() {
  // 开关关闭时不显示浮动工具栏
  if (!ui.editorAiTools) { hideSelBar(); return }
  // 结果/引用面板打开时不打断（按钮 mousedown.prevent 已保选区，这里兜底）
  if (selResult.value || refOpen.value) return
  const sel = window.getSelection()
  if (!sel || sel.isCollapsed || !sel.rangeCount || !isInsideEditor()) { hideSelBar(); return }
  const text = sel.toString().trim()
  if (!text) { hideSelBar(); return }
  const rect = sel.getRangeAt(0).getBoundingClientRect()
  if (rect.width === 0 && rect.height === 0) { hideSelBar(); return }
  savedRange = sel.getRangeAt(0).cloneRange()
  selBar.value = { x: rect.left + rect.width / 2, y: rect.top, text, flip: rect.top < 90 }
}
function onScrollHide() { hideSelBar() }

// ---- 写作动作：skill=writing，结果可替换 / 插入 ----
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
function applyResult(mode: 'replace' | 'insert') {
  if (!selResult.value) return
  const newText = selResult.value.text
  if (mode === 'replace' && savedRange) {
    savedRange.deleteContents()
    const tn = document.createTextNode(newText)
    savedRange.insertNode(tn)
    savedRange.setStartAfter(tn)
    savedRange.collapse(true)
    const sel = window.getSelection()
    if (sel) { sel.removeAllRanges(); sel.addRange(savedRange) }
  } else {
    vd?.insertValue(newText)
  }
  vd?.focus()
  hideSelBar()
  ui.toast(mode === 'replace' ? '已替换选中文本' : '已插入到光标处')
}

// ---- 引用检索（P1-③ 降级：气泡内「引用」按钮，检索→插入带溯源引用）----
function openRef() {
  refOpen.value = true
  refQuery.value = ''
  refHits.value = []
  refSearch()
}
function onRefInput() {
  if (refTimer) clearTimeout(refTimer)
  refTimer = setTimeout(refSearch, 300)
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
  vd?.insertValue(`[${hit.title}](boke://doc/${hit.doc_id})`)
  vd?.focus()
  hideSelBar()
  ui.toast('已插入引用链接')
}
</script>

<template>
  <div class="vditor-shell">
    <!-- 左侧行号 gutter：数字锚定到各渲染块真实位置，随滚动同步平移 -->
    <div ref="gutter" class="ed-gutter">
      <div class="ed-gutter-in" :style="{ transform: 'translateY(-' + gutterScroll + 'px)' }">
        <span v-for="(a, i) in gutterAnchors" :key="i" class="ed-gutter-n" :style="{ top: a.y + 'px' }">{{ a.line }}</span>
      </div>
    </div>
    <div class="ed-main">
      <div ref="el" class="vditor-wrap"></div>
    </div>
  </div>

  <!-- 选中文本浮动工具栏：AI 写作（润色/续写/翻译/纠错）+ 引用检索 -->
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
/* 编辑区为实底 paper（内部细节不随图层2透明；isolation 防止渲染残留溢出到设置页） */
.vditor-shell{display:flex;flex:1;min-height:0;position:relative;z-index:0;isolation:isolate}
/* 左侧行号 gutter：数字绝对定位到各渲染块的 y 坐标，in 层随编辑区 scrollTop 平移 */
.ed-gutter{flex-shrink:0;width:46px;overflow:hidden;text-align:right;padding-right:12px;
  user-select:none;background:var(--paper);border-right:1px solid var(--line);
  color:var(--ink-3);font:11px/1.7 ui-monospace,"SF Mono",Menlo,Consolas,monospace}
.ed-gutter-in{position:relative;height:100%;will-change:transform}
.ed-gutter-n{position:absolute;right:0;white-space:nowrap}
.ed-main{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column}
.vditor-wrap{flex:1;min-height:0;overflow:hidden;position:relative}
.vditor-wrap :deep(.vditor){height:100%;border:none;border-radius:0}
.vditor-wrap :deep(.vditor-content){background:var(--paper)}
.vditor-wrap :deep(.vditor-ir pre.vditor-reset){background:transparent;padding:18px 26px}

/* 表格随主题使用设计令牌：覆盖 vditor 默认浅色硬编码，深/浅主题均协调；单元格可换行避免宽表横向溢出 */
.vditor-wrap :deep(.vditor-reset table){
  display:block;overflow-x:auto;border-collapse:collapse;border-spacing:0;width:100%;margin:12px 0;font-size:13px}
.vditor-wrap :deep(.vditor-reset table tr){background:transparent;border-top:1px solid var(--line)}
.vditor-wrap :deep(.vditor-reset table td),
.vditor-wrap :deep(.vditor-reset table th){
  padding:7px 12px;border:1px solid var(--line);word-break:break-word;white-space:normal;text-align:left}
.vditor-wrap :deep(.vditor-reset table th){font-weight:700;color:var(--ink);background:color-mix(in srgb,var(--brand) 8%,transparent)}
.vditor-wrap :deep(.vditor-reset table tbody tr:nth-child(2n)){background:rgba(30,32,50,.03)}

/* ---- 选中文本浮动工具栏（Teleport 到 body，fixed 定位） ---- */
.sel-toolbar{position:fixed;z-index:9999;transform:translate(-50%,-100%);margin-top:-10px;
  display:flex;align-items:center;gap:2px;padding:4px;border-radius:99px;
  background:var(--paper);border:1px solid var(--line);box-shadow:0 14px 34px -10px rgba(20,22,40,.34)}
.sel-toolbar.flip{transform:translate(-50%,0);margin-top:10px}
.st-btn{display:inline-flex;align-items:center;gap:4px;padding:5px 11px;border-radius:99px;
  font-size:12px;font-weight:700;color:var(--ink-2);cursor:pointer;white-space:nowrap}
.st-btn:hover:not(:disabled){color:var(--brand);background:color-mix(in srgb,var(--brand) 9%,transparent)}
.st-btn:disabled{opacity:.5;cursor:default}
.st-btn svg{width:12px;height:12px}
.st-sep{width:1px;height:16px;background:var(--line);margin:0 3px}
.st-spin{width:11px;height:11px;border:2px solid color-mix(in srgb,var(--brand) 25%,transparent);border-top-color:var(--brand);
  border-radius:50%;animation:st-rot .7s linear infinite;display:inline-block}
@keyframes st-rot{to{transform:rotate(360deg)}}

/* 写作结果面板 */
.st-result{position:absolute;top:calc(100% + 8px);left:50%;transform:translateX(-50%);
  width:min(360px,80vw);border-radius:12px;background:var(--paper);border:1px solid var(--line);
  box-shadow:0 18px 44px -12px rgba(20,22,40,.38);overflow:hidden;display:flex;flex-direction:column}
.st-res-head{display:flex;align-items:center;gap:8px;padding:9px 12px;font-size:12px;color:var(--ink-2);
  border-bottom:1px solid var(--line)}
.st-res-head b{flex:1}
.st-x{width:22px;height:22px;border-radius:6px;display:grid;place-items:center;color:var(--ink-3);cursor:pointer}
.st-x:hover{color:#FF375F;background:rgba(255,55,95,.09)}
.st-res-body{max-height:220px;overflow-y:auto;padding:12px;font-size:12.5px;line-height:1.7;color:var(--ink);
  white-space:pre-wrap;word-break:break-word}
.st-res-ops{display:flex;gap:8px;padding:10px 12px;border-top:1px solid var(--line)}
.st-res-ops .btn{flex:1;justify-content:center}

/* 引用检索面板 */
.st-ref{position:absolute;top:calc(100% + 8px);left:50%;transform:translateX(-50%);
  width:min(300px,76vw);border-radius:12px;background:var(--paper);border:1px solid var(--line);
  box-shadow:0 18px 44px -12px rgba(20,22,40,.38);overflow:hidden;display:flex;flex-direction:column}
.st-ref-input{display:flex;align-items:center;gap:7px;padding:9px 12px;border-bottom:1px solid var(--line);color:var(--ink-3)}
.st-ref-input input{flex:1;min-width:0;border:none;outline:none;font-size:12.5px;background:transparent;color:var(--ink)}
.st-ref-list{max-height:240px;overflow-y:auto;padding:4px}
.st-ref-item{display:flex;align-items:center;gap:8px;width:100%;padding:7px 9px;border-radius:8px;
  font-size:12px;color:var(--ink);cursor:pointer;text-align:left}
.st-ref-item:hover{background:color-mix(in srgb,var(--brand) 9%,transparent);color:var(--brand)}
.st-ref-k{flex-shrink:0;font-size:9px;font-weight:800;color:var(--ink-3);background:rgba(30,32,50,.07);
  padding:2px 6px;border-radius:5px;text-transform:uppercase}
.st-ref-t{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.st-ref-empty{display:flex;align-items:center;justify-content:center;gap:8px;padding:18px;
  font-size:11.5px;color:var(--ink-3)}
</style>
