<script setup lang="ts">
// 统一评论管理（设计 §4.8）：评论的唯一工作台。
// 分区：待审（flagged 置顶）/ 已发布 / 已拒绝 / 已下架 / 回收站 / 屏蔽词。
// 状态流转全部经审核接口，通用 CRUD 不参与（post_comments 在注册表中为只读）。
import { computed, onMounted, ref } from 'vue'
import { commentsAdminApi, type BannedWord, type CommentStats, type ModerateAction } from '@/api/comments-admin'
import type { CommentItem } from '@/api/interactions'
import { ApiError } from '@/api/client'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'

const ui = useUiStore()

// 分区：文档原列五分区遗漏了「已下架」这一状态（下架是合法动作），此处补上避免评论「消失」无处可查
type Tab = 'pending' | 'published' | 'rejected' | 'hidden' | 'deleted' | 'words'
const TABS: { k: Tab; t: string }[] = [
  { k: 'pending', t: '待审' }, { k: 'published', t: '已发布' }, { k: 'rejected', t: '已拒绝' },
  { k: 'hidden', t: '已下架' }, { k: 'deleted', t: '回收站' }, { k: 'words', t: '屏蔽词' },
]

// 各状态可用动作（与后端 _TRANSITIONS 对齐）
const ACTIONS: Record<string, { a: ModerateAction; t: string; danger?: boolean }[]> = {
  pending: [{ a: 'approve', t: '通过' }, { a: 'reject', t: '拒绝', danger: true }, { a: 'delete', t: '删除', danger: true }],
  published: [{ a: 'hide', t: '下架' }, { a: 'delete', t: '删除', danger: true }],
  rejected: [{ a: 'restore', t: '恢复待审' }, { a: 'delete', t: '删除', danger: true }],
  hidden: [{ a: 'restore', t: '恢复' }, { a: 'delete', t: '删除', danger: true }],
  deleted: [],
}
const STATUS_LABEL: Record<string, string> = {
  pending: '待审', published: '已发布', rejected: '已拒绝', hidden: '已下架', deleted: '已删除',
}

const tab = ref<Tab>('pending')
const stats = ref<CommentStats | null>(null)

const items = ref<CommentItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const q = ref('')
const flaggedOnly = ref(false)
const loading = ref(false)
const err = ref('')

const selected = ref<string[]>([])
const busy = ref(false)

// 拒绝 / 下架需填原因（review_note 对作者与本人可见）
const noteOpen = ref(false)
const noteAction = ref<ModerateAction>('reject')
const noteIds = ref<string[]>([])
const noteText = ref('')

const cnf = ref<{ ids: string[]; title: string } | null>(null)

const words = ref<BannedWord[]>([])
const wordsLoading = ref(false)
const wordForm = ref<{ word: string; action: 'flag' | 'block'; note: string }>({ word: '', action: 'flag', note: '' })
const wordEditId = ref('')
const wordEdit = ref<{ word: string; action: 'flag' | 'block'; note: string }>({ word: '', action: 'flag', note: '' })

const isWords = computed(() => tab.value === 'words')
const pages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const bulkActions = computed(() => ACTIONS[tab.value] || [])
const allSelected = computed(() => items.value.length > 0 && selected.value.length === items.value.length)

function countOf(k: Tab): number {
  const s = stats.value
  if (!s) return 0
  if (k === 'words') return words.value.length
  return (s as unknown as Record<string, number>)[k] ?? 0
}
function msgOf(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return '网络异常，请稍后再试'
}
function fmt(s: string): string {
  const d = new Date(s)
  if (isNaN(d.getTime())) return s
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

// ---- 加载 ----
async function loadStats() {
  try { stats.value = await commentsAdminApi.stats() } catch { /* 徽标非关键 */ }
}
async function loadList() {
  loading.value = true
  err.value = ''
  try {
    const r = await commentsAdminApi.list({
      status: tab.value, flagged: flaggedOnly.value || undefined,
      q: q.value || undefined, page: page.value, page_size: pageSize,
    })
    items.value = r.items
    total.value = r.total
  } catch (e) {
    err.value = msgOf(e)
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}
async function loadWords() {
  wordsLoading.value = true
  try { words.value = await commentsAdminApi.bannedWords() } catch (e) { ui.toast(msgOf(e)) }
  finally { wordsLoading.value = false }
}
async function refresh() {
  if (isWords.value) { await loadWords(); loadStats() }
  else { await loadList(); loadStats() }
}
function setTab(k: Tab) {
  if (tab.value === k) return
  tab.value = k
  page.value = 1
  selected.value = []
  q.value = ''
  flaggedOnly.value = false
  refresh()
}
function goPage(p: number) {
  if (p < 1 || p > pages.value || p === page.value) return
  page.value = p
  loadList()
}
function applyFilter() { page.value = 1; loadList() }

// ---- 选择 ----
function toggleSelect(id: string) {
  selected.value = selected.value.includes(id)
    ? selected.value.filter((x) => x !== id)
    : [...selected.value, id]
}
function toggleAll() {
  selected.value = allSelected.value ? [] : items.value.map((i) => i.id)
}

// ---- 审核 ----
function requestAction(ids: string[], action: ModerateAction) {
  if (!ids.length) return
  if (action === 'delete') { cnf.value = { ids, title: ids.length > 1 ? `批量删除 ${ids.length} 条评论` : '删除评论' }; return }
  if (action === 'reject' || action === 'hide') {
    noteAction.value = action
    noteIds.value = ids
    noteText.value = ''
    noteOpen.value = true
    return
  }
  void runModerate(ids, action, '')
}
async function runModerate(ids: string[], action: ModerateAction, note: string) {
  busy.value = true
  try {
    if (ids.length === 1) await commentsAdminApi.moderate(ids[0], action, note)
    else {
      const r = await commentsAdminApi.bulkModerate(ids, action, note)
      if (r.failed.length) ui.toast(`完成 ${r.ok} 条，${r.failed.length} 条因状态不符被跳过`)
    }
    selected.value = []
    noteOpen.value = false
    cnf.value = null
    await refresh()
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    busy.value = false
  }
}
function confirmNote() { void runModerate(noteIds.value, noteAction.value, noteText.value.trim()) }
async function doDelete() {
  if (!cnf.value) return
  await runModerate(cnf.value.ids, 'delete', '')
}

// ---- 屏蔽词 ----
async function addWord() {
  const w = wordForm.value.word.trim()
  if (!w) return
  busy.value = true
  try {
    await commentsAdminApi.addWord({ word: w, action: wordForm.value.action, note: wordForm.value.note.trim() })
    wordForm.value = { word: '', action: 'flag', note: '' }
    await loadWords()
    ui.toast('已添加')
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    busy.value = false
  }
}
function startWordEdit(w: BannedWord) {
  wordEditId.value = w.id
  wordEdit.value = { word: w.word, action: w.action, note: w.note || '' }
}
async function saveWord() {
  if (!wordEditId.value) return
  busy.value = true
  try {
    await commentsAdminApi.updateWord(wordEditId.value, {
      word: wordEdit.value.word.trim(), action: wordEdit.value.action, note: wordEdit.value.note.trim(),
    })
    wordEditId.value = ''
    await loadWords()
    ui.toast('已保存')
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    busy.value = false
  }
}
function askDeleteWord(w: BannedWord) { cnf.value = { ids: [w.id], title: `删除屏蔽词「${w.word}」` } }
async function doDeleteWord() {
  if (!cnf.value) return
  busy.value = true
  try {
    await commentsAdminApi.deleteWord(cnf.value.ids[0])
    cnf.value = null
    await loadWords()
    ui.toast('已删除')
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    busy.value = false
  }
}

onMounted(() => { loadStats(); loadList() })
</script>

<template>
  <div class="cm">
    <div class="cm-tabs">
      <button v-for="t in TABS" :key="t.k" class="cm-tab" :class="{ active: tab === t.k }" @click="setTab(t.k)">
        {{ t.t }}<em v-if="countOf(t.k)" :class="{ hot: t.k === 'pending' }">{{ countOf(t.k) }}</em>
      </button>
    </div>

    <!-- 屏蔽词分区 -->
    <template v-if="isWords">
      <div class="cm-add">
        <input v-model="wordForm.word" class="cm-in" placeholder="输入屏蔽词（≤60 字）" @keydown.enter="addWord" />
        <select v-model="wordForm.action" class="cm-sel">
          <option value="flag">标记待审</option>
          <option value="block">直接拒绝</option>
        </select>
        <input v-model="wordForm.note" class="cm-in" placeholder="备注（可选）" @keydown.enter="addWord" />
        <button class="btn btn-primary" :disabled="busy || !wordForm.word.trim()" @click="addWord"><Icon name="plus" :size="13" />添加</button>
      </div>
      <div class="set-hint" style="margin:8px 0 14px">flag 命中标红待审并置顶；block 命中直接拒绝。匹配前做全角/大小写/分隔符归一化，可拦截「敏*感*词」类绕过。</div>

      <div v-if="wordsLoading" class="empty"><div class="spin"></div></div>
      <div v-else-if="!words.length" class="empty">词库为空。作者自行维护，不预置敏感词。</div>
      <ul v-else class="cm-list">
        <li v-for="w in words" :key="w.id" class="cm-word">
          <template v-if="wordEditId === w.id">
            <input v-model="wordEdit.word" class="cm-in" />
            <select v-model="wordEdit.action" class="cm-sel">
              <option value="flag">标记待审</option>
              <option value="block">直接拒绝</option>
            </select>
            <input v-model="wordEdit.note" class="cm-in" placeholder="备注" />
            <button class="btn btn-primary" :disabled="busy" @click="saveWord">保存</button>
            <button class="btn btn-ghost" @click="wordEditId = ''">取消</button>
          </template>
          <template v-else>
            <span class="cw-word">{{ w.word }}</span>
            <span class="cw-act" :class="w.action">{{ w.action === 'block' ? '直接拒绝' : '标记待审' }}</span>
            <span class="cw-note">{{ w.note || '—' }}</span>
            <span class="sp"></span>
            <button class="cm-op" @click="startWordEdit(w)">编辑</button>
            <button class="cm-op danger" @click="askDeleteWord(w)">删除</button>
          </template>
        </li>
      </ul>
    </template>

    <!-- 评论分区 -->
    <template v-else>
      <div class="cm-bar">
        <input v-model="q" class="cm-in" placeholder="搜索评论内容…" @keydown.enter="applyFilter" />
        <button class="cm-chip" :class="{ on: flaggedOnly }" @click="flaggedOnly = !flaggedOnly; applyFilter()">
          <Icon name="star" :size="12" />仅看命中词
        </button>
        <span class="sp"></span>
        <template v-if="selected.length">
          <span class="cm-sel-info">已选 {{ selected.length }} 条</span>
          <button v-for="a in bulkActions" :key="a.a" class="btn" :class="a.danger ? 'btn-danger-ghost' : 'btn-ghost'"
            :disabled="busy" @click="requestAction(selected, a.a)">{{ a.t }}</button>
        </template>
      </div>

      <div v-if="loading" class="empty"><div class="spin"></div></div>
      <div v-else-if="err" class="empty"><span>加载失败：{{ err }}</span><button class="btn btn-ghost" @click="loadList">重试</button></div>
      <div v-else-if="!items.length" class="empty">{{ tab === 'pending' ? '没有待审评论' : '该分区暂无评论' }}</div>
      <ul v-else class="cm-list">
        <li v-for="c in items" :key="c.id" class="cm-item" :class="{ flagged: c.flagged }">
          <label class="cm-ck"><input type="checkbox" :checked="selected.includes(c.id)" @change="toggleSelect(c.id)" /></label>
          <div class="ci-bd">
            <div class="ci-top">
              <span class="ci-nm">{{ c.user.name }}</span>
              <span v-if="c.user.by_author" class="ci-role">作者</span>
              <span class="ci-st">{{ STATUS_LABEL[c.status] }}</span>
              <span v-if="c.flagged" class="ci-flag"><Icon name="star" :size="10" />命中</span>
              <span class="sp"></span>
              <span class="ci-time">{{ fmt(c.created_at) }}</span>
            </div>
            <p class="ci-txt">{{ c.deleted ? '（已删除）' : c.content }}</p>
            <div class="ci-meta">
              <span class="ci-art"><Icon name="doc" :size="11" />{{ c.post_title || '（文章已删除）' }}</span>
              <span v-if="c.flag_words?.length" class="ci-words">命中词：{{ c.flag_words.join('、') }}</span>
              <span v-if="c.review_note" class="ci-note">原因：{{ c.review_note }}</span>
            </div>
          </div>
          <div class="ci-ops">
            <button v-for="a in (ACTIONS[c.status] || [])" :key="a.a" class="cm-op" :class="{ danger: a.danger }"
              :disabled="busy" @click="requestAction([c.id], a.a)">{{ a.t }}</button>
          </div>
        </li>
      </ul>

      <div v-if="items.length" class="cm-foot">
        <label class="cm-ck-all"><input type="checkbox" :checked="allSelected" @change="toggleAll" />全选</label>
        <span class="set-hint">共 {{ total }} 条</span>
        <span class="sp"></span>
        <button class="btn btn-ghost" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span class="cm-pg">{{ page }} / {{ pages }}</span>
        <button class="btn btn-ghost" :disabled="page >= pages" @click="goPage(page + 1)">下一页</button>
      </div>
    </template>

    <!-- 拒绝 / 下架原因 -->
    <Teleport to="body">
      <div v-if="noteOpen" class="cm-mask" @click.self="noteOpen = false">
        <div class="cm-modal" role="dialog" aria-modal="true">
          <b>{{ noteAction === 'reject' ? '拒绝评论' : '下架评论' }}</b>
          <p class="set-hint">可填写原因，作者与评论本人可见（留空则不展示）。</p>
          <textarea v-model="noteText" rows="3" maxlength="200" placeholder="原因（可选，≤200 字）"></textarea>
          <div class="cm-modal-ops">
            <button class="btn btn-ghost" :disabled="busy" @click="noteOpen = false">取消</button>
            <button class="btn btn-primary" :disabled="busy" @click="confirmNote">{{ busy ? '处理中…' : '确认' }}</button>
          </div>
        </div>
      </div>
    </Teleport>

    <ConfirmDialog v-if="cnf" :title="cnf.title" :message="cnf.ids.length > 1 ? '批量删除为软删除，可在回收站追溯。' : '删除为软删除，可在回收站追溯。'"
      danger confirm-text="删除" :busy="busy"
      @confirm="isWords ? doDeleteWord() : doDelete()" @cancel="cnf = null" />
  </div>
</template>

<style scoped>
.cm-tabs{display:flex;gap:3px;margin-bottom:14px;padding:4px;border-radius:13px;background:rgba(30,32,50,.05);border:1px solid rgba(30,32,50,.06);flex-wrap:wrap}
.cm-tab{display:inline-flex;align-items:center;gap:6px;padding:8px 13px;border-radius:10px;font-size:12.5px;font-weight:700;color:var(--ink-2);background:transparent;border:1px solid transparent;cursor:pointer;transition:all var(--dur-fast)}
.cm-tab:hover{color:var(--ink);background:rgba(30,32,50,.05)}
.cm-tab.active{background:var(--surface-3);color:var(--brand);border-color:color-mix(in srgb,var(--brand) 16%,transparent);box-shadow:0 3px 10px -3px rgba(31,35,60,.25)}
.cm-tab em{font-style:normal;font-size:10px;font-weight:800;padding:1px 6px;border-radius:99px;background:rgba(30,32,50,.1);color:var(--ink-3)}
.cm-tab em.hot{background:rgba(255,55,95,.16);color:#e33555}
.cm-bar,.cm-add{display:flex;align-items:center;gap:8px;margin-bottom:12px;flex-wrap:wrap}
.cm-in,.cm-sel{border:1px solid rgba(30,32,50,.13);border-radius:9px;padding:8px 11px;font-size:12.5px;outline:none;background:var(--surface-3);color:var(--ink);transition:border-color var(--dur-fast)}
.cm-in{min-width:150px;flex:1}
.cm-in:focus,.cm-sel:focus{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.cm-chip{display:inline-flex;align-items:center;gap:5px;padding:8px 12px;border-radius:9px;font-size:12px;font-weight:700;color:var(--ink-2);background:var(--surface-3);border:1px solid rgba(30,32,50,.13);cursor:pointer;transition:all var(--dur-fast)}
.cm-chip.on{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 35%,transparent);background:color-mix(in srgb,var(--brand) 8%,transparent)}
.sp{flex:1}
.cm-sel-info{font-size:12px;font-weight:700;color:var(--brand)}
.cm-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.cm-item{display:flex;gap:10px;align-items:flex-start;padding:11px 12px;border:1px solid var(--line);border-radius:12px;background:var(--surface-3)}
.cm-item.flagged{border-color:rgba(255,159,10,.4);background:rgba(255,159,10,.05)}
.cm-ck,.cm-ck-all{display:inline-flex;align-items:center;cursor:pointer;flex-shrink:0;padding-top:2px}
.cm-ck input,.cm-ck-all input{width:15px;height:15px;accent-color:var(--brand);cursor:pointer}
.cm-ck-all{gap:6px;font-size:12px;color:var(--ink-2);padding-top:0}
.ci-bd{flex:1;min-width:0}
.ci-top{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.ci-nm{font-size:12.5px;font-weight:800;color:var(--ink)}
.ci-role{font-size:10px;font-weight:700;color:#7a5b00;background:color-mix(in srgb,var(--amber,#FFB340) 26%,transparent);padding:1px 7px;border-radius:99px}
.ci-st{font-size:10px;font-weight:700;color:var(--ink-3);background:rgba(30,32,50,.07);padding:1px 8px;border-radius:99px}
.ci-flag{display:inline-flex;align-items:center;gap:3px;font-size:10px;font-weight:700;color:#c86f00;background:rgba(255,159,10,.16);padding:1px 8px;border-radius:99px}
.ci-time{font-size:11px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.ci-txt{font-size:12.5px;line-height:1.65;color:var(--ink);margin:5px 0 0;white-space:pre-wrap;word-break:break-word}
.ci-meta{display:flex;gap:12px;flex-wrap:wrap;margin-top:6px}
.ci-art{display:inline-flex;align-items:center;gap:4px;font-size:11px;color:var(--ink-3)}
.ci-words{font-size:11px;color:#c86f00}
.ci-note{font-size:11px;color:var(--ink-3)}
.ci-ops{display:flex;flex-direction:column;gap:6px;flex-shrink:0}
.cm-op{border:0;background:transparent;color:var(--ink-3);font-size:11.5px;font-weight:600;cursor:pointer;padding:2px 0;transition:color var(--dur-fast);white-space:nowrap}
.cm-op:hover{color:var(--brand)}
.cm-op.danger:hover{color:#FF375F}
.cm-op:disabled{opacity:.5;cursor:default}
.cm-foot{display:flex;align-items:center;gap:12px;margin-top:14px}
.cm-pg{font-size:12px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.cm-word{display:flex;align-items:center;gap:10px;padding:9px 12px;border:1px solid var(--line);border-radius:11px;background:var(--surface-3)}
.cw-word{font-size:12.5px;font-weight:700;color:var(--ink);min-width:90px}
.cw-act{font-size:10.5px;font-weight:700;padding:2px 8px;border-radius:99px}
.cw-act.flag{color:#c86f00;background:rgba(255,159,10,.16)}
.cw-act.block{color:#e33555;background:rgba(255,55,95,.13)}
.cw-note{font-size:11.5px;color:var(--ink-3);flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.btn-danger-ghost{background:rgba(255,55,95,.1);border-color:rgba(255,55,95,.3);color:#e33555}
.btn-danger-ghost:hover{background:rgba(255,55,95,.16)}
.cm-mask{position:fixed;inset:0;z-index:520;display:grid;place-items:center;background:rgba(10,12,22,.4);backdrop-filter:blur(5px)}
.cm-modal{width:min(380px,92vw);background:var(--surface-4);border:1px solid var(--line);border-radius:14px;box-shadow:0 22px 56px -16px rgba(0,0,0,.45);padding:18px;display:flex;flex-direction:column;gap:10px}
.cm-modal b{font-size:13.5px;font-weight:800;color:var(--ink)}
.cm-modal textarea{border:1px solid rgba(30,32,50,.13);border-radius:9px;padding:9px 11px;font-size:12.5px;outline:none;background:var(--surface-3);color:var(--ink);resize:vertical;font-family:inherit}
.cm-modal textarea:focus{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.cm-modal-ops{display:flex;justify-content:flex-end;gap:8px}
</style>