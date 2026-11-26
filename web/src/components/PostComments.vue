<script setup lang="ts">
// 文章评论区：两层结构（顶层楼 + 回复）、先审后发状态反馈、待审期编辑、本人/作者删除。
// 渲染不使用 v-html——正文走文本插值，其中的 http(s) 链接由受控 linkify 生成 <a>，从根上消除存储型 XSS。
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { interactionsApi, type CommentItem } from '@/api/interactions'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { ApiError } from '@/api/client'
import Icon from '@/components/Ui/Icon'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'

const props = defineProps<{ postId: string }>()
const auth = useAuthStore()
const ui = useUiStore()

const MAX_LEN = 500
const PREVIEW = 3

const items = ref<CommentItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const sort = ref<'new' | 'old'>('new')
const loading = ref(false)
const err = ref('')

const draft = ref('')
const submitting = ref(false)
const replyTo = ref<CommentItem | null>(null)
const replyDraft = ref('')
const replySubmitting = ref(false)

const allReplies = reactive<Record<string, CommentItem[]>>({})
const expanded = reactive<Record<string, boolean>>({})
const editId = ref('')
const editDraft = ref('')
const cnf = ref<{ id: string } | null>(null)
const deleting = ref(false)

const pages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const STATUS_LABEL: Record<string, string> = {
  pending: '待审核', rejected: '未通过', hidden: '已下架', deleted: '已删除',
}

function msgOf(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return '网络异常，请稍后再试'
}
function fmt(s: string): string {
  const d = new Date(s)
  if (isNaN(d.getTime())) return s
  const diff = (Date.now() - d.getTime()) / 1000
  if (diff < 60) return '刚刚'
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)} 天前`
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
type Seg = { t: 'text' | 'link'; v: string }
function segs(text: string | null): Seg[] {
  const out: Seg[] = []
  const re = /https?:\/\/[^\s]+/g
  const s = text || ''
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(s))) {
    if (m.index > last) out.push({ t: 'text', v: s.slice(last, m.index) })
    out.push({ t: 'link', v: m[0] })
    last = m.index + m[0].length
  }
  if (last < s.length) out.push({ t: 'text', v: s.slice(last) })
  return out
}
function canEdit(c: CommentItem) { return c.mine && c.status === 'pending' && !c.deleted }
function canDelete(c: CommentItem) { return !c.deleted && (c.mine || auth.isAuthor) }
function needAuth(): boolean {
  if (auth.loggedIn) return false
  auth.gateOpen = true
  return true
}

async function load() {
  loading.value = true
  err.value = ''
  try {
    const r = await interactionsApi.comments(props.postId, { page: page.value, page_size: pageSize, sort: sort.value })
    items.value = r.items
    total.value = r.total
    for (const k of Object.keys(allReplies)) delete allReplies[k]
    for (const k of Object.keys(expanded)) delete expanded[k]
  } catch (e) {
    err.value = msgOf(e)
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}
function setSort(s: 'new' | 'old') {
  if (sort.value === s) return
  sort.value = s
  page.value = 1
  load()
}
function goPage(p: number) {
  if (p < 1 || p > pages.value || p === page.value) return
  page.value = p
  load()
}
function pageList(): (number | '…')[] {
  const n = pages.value
  const cur = page.value
  if (n <= 1) return []
  const set = new Set<number>([1, n, cur, cur - 1, cur + 1].filter((p) => p >= 1 && p <= n))
  return [...set].sort((a, b) => a - b).reduce<(number | '…')[]>((acc, p, i, arr) => {
    if (i > 0 && p - arr[i - 1] > 1) acc.push('…')
    acc.push(p)
    return acc
  }, [])
}

function insertTop(c: CommentItem) {
  if (sort.value === 'new') items.value = [c, ...items.value]
  else items.value = [...items.value, c]
  total.value += 1
}
async function submitTop() {
  if (needAuth()) return
  const text = draft.value.trim()
  if (!text || submitting.value) return
  submitting.value = true
  try {
    const c = await interactionsApi.create(props.postId, text)
    draft.value = ''
    if (c.status === 'rejected') {
      ui.toast('内容包含被禁止的词汇，未发布')
    } else {
      insertTop(c)
      ui.toast(c.status === 'published' ? '评论已发布' : '已提交，待审核')
    }
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    submitting.value = false
  }
}

function startReply(c: CommentItem) {
  if (needAuth()) return
  replyTo.value = c
  replyDraft.value = ''
}
function cancelReply() {
  replyTo.value = null
  replyDraft.value = ''
}
function bumpReply(root: string, c: CommentItem) {
  const top = items.value.find((i) => i.id === root)
  if (!top) return
  top.reply_count = (top.reply_count || 0) + 1
  if (!expanded[root] && top.replies && top.replies.length < PREVIEW) top.replies.push(c)
}
async function submitReply() {
  const target = replyTo.value
  if (!target || replySubmitting.value) return
  const text = replyDraft.value.trim()
  if (!text) return
  replySubmitting.value = true
  try {
    const c = await interactionsApi.create(props.postId, text, target.id)
    c.reply_to = target.user.name      // create 响应不含 reply_to，按被回复者补上
    if (expanded[target.root_id]) (allReplies[target.root_id] ||= []).push(c)
    bumpReply(target.root_id, c)
    cancelReply()
    if (c.status === 'rejected') ui.toast('内容包含被禁止的词汇，未发布')
    else ui.toast(c.status === 'published' ? '回复已发布' : '已提交，待审核')
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    replySubmitting.value = false
  }
}

async function loadReplies(root: string) {
  try {
    const r = await interactionsApi.replies(root, { page: 1, page_size: 50 })
    allReplies[root] = r.items
    expanded[root] = true
  } catch (e) {
    ui.toast(msgOf(e))
  }
}
function collapse(root: string) { expanded[root] = false }

function startEdit(c: CommentItem) { editId.value = c.id; editDraft.value = c.content || '' }
function cancelEdit() { editId.value = ''; editDraft.value = '' }
async function saveEdit(c: CommentItem) {
  const text = editDraft.value.trim()
  if (!text) return
  try {
    const r = await interactionsApi.edit(c.id, text)
    Object.assign(c, r)
    cancelEdit()
    ui.toast('已保存')
  } catch (e) {
    ui.toast(msgOf(e))
  }
}

function askDelete(c: CommentItem) { cnf.value = { id: c.id } }
async function doDelete() {
  if (!cnf.value) return
  deleting.value = true
  try {
    await interactionsApi.remove(cnf.value.id)
    cnf.value = null
    await load()
    ui.toast('已删除')
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    deleting.value = false
  }
}

onMounted(load)
watch(() => props.postId, () => { page.value = 1; load() })
</script>

<template>
  <section class="cmt">
    <header class="cmt-head">
      <span class="cmt-title"><Icon name="chat" :size="16" />评论<em v-if="total">{{ total }}</em></span>
      <div class="cmt-sort">
        <button :class="{ active: sort === 'new' }" @click="setSort('new')">最新</button>
        <button :class="{ active: sort === 'old' }" @click="setSort('old')">最早</button>
      </div>
    </header>

    <div class="cmt-compose">
      <textarea v-model="draft" :maxlength="MAX_LEN" rows="3"
        placeholder="写下你的想法…（登录后发布，评论经审核后公开）" @keydown.ctrl.enter="submitTop"></textarea>
      <div class="cp-foot">
        <span class="cp-count">{{ draft.length }}/{{ MAX_LEN }}</span>
        <button class="btn btn-primary" :disabled="submitting || !draft.trim()" @click="submitTop">
          <Icon name="send" :size="13" />{{ submitting ? '发布中…' : '发布' }}
        </button>
      </div>
    </div>

    <div v-if="loading" class="cmt-skel">
      <div v-for="i in 3" :key="i" class="sk-row"><span class="sk-av"></span><span class="sk-lines"></span></div>
    </div>

    <div v-else-if="err" class="cmt-empty">
      <div>评论加载失败：{{ err }}</div>
      <button class="btn btn-ghost" @click="load">重试</button>
    </div>

    <div v-else-if="items.length === 0" class="cmt-empty">还没有评论，来说两句</div>

    <ul v-else class="cmt-list">
      <li v-for="c in items" :key="c.id" class="cmt-item">
        <span class="ci-av">{{ (c.user.name || '?')[0] }}</span>
        <div class="ci-bd">
          <div class="ci-top">
            <span class="ci-nm">{{ c.user.name }}</span>
            <span v-if="c.user.by_author" class="ci-role">作者</span>
            <span v-if="c.mine && c.status !== 'published'" class="ci-status" :data-s="c.status">{{ STATUS_LABEL[c.status] }}</span>
            <span class="ci-time">{{ fmt(c.created_at) }}<template v-if="c.edited_at"> · 已编辑</template></span>
          </div>

          <div v-if="c.deleted" class="ci-del">该评论已删除</div>
          <template v-else>
            <div v-if="editId === c.id" class="ci-edit">
              <textarea v-model="editDraft" :maxlength="MAX_LEN" rows="2"></textarea>
              <div class="cp-foot">
                <button class="btn btn-ghost" @click="cancelEdit">取消</button>
                <button class="btn btn-primary" :disabled="!editDraft.trim()" @click="saveEdit(c)">保存</button>
              </div>
            </div>
            <p v-else class="ci-txt">
              <template v-for="(s, i) in segs(c.content)" :key="i"><a v-if="s.t === 'link'" :href="s.v"
                  target="_blank" rel="noopener noreferrer">{{ s.v }}</a><template v-else>{{ s.v }}</template></template>
            </p>
            <div v-if="c.mine && c.review_note" class="ci-note">审核说明：{{ c.review_note }}</div>
          </template>

          <div class="ci-ops">
            <button v-if="!c.deleted" class="ci-op" @click="startReply(c)">回复</button>
            <button v-if="canEdit(c)" class="ci-op" @click="startEdit(c)">编辑</button>
            <button v-if="canDelete(c)" class="ci-op danger" @click="askDelete(c)">删除</button>
          </div>

          <div v-if="replyTo && replyTo.id === c.id" class="ci-replybox">
            <textarea v-model="replyDraft" :maxlength="MAX_LEN" rows="2" :placeholder="`回复 @${c.user.name}`"></textarea>
            <div class="cp-foot">
              <button class="btn btn-ghost" @click="cancelReply">取消</button>
              <button class="btn btn-primary" :disabled="replySubmitting || !replyDraft.trim()" @click="submitReply">
                {{ replySubmitting ? '发送中…' : '回复' }}
              </button>
            </div>
          </div>

          <div v-if="(c.reply_count || 0) > 0" class="ci-replies">
            <div v-for="r in (expanded[c.id] ? (allReplies[c.id] || []) : (c.replies || []))" :key="r.id" class="ci-reply">
              <div class="ci-top">
                <span class="ci-rnm">{{ r.user.name }}</span>
                <span v-if="r.user.by_author" class="ci-role">作者</span>
                <span v-if="r.mine && r.status !== 'published'" class="ci-status" :data-s="r.status">{{ STATUS_LABEL[r.status] }}</span>
                <span v-if="r.reply_to" class="ci-rt">回复 @{{ r.reply_to }}</span>
                <span class="ci-time">{{ fmt(r.created_at) }}</span>
              </div>
              <div v-if="r.deleted" class="ci-del">该评论已删除</div>
              <p v-else class="ci-txt">
                <template v-for="(s, i) in segs(r.content)" :key="i"><a v-if="s.t === 'link'" :href="s.v"
                    target="_blank" rel="noopener noreferrer">{{ s.v }}</a><template v-else>{{ s.v }}</template></template>
              </p>
              <div class="ci-ops">
                <button v-if="!r.deleted" class="ci-op" @click="startReply(r)">回复</button>
                <button v-if="canDelete(r)" class="ci-op danger" @click="askDelete(r)">删除</button>
              </div>
              <div v-if="replyTo && replyTo.id === r.id" class="ci-replybox">
                <textarea v-model="replyDraft" :maxlength="MAX_LEN" rows="2" :placeholder="`回复 @${r.user.name}`"></textarea>
                <div class="cp-foot">
                  <button class="btn btn-ghost" @click="cancelReply">取消</button>
                  <button class="btn btn-primary" :disabled="replySubmitting || !replyDraft.trim()" @click="submitReply">
                    {{ replySubmitting ? '发送中…' : '回复' }}
                  </button>
                </div>
              </div>
            </div>
            <button v-if="!expanded[c.id] && (c.reply_count || 0) > (c.replies?.length || 0)" class="ci-more" @click="loadReplies(c.id)">
              查看全部 {{ c.reply_count }} 条回复
            </button>
            <button v-else-if="expanded[c.id]" class="ci-more" @click="collapse(c.id)">收起回复</button>
          </div>
        </div>
      </li>
    </ul>

    <div v-if="pages > 1" class="pagination">
      <button v-for="(p, i) in pageList()" :key="i" :class="{ active: p === page }"
        @click="typeof p === 'number' && goPage(p)">{{ p === '…' ? '…' : p }}</button>
    </div>

    <ConfirmDialog v-if="cnf" title="删除评论"
      message="删除后不可恢复；若该评论有回复，将保留占位以维持对话上下文。" danger busy-label="删除"
      confirm-text="删除" :busy="deleting" @confirm="doDelete" @cancel="cnf = null" />
  </section>
</template>

<style scoped>
.cmt{margin-top:34px;border-top:1px solid var(--line);padding-top:22px}
.cmt-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}
.cmt-title{display:flex;align-items:center;gap:7px;font-size:15px;font-weight:800;color:var(--ink)}
.cmt-title em{font-style:normal;font-size:12px;font-weight:700;color:var(--ink-3)}
.cmt-sort{display:flex;gap:2px;padding:3px;border-radius:9px;background:rgba(30,32,50,.05)}
.cmt-sort button{border:0;background:transparent;color:var(--ink-3);font-size:12px;font-weight:700;padding:4px 12px;border-radius:7px;cursor:pointer;transition:all var(--dur-fast)}
.cmt-sort button.active{background:var(--surface-3);color:var(--brand);box-shadow:0 2px 8px -3px rgba(31,35,60,.3)}
.cmt-compose{border:1px solid var(--line);border-radius:13px;background:var(--surface-3);padding:10px 12px;margin-bottom:20px}
.cmt-compose textarea,.ci-edit textarea,.ci-replybox textarea{width:100%;border:0;background:transparent;resize:vertical;outline:none;color:var(--ink);font-size:13.5px;line-height:1.7;font-family:inherit;min-height:52px}
.cp-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:6px}
.cp-count{font-size:11px;color:var(--ink-3);font-variant-numeric:tabular-nums}
.cp-foot .btn{display:inline-flex;align-items:center;gap:5px}
.cmt-skel .sk-row{display:flex;gap:10px;padding:12px 0}
.sk-av{width:34px;height:34px;border-radius:50%;background:rgba(30,32,50,.07);flex-shrink:0}
.sk-lines{flex:1;height:34px;border-radius:8px;background:rgba(30,32,50,.05)}
.cmt-empty{text-align:center;color:var(--ink-3);font-size:13px;padding:30px 0;display:flex;flex-direction:column;align-items:center;gap:12px}
.cmt-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:18px}
.cmt-item{display:flex;gap:11px}
.ci-av{width:34px;height:34px;border-radius:50%;flex-shrink:0;display:grid;place-items:center;
  font-size:14px;font-weight:800;color:#fff;background:linear-gradient(135deg,var(--brand-2,#64D2FF),var(--brand))}
.ci-bd{flex:1;min-width:0}
.ci-top{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.ci-nm,.ci-rnm{font-size:13px;font-weight:800;color:var(--ink)}
.ci-role{font-size:10px;font-weight:700;color:#7a5b00;background:color-mix(in srgb,var(--amber,#FFB340) 26%,transparent);padding:1px 7px;border-radius:99px}
.ci-status{font-size:10px;font-weight:700;padding:1px 8px;border-radius:99px}
.ci-status[data-s="pending"]{color:#8a6d00;background:rgba(255,179,64,.22)}
.ci-status[data-s="rejected"]{color:#b3261e;background:rgba(255,55,95,.14)}
.ci-status[data-s="hidden"]{color:var(--ink-2);background:rgba(30,32,50,.08)}
.ci-time{font-size:11px;color:var(--ink-3);margin-left:auto}
.ci-rt{font-size:11px;color:var(--ink-3)}
.ci-txt{font-size:13.5px;line-height:1.75;color:var(--ink);margin:5px 0 0;white-space:pre-wrap;word-break:break-word}
.ci-txt a{color:var(--brand);text-decoration:none}
.ci-txt a:hover{text-decoration:underline}
.ci-note{font-size:11.5px;color:var(--ink-3);margin-top:5px;padding:5px 9px;border-radius:8px;background:rgba(30,32,50,.04)}
.ci-del{font-size:12.5px;color:var(--ink-3);font-style:italic;margin-top:5px}
.ci-ops{display:flex;gap:14px;margin-top:6px}
.ci-op{border:0;background:transparent;color:var(--ink-3);font-size:11.5px;font-weight:600;cursor:pointer;padding:0;transition:color var(--dur-fast)}
.ci-op:hover{color:var(--brand)}
.ci-op.danger:hover{color:#FF375F}
.ci-edit,.ci-replybox{margin-top:8px;border:1px solid var(--line);border-radius:11px;background:var(--surface-3);padding:9px 11px}
.ci-replies{margin-top:10px;padding:10px 12px;border-radius:11px;background:rgba(30,32,50,.03);display:flex;flex-direction:column;gap:12px}
.ci-reply{display:block}
.ci-more{border:0;background:transparent;color:var(--brand);font-size:12px;font-weight:700;cursor:pointer;text-align:left;padding:2px 0}
.pagination{display:flex;gap:5px;justify-content:center;margin-top:22px;flex-wrap:wrap}
.pagination button{min-width:30px;height:30px;border-radius:8px;border:1px solid var(--line);background:var(--surface-3);color:var(--ink-2);font-size:12.5px;font-weight:700;cursor:pointer}
.pagination button.active{background:var(--brand);color:#fff;border-color:var(--brand)}
</style>