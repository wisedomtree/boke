<script setup lang="ts">
// 中栏「文件浏览器」的列表体：只渲染条目（列表/网格），过滤/排序/视图由 store + KbTopBar 驱动。
// 三组共用一套交互，仅数据源与行内信息（发布态 / 格式 / 编译态）不同，避免三份近似实现漂移。
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { kbApi } from '@/api/kb'
import type { CollectFile, DocListItem, WikiDoc } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import DualTrack from '@/components/Ui/DualTrack.vue'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'

const props = defineProps<{ group: 'mine' | 'other' | 'wiki' }>()
const kb = useKbStore()
const ui = useUiStore()

// 列表体只读工具状态：过滤与排序已在 store getter 里完成（顶栏与这里必须共用同一份数据源）
// 视图兜底：timeline 只在「已发布」下有效；切到草稿/文件夹总览时回落到列表，避免出现无意义的分月
const view = computed(() => {
  const v = kb.browse[props.group].view
  return props.group === 'mine' && v === 'timeline' && kb.recState !== 'pub' ? 'list' : v
})
const kw = computed(() => kb.browse[props.group].q.trim())

const docs = computed<DocListItem[]>(() => kb.recFolderDocs)
const files = computed<CollectFile[]>(() => kb.collectFolderDocs)
const wikis = computed<WikiDoc[]>(() => kb.wikiFolderDocs)
const ingesting = computed(() => new Set(kb.collectIngesting))

// 已发布时间线：按年月分组（组内固定按更新时间倒序，避免排序切成「名称」后分月错乱）
const timelineGroups = computed(() => {
  const sorted = [...docs.value].sort((a, b) => (b.updated_at || '').localeCompare(a.updated_at || ''))
  const groups: { key: string; label: string; items: DocListItem[] }[] = []
  for (const d of sorted) {
    const m = (d.updated_at || '').slice(0, 7)
    const key = m || '未知'
    const label = m ? `${m.slice(0, 4)} 年 ${m.slice(5, 7)} 月` : '未知时间'
    const last = groups[groups.length - 1]
    if (last && last.key === key) last.items.push(d)
    else groups.push({ key, label, items: [d] })
  }
  return groups
})

// ---- 展示辅助：格式色 / 词条状态 / 时间 ----
const fmtBg: Record<string, string> = {
  pdf: 'var(--brand)', doc: 'var(--brand-2)', md: 'var(--brand-3)', ppt: 'var(--brand)', xls: 'var(--brand-3)', web: 'var(--teal)',
}
function fmtBgColor(fmt: string) {
  return fmtBg[fmt] || 'color-mix(in srgb, var(--brand-2) 55%, var(--ink-2))'
}
function kindMeta(k: string) {
  const map: Record<string, { t: string; c: string }> = {
    compiled: { t: '已编译', c: 'green' },
    pending_compile: { t: '待编译', c: 'orange' },
    raw_cut: { t: '直切', c: 'blue' },
    pending: { t: '待索引', c: 'gray' },
    indexing: { t: '索引中', c: 'blue' },
    failed: { t: '失败', c: 'red' },
  }
  return map[k] || { t: k, c: 'gray' }
}
function fmtTime(iso: string) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}
function fmtSize(n: number) {
  if (!n) return ''
  return n >= 1024 * 1024 ? `${Math.round(n / 1024 / 1024)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
}
// 归一化状态：收集的「原始 → Markdown」是原料处理的第一阶段，必须在列表里可见
const MD_LABEL: Record<string, string> = {
  native: '原文即 MD', ready: '已转 MD', missing: '待转 MD', unsupported: '不转 MD',
}
function mdState(s?: string) {
  if (s === 'native' || s === 'ready') return 'ok'
  if (s === 'unsupported') return 'no'
  return 'wait'
}
function wikiTime(w: WikiDoc) {
  return String((w.meta?.updated_at as string) || (w.meta?.created_at as string) || '')
}

// ---- 条目备注（第61轮用户第2点）：列表里就地写一句批注，跟着行显示。
// 存本地（kb.notes），不触碰后端 schema；三组共用一套交互，避免三种写法。
const noteEditing = ref('')
const noteText = ref('')
function noteOf(group: 'mine' | 'other' | 'wiki', key: string) {
  return kb.notes[`${group}:${key}`] || ''
}
function startNote(group: 'mine' | 'other' | 'wiki', key: string, ev?: MouseEvent) {
  ev?.stopPropagation()
  noteEditing.value = `${group}:${key}`
  noteText.value = noteOf(group, key)
  nextTick(() => {
    const el = document.querySelector<HTMLInputElement>('.kbx-note-input')
    el?.focus()
    el?.select()
  })
}
function commitNote(group: 'mine' | 'other' | 'wiki', key: string) {
  if (noteEditing.value !== `${group}:${key}`) return
  kb.setNote(group, key, noteText.value.trim())
  noteEditing.value = ''
}

// ---- 打开条目：记录进编辑器、收集进预览、词条进详情（二级页由 KbMid 承接）----
function openDoc(d: DocListItem) { kb.openDoc(d.id) }
function openCollect(c: CollectFile) { kb.selectCollect(c) }
function openWiki(w: WikiDoc) { kb.selectWiki(w.id) }

// ---- 拖拽：写入 store 的 drag 源，左栏文件夹据此收口 ----
function onDragStart(key: string, ev: DragEvent) {
  kb.startDrag(props.group, key)
  if (ev.dataTransfer) {
    ev.dataTransfer.effectAllowed = 'move'
    ev.dataTransfer.setData('text/plain', key)
  }
}
function onDragEnd() { kb.clearDrag() }

// ---- 词条逐条确认编译（与左栏「全部编译」同一后端能力）----
const compileBusy = ref('')
async function compileOne(w: WikiDoc) {
  compileBusy.value = w.id
  try {
    const r = await kb.compileWiki(w.id)
    ui.toast(r.status === 'compiled' ? `已编译「${r.wiki_title || w.wiki_title || w.name}」` : (r.error || '编译未完成'))
  } catch {
    ui.toast('编译失败（请检查 AI 设置中的 API Key）')
  }
  compileBusy.value = ''
}

// ---- 记录右键菜单：打开文件所在位置 / 删除 ----
const ctx = ref<{ x: number; y: number; doc: DocListItem } | null>(null)
const cnf = ref<{ t: string; m: string; danger?: boolean; busy?: boolean; run: () => Promise<void> } | null>(null)
function openCtx(doc: DocListItem, ev: MouseEvent) {
  ev.preventDefault()
  ev.stopPropagation()
  const x = Math.min(ev.clientX, window.innerWidth - 190)
  const y = Math.min(ev.clientY, window.innerHeight - 96)
  ctx.value = { x, y, doc }
}
function closeCtx() { ctx.value = null }
async function ctxOpenFolder() {
  const d = ctx.value?.doc
  closeCtx()
  if (!d) return
  try {
    const r = await kbApi.openFolder(d.id)
    ui.toast(`已打开文件位置：${r.path}`)
  } catch {
    ui.toast('打开失败：文件可能已被移动或删除')
  }
}
function ctxDelete() {
  const d = ctx.value?.doc
  closeCtx()
  if (!d) return
  cnf.value = {
    t: '删除记录',
    m: `删除「${d.title || '未命名'}」？此操作不可恢复，若已发布会同步从博客移除。`,
    danger: true,
    run: async () => { await kb.removeDoc(d.id); ui.toast('记录已删除') },
  }
}
// 右键备注：列表行中部留白较多，右键是比「悬停找小图标」更直接的入口
function ctxNote() {
  const d = ctx.value?.doc
  closeCtx()
  if (!d) return
  startNote('mine', d.id)
}
async function runConfirm() {
  const c = cnf.value
  if (!c) return
  c.busy = true
  try { await c.run() } finally { cnf.value = null }
}
onMounted(() => document.addEventListener('click', closeCtx))
onBeforeUnmount(() => document.removeEventListener('click', closeCtx))
</script>

<template>
  <div class="kbx">
    <!-- ===== 记录：发布态条目 ===== -->
    <template v-if="group === 'mine'">
      <div v-if="!docs.length" class="kbx-empty">
        <div class="big">📄</div>
        {{ kw ? '没有匹配的条目' : (kb.recState === 'pub' ? '这里还没有已发布文章' : kb.recState === 'priv' ? '这里还没有草稿（未发布）' : '这个文件夹还没有条目') }}
      </div>
      <!-- 时间线：已发布专用，按年月分组（组内条目卡与列表共用同一套样式与交互） -->
      <div v-else-if="view === 'timeline'" class="kbx-body tl">
        <div v-for="grp in timelineGroups" :key="grp.key" class="tl-sec">
          <div class="tl-head">
            <span class="tl-m">{{ grp.label }}</span>
            <span class="tl-n">{{ grp.items.length }} 篇</span>
          </div>
          <div class="tl-list">
            <div v-for="d in grp.items" :key="d.id" class="kbx-item" draggable="true" title="拖到左侧文件夹即可分类"
              @dragstart="onDragStart(d.id, $event)" @dragend="onDragEnd" @click="openDoc(d)" @contextmenu="openCtx(d, $event)">
              <span class="kbx-ic" :class="d.public ? 'pub' : 'priv'"><Icon :name="d.public ? 'eye' : 'note'" :size="13" /></span>
              <div class="kbx-bd">
                <div class="kbx-nm">{{ d.title || '未命名' }}</div>
                <div class="kbx-mt">
                  <span>{{ d.category || '未分类' }}</span>
                  <span v-if="d.updated_at">· {{ fmtTime(d.updated_at) }}</span>
                  <span v-if="d.tags.length">· {{ d.tags.slice(0, 2).join(' / ') }}</span>
                </div>
              </div>
              <span class="kbx-pub" :class="d.public ? 'on' : 'off'">{{ d.public ? '已发布' : '草稿' }}</span>
            </div>
          </div>
        </div>
      </div>
      <div v-else class="kbx-body" :class="view">
        <div v-for="d in docs" :key="d.id" class="kbx-item"
          draggable="true" :title="'拖到左侧文件夹即可分类'" @dragstart="onDragStart(d.id, $event)" @dragend="onDragEnd"
          @click="openDoc(d)" @contextmenu="openCtx(d, $event)">
          <span class="kbx-ic" :class="d.public ? 'pub' : 'priv'"><Icon :name="d.public ? 'eye' : 'note'" :size="13" /></span>
          <div class="kbx-bd">
            <div class="kbx-t">
              <span class="kbx-nm">{{ d.title || '未命名' }}</span>
              <span class="kbx-pub" :class="d.public ? 'on' : 'off'">{{ d.public ? '已发布' : '草稿' }}</span>
            </div>

            <!-- 网格：只留「分类 + 时间」与最多两行标题；备注改由右键 / 行尾按钮添加，不占版面 -->
            <template v-if="view === 'grid'">
              <div class="kbx-mt kbx-mt-foot">
                <span class="kbx-chip">{{ d.category || '未分类' }}</span>
                <span v-if="d.updated_at" class="kbx-time">{{ fmtTime(d.updated_at) }}</span>
              </div>
            </template>

            <!-- 列表：分类 + 标签 + 备注同一行；时间放右侧固定列 -->
            <div v-else class="kbx-mt">
              <span class="kbx-chip">{{ d.category || '未分类' }}</span>
              <span v-for="t in d.tags.slice(0, 3)" :key="t" class="kbx-chip tag">#{{ t }}</span>
              <input v-if="noteEditing === 'mine:' + d.id" v-model="noteText" class="kbx-note-input" placeholder="写一句备注，回车保存" @click.stop
                @keydown.enter="commitNote('mine', d.id)" @keydown.esc="noteEditing = ''" @blur="commitNote('mine', d.id)" />
              <span v-else-if="noteOf('mine', d.id)" class="kbx-note" :title="noteOf('mine', d.id)"
                @click.stop="startNote('mine', d.id, $event)">
                <span class="kbx-note-k">备注</span><span class="kbx-note-v">{{ noteOf('mine', d.id) }}</span>
              </span>
            </div>
          </div>
          <!-- 列表：摘要横向占位，不额外占行高（第64轮按用户要求保留摘要） -->
          <div v-if="view === 'list' && d.excerpt" class="kbx-ex-h" :title="d.excerpt">{{ d.excerpt }}</div>
          <div class="kbx-side">
            <span v-if="view === 'list' && d.updated_at" class="kbx-time">{{ fmtTime(d.updated_at) }}</span>
            <button class="kbx-note-btn" type="button" title="备注" @click.stop="startNote('mine', d.id, $event)">
              <Icon name="note" :size="13" />
            </button>
          </div>
        </div>
      </div>
    </template>

    <!-- ===== 收集：外部文件 ===== -->
    <template v-else-if="group === 'other'">
      <div v-if="kb.collectsLoading" class="kbx-empty"><div class="spin"></div></div>
      <div v-else-if="!files.length" class="kbx-empty">
        <div class="big">📥</div>
        {{ kw || kb.collectFilter !== 'all' ? '没有匹配的文件' : '该文件夹暂无文件，可上传到这里' }}
      </div>
      <div v-else class="kbx-body" :class="view">
        <div v-for="c in files" :key="c.path" class="kbx-item"
          :class="{ ingesting: ingesting.has(c.path) }"
          draggable="true" title="拖到左侧文件夹即可分类" @dragstart="onDragStart(c.path, $event)" @dragend="onDragEnd"
          @contextmenu.prevent.stop="startNote('other', c.path, $event)"
          @click="openCollect(c)">
          <span class="kbx-ic fmt" :style="{ background: fmtBgColor(c.format) }">{{ c.format.toUpperCase().slice(0, 3) }}</span>
          <div class="kbx-bd">
            <div class="kbx-t"><span class="kbx-nm">{{ c.name }}</span></div>

            <!-- 网格：只留「大小 + 双轨状态」；格式已由左侧色块表达，路径/备注不占版面 -->
            <template v-if="view === 'grid'">
              <div class="kbx-mt kbx-mt-foot">
                <span v-if="c.size" class="kbx-chip">{{ fmtSize(c.size) }}</span>
                <span v-if="c.md_status" class="kbx-md" :class="mdState(c.md_status)">{{ MD_LABEL[c.md_status] || c.md_status }}</span>
                <DualTrack v-if="!ingesting.has(c.path)" :indexed="!!c.in_wiki" :compiled="!!c.compiled" />
                <span v-else class="cf-ing"><span class="spin"></span>摄入中</span>
              </div>
            </template>

            <!-- 列表：格式/大小/路径 + 备注 + 双轨同一行，行高与记录、词条保持一致 -->
            <div v-else class="kbx-mt">
              <span class="kbx-chip">{{ c.format.toUpperCase() }}</span>
              <span v-if="c.size" class="kbx-chip">{{ fmtSize(c.size) }}</span>
              <span v-if="c.folder" class="kbx-chip">{{ c.folder }}</span>
              <span v-if="c.md_status" class="kbx-md" :class="mdState(c.md_status)">{{ MD_LABEL[c.md_status] || c.md_status }}</span>
              <input v-if="noteEditing === 'other:' + c.path" v-model="noteText" class="kbx-note-input" placeholder="写一句备注，回车保存" @click.stop
                @keydown.enter="commitNote('other', c.path)" @keydown.esc="noteEditing = ''"
                @blur="commitNote('other', c.path)" />
              <span v-else-if="noteOf('other', c.path)" class="kbx-note" :title="noteOf('other', c.path)"
                @click.stop="startNote('other', c.path, $event)">
                <span class="kbx-note-k">备注</span><span class="kbx-note-v">{{ noteOf('other', c.path) }}</span>
              </span>
              <DualTrack v-if="!ingesting.has(c.path)" :indexed="!!c.in_wiki" :compiled="!!c.compiled" />
              <span v-else class="cf-ing"><span class="spin"></span>摄入中</span>
            </div>
          </div>
          <div class="kbx-side">
            <button class="kbx-note-btn" type="button" title="备注" @click.stop="startNote('other', c.path, $event)">
              <Icon name="note" :size="13" />
            </button>
          </div>
        </div>
      </div>
    </template>

    <!-- ===== LLMwiki：词条原文 ===== -->
    <template v-else>
      <div v-if="!wikis.length" class="kbx-empty">
        <div class="big">🧠</div>
        {{ kw ? '没有匹配的词条' : '该文件夹暂无词条，可导入文档到这里' }}
      </div>
      <div v-else class="kbx-body" :class="view">
        <div v-for="w in wikis" :key="w.id" class="kbx-item"
          draggable="true" title="拖到左侧文件夹即可分类" @dragstart="onDragStart(w.id, $event)" @dragend="onDragEnd"
          @contextmenu.prevent.stop="startNote('wiki', w.id, $event)"
          @click="openWiki(w)">
          <span class="kbx-ic fmt" :style="{ background: fmtBgColor(w.format) }">{{ w.format.toUpperCase().slice(0, 3) }}</span>
          <div class="kbx-bd">
            <div class="kbx-t"><span class="kbx-nm">{{ w.wiki_title || w.name }}</span></div>

            <!-- 网格：只留「分块数 + 状态 + 时间」；来源文件名与备注属于低价值信息，只在列表/右键保留 -->
            <template v-if="view === 'grid'">
              <div class="kbx-mt kbx-mt-foot">
                <span class="kbx-chip">{{ w.chunk_count }} 分块</span>
                <i class="kdot" :class="kindMeta(w.kind).c" :title="kindMeta(w.kind).t"></i>
                <span>{{ kindMeta(w.kind).t }}</span>
                <span v-if="wikiTime(w)" class="kbx-time">{{ fmtTime(wikiTime(w)) }}</span>
              </div>
            </template>

            <!-- 列表：来源 + 分块 + 备注同一行 -->
            <div v-else class="kbx-mt">
              <span class="kbx-chip">{{ w.name }}</span>
              <span class="kbx-chip">{{ w.chunk_count }} 分块</span>
              <input v-if="noteEditing === 'wiki:' + w.id" v-model="noteText" class="kbx-note-input" placeholder="写一句备注，回车保存" @click.stop
                @keydown.enter="commitNote('wiki', w.id)" @keydown.esc="noteEditing = ''"
                @blur="commitNote('wiki', w.id)" />
              <span v-else-if="noteOf('wiki', w.id)" class="kbx-note" :title="noteOf('wiki', w.id)"
                @click.stop="startNote('wiki', w.id, $event)">
                <span class="kbx-note-k">备注</span><span class="kbx-note-v">{{ noteOf('wiki', w.id) }}</span>
              </span>
            </div>
          </div>
          <div class="kbx-side">
            <i v-if="view === 'list'" class="kdot" :class="kindMeta(w.kind).c" :title="kindMeta(w.kind).t"></i>
            <span v-if="view === 'list' && wikiTime(w)" class="kbx-time">{{ fmtTime(wikiTime(w)) }}</span>
            <button class="kbx-note-btn" type="button" title="备注" @click.stop="startNote('wiki', w.id, $event)">
              <Icon name="note" :size="13" />
            </button>
            <button v-if="w.kind === 'pending_compile'" class="k-compile" :disabled="compileBusy === w.id"
              title="确认 LLM 编译为结构化词条（消耗少量 token）" @click.stop="compileOne(w)">
              <Icon :name="compileBusy === w.id ? 'undo' : 'kb'" :size="11" />
              {{ compileBusy === w.id ? '编译中' : '编译' }}
            </button>
          </div>
        </div>
      </div>
    </template>

    <Teleport to="body">
      <div v-if="ctx" class="ctx-menu" :style="{ left: ctx.x + 'px', top: ctx.y + 'px' }" @click.stop>
        <button class="ctx-item" @click="ctxOpenFolder"><Icon name="folder" :size="13" />打开文件所在位置</button>
        <button class="ctx-item" @click="ctxNote"><Icon name="note" :size="13" />{{ noteOf('mine', ctx.doc.id) ? '编辑备注' : '添加备注' }}</button>
        <button class="ctx-item danger" @click="ctxDelete"><Icon name="close" :size="13" />删除</button>
      </div>
    </Teleport>

    <ConfirmDialog v-if="cnf" :title="cnf.t" :message="cnf.m" :danger="cnf.danger" :busy="cnf.busy"
      confirm-text="确认" @confirm="runConfirm()" @cancel="cnf = null" />
  </div>
</template>

<style scoped>
.kbx{flex:1;min-height:0;display:flex;flex-direction:column}
/* 列表 / 网格：同一份条目，两种密度（顶栏工具已上移，这里只留内容区） */
.kbx-body{flex:1;min-height:0;overflow-y:auto;padding:12px 16px 22px}
.kbx-body.list{display:flex;flex-direction:column;gap:6px}
.kbx-body.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px;align-content:start}
/* 时间线视图（记录·已发布）：按月分组；月份头是弱信息，不抢条目视线 */
.kbx-body.tl{display:flex;flex-direction:column;gap:18px}
.tl-sec{display:flex;flex-direction:column;gap:6px}
.tl-head{display:flex;align-items:baseline;gap:8px;padding:0 2px 6px;border-bottom:1px solid var(--line)}
.tl-m{font-size:12px;font-weight:800;color:var(--ink-2);letter-spacing:.02em}
.tl-n{font-size:10.5px;font-weight:600;color:var(--ink-3)}
.tl-list{display:flex;flex-direction:column;gap:6px}
/* 第59轮：条目底与面板底拉开一档（--kb-tile）+ 更实的描边——中栏是一列可点卡片，
   不能和白色面板糊在一起；hover 再抬 1px，保证「能点」的反馈一致。 */
.kbx-item{display:flex;align-items:center;gap:9px;padding:9px 11px;border:1px solid color-mix(in srgb,var(--ink) 12%,transparent);border-radius:11px;
  background:var(--kb-tile);cursor:pointer;text-align:left;
  transition:transform var(--dur-fast),box-shadow var(--dur-fast),border-color var(--dur-fast)}
/* 第64轮：三组列表统一两行 56px；网格改紧凑 84px（备注退出网格，标题最多两行） */
.kbx-body.list .kbx-item{min-height:56px}
.kbx-body.tl .kbx-item{min-height:56px}
.kbx-body.grid .kbx-item{min-height:84px;align-items:stretch}
.kbx-body.grid .kbx-bd{display:flex;flex-direction:column}
.kbx-body.grid .kbx-ic,.kbx-body.grid .kbx-side{align-self:flex-start}
.kbx-item:hover{border-color:color-mix(in srgb,var(--brand) 40%,var(--line));transform:translateY(-1px);
  box-shadow:var(--sh-card,0 6px 18px -10px rgba(20,22,40,.3))}
.kbx-item.ingesting{border-color:var(--brand);opacity:.92}
.kbx-ic{width:30px;height:30px;border-radius:8px;display:grid;place-items:center;flex-shrink:0;color:#fff}
.kbx-ic.pub{background:rgba(48,209,88,.16);color:#179a3b}
.kbx-ic.priv{background:rgba(30,32,50,.08);color:var(--ink-2)}
.kbx-ic.fmt{font-size:8px;font-weight:800}
.kbx-bd{flex:1;min-width:0}
/* 标题行：名称与发布态同一基线，状态不再飘在行尾 */
.kbx-t{display:flex;align-items:center;gap:7px;min-width:0}
.kbx-t .kbx-nm{flex:1}
.kbx-nm{font-size:12.5px;font-weight:600;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* 网格：标题允许两行，让长文件名优先占满卡片宽度（用户要求「名字显示更多」） */
.kbx-body.grid .kbx-t{align-items:flex-start}
.kbx-body.grid .kbx-nm{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
  overflow:hidden;line-height:1.4;word-break:break-word}
.kbx-body.grid .kbx-pub{margin-top:1px}
.kbx-mt{display:flex;align-items:center;gap:5px;flex-wrap:wrap;font-size:10.5px;color:var(--ink-3);margin-top:3px}
/* 元信息胶囊：分类/格式/大小同一种弱底色，标签再用淡化品牌色，扫一眼先分清「是什么」与「多大」 */
.kbx-chip{display:inline-flex;align-items:center;max-width:190px;padding:1px 6px;border-radius:5px;
  background:color-mix(in srgb,var(--ink) 6%,transparent);color:var(--ink-2);font-weight:600;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kbx-chip.tag{background:color-mix(in srgb,var(--brand) 9%,transparent);color:var(--brand-d)}
/* 归一化状态：已转/原文即 MD 用成功色，待转换为中性，不支持为警示色——一眼看出原料处于哪一步 */
.kbx-md{display:inline-flex;align-items:center;padding:1px 5px;border-radius:5px;font-weight:700;white-space:nowrap;
  border:1px solid transparent}
.kbx-md.ok{color:color-mix(in srgb,var(--mint) 62%,var(--ink));background:color-mix(in srgb,var(--mint) 12%,transparent);
  border-color:color-mix(in srgb,var(--mint) 30%,transparent)}
.kbx-md.wait{color:var(--ink-3);background:color-mix(in srgb,var(--ink) 5%,transparent);
  border-color:color-mix(in srgb,var(--ink) 12%,transparent)}
.kbx-md.no{color:color-mix(in srgb,var(--warm) 62%,var(--ink));background:color-mix(in srgb,var(--warm) 10%,transparent);
  border-color:color-mix(in srgb,var(--warm) 26%,transparent)}
/* 右侧固定信息列：时间等数字类信息右对齐，宽度稳定，纵向扫读不跳动 */
.kbx-side{display:flex;align-items:center;gap:7px;flex-shrink:0}
.kbx-time{font-size:10px;font-weight:600;color:var(--ink-4);font-variant-numeric:tabular-nums;white-space:nowrap}
.kbx-note-btn{display:grid;place-items:center;width:22px;height:22px;border-radius:6px;border:none;background:none;
  color:var(--ink-4);cursor:pointer;opacity:0;transition:opacity var(--dur-fast),background var(--dur-fast),color var(--dur-fast)}
.kbx-item:hover .kbx-note-btn{opacity:1}
.kbx-note-btn:hover{background:color-mix(in srgb,var(--brand) 10%,transparent);color:var(--brand)}
/* 备注（第63轮）：并入元信息行，左侧品牌细条 + 余下宽度自适应截断，不再单独占一行 */
.kbx-note{display:inline-flex;align-items:baseline;gap:5px;flex:1 1 120px;min-width:0;cursor:text;
  padding-left:7px;border-left:2px solid color-mix(in srgb,var(--brand) 45%,transparent);
  font-size:10.5px;color:var(--ink-2)}
.kbx-note-k{flex:none;font-size:9.5px;font-weight:800;color:var(--brand);letter-spacing:.04em}
.kbx-note-v{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kbx-note-input{flex:1 1 120px;min-width:88px;height:20px;padding:0 7px;border-radius:6px;border:1px solid var(--line);
  background:var(--surface-2);color:var(--ink);font-size:10.5px;outline:none}
.kbx-note-input:focus{border-color:color-mix(in srgb,var(--brand) 55%,transparent);
  box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
/* 列表摘要横向占位：记录列表保留摘要但不增加行高（第64轮用户选择） */
.kbx-ex-h{flex:1 1 0;min-width:0;max-width:34%;align-self:center;padding-left:10px;
  border-left:1px solid var(--line);font-size:10.5px;line-height:1.5;color:var(--ink-3);
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
/* 网格元信息贴底，卡片等高时视觉重心一致 */
.kbx-mt-foot{margin-top:auto;padding-top:4px}
.kbx-mt .cf-ing{margin-top:0}
.kbx-pub{flex:none;font-size:10px;font-weight:700;padding:2px 7px;border-radius:99px}
.kbx-pub.on{background:rgba(48,209,88,.16);color:#179a3b}
.kbx-pub.off{background:rgba(30,32,50,.08);color:var(--ink-2)}
.cf-ing{display:inline-flex;align-items:center;gap:5px;font-size:10px;font-weight:700;color:var(--brand);margin-top:3px}
.cf-ing .spin{width:10px;height:10px;border:2px solid color-mix(in srgb,var(--brand) 25%,transparent);border-top-color:var(--brand);border-radius:50%;animation:spin .7s linear infinite}
.kdot{width:7px;height:7px;border-radius:50%;flex:none;background:var(--ink-3)}
.kdot.green{background:#2F5D50}
.kdot.orange{background:#8A6A3B}
.kdot.blue{background:#1E3A5F}
.kdot.red{background:#B23A2E}
.kdot.gray{background:var(--ink-3)}
/* 逐条编译（仅待编译词条）：小胶囊按钮，避免抢主操作视线 */
.k-compile{flex:none;display:inline-flex;align-items:center;gap:4px;height:22px;padding:0 8px;border-radius:7px;
  font-size:10.5px;font-weight:700;color:var(--brand);border:1px solid color-mix(in srgb,var(--brand) 45%,transparent);
  background:color-mix(in srgb,var(--brand) 8%,transparent);cursor:pointer}
.k-compile:disabled{opacity:.6;cursor:default}
.kbx-empty{flex:1;min-height:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;
  font-size:12px;color:var(--ink-3);padding:24px}
.kbx-empty .big{font-size:30px}
/* 右键菜单（Teleport 到 body，避免玻璃容器裁剪） */
.ctx-menu{position:fixed;z-index:9999;min-width:176px;padding:5px;border-radius:11px;background:var(--surface-4);border:1px solid var(--line);
  box-shadow:0 18px 44px -12px rgba(20,22,40,.38);display:flex;flex-direction:column;gap:2px}
.ctx-item{display:flex;align-items:center;gap:8px;padding:7px 10px;border-radius:7px;font-size:12px;font-weight:600;color:var(--ink);cursor:pointer;text-align:left;width:100%}
.ctx-item:hover{background:rgba(30,32,50,.06)}
.ctx-item.danger{color:#FF375F}
.ctx-item.danger:hover{background:rgba(255,55,95,.09)}
</style>
