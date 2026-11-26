<script setup lang="ts">
// 「我的评论」浮层（登录用户）：查看自己评论的审核状态与说明，撤回/编辑待审评论。
// 设计依据 §8.4——解决「发了没反应」的困惑；渲染纯文本插值，不走 v-html。
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { interactionsApi, type CommentItem } from '@/api/interactions'
import { useUiStore } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import { ApiError } from '@/api/client'
import Icon from '@/components/Ui/Icon'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'

const ui = useUiStore()
const blog = useBlogStore()

const items = ref<CommentItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const err = ref('')

const editId = ref('')
const editDraft = ref('')
const cnf = ref<CommentItem | null>(null)
const busy = ref(false)

const STATUS: Record<string, { t: string; c: string }> = {
  pending: { t: '待审核', c: 'st-pending' },
  published: { t: '已发布', c: 'st-published' },
  rejected: { t: '未通过', c: 'st-rejected' },
  hidden: { t: '已下架', c: 'st-hidden' },
  deleted: { t: '已撤回', c: 'st-deleted' },
}
const MAX_LEN = 500

function msgOf(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return '网络异常，请稍后再试'
}
function fmt(s: string): string {
  const d = new Date(s)
  if (isNaN(d.getTime())) return s
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

async function load() {
  loading.value = true
  err.value = ''
  try {
    const r = await interactionsApi.mine({ page: page.value, page_size: pageSize })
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
function goPage(p: number) {
  const n = Math.max(1, Math.ceil(total.value / pageSize))
  if (p < 1 || p > n || p === page.value) return
  page.value = p
  load()
}
function openPost(c: CommentItem) {
  ui.closeMyComments()
  ui.goMode('blog')
  ui.blogView = 'home'
  void blog.openPost(c.post_id)
}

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
function canWithdraw(c: CommentItem) { return c.status === 'pending' || c.status === 'published' }
async function doWithdraw() {
  if (!cnf.value) return
  busy.value = true
  try {
    await interactionsApi.remove(cnf.value.id)
    cnf.value = null
    await load()
    ui.toast('已撤回')
  } catch (e) {
    ui.toast(msgOf(e))
  } finally {
    busy.value = false
  }
}

function onKey(e: KeyboardEvent) { if (e.key === 'Escape') ui.closeMyComments() }
watch(() => ui.myCommentsOpen, (open) => {
  if (open) { page.value = 1; load(); window.addEventListener('keydown', onKey) }
  else window.removeEventListener('keydown', onKey)
})
onMounted(() => { if (ui.myCommentsOpen) load() })
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <div v-if="ui.myCommentsOpen" class="mc-mask" @click.self="ui.closeMyComments()">
      <div class="mc-card" role="dialog" aria-modal="true" aria-label="我的评论">
        <div class="mc-head">
          <b>我的评论</b>
          <span class="mc-sub">共 {{ total }} 条 · 待审与未通过的评论仅你可见</span>
          <button class="icon-btn" title="关闭" @click="ui.closeMyComments()"><Icon name="close" :size="15" /></button>
        </div>

        <div class="mc-body">
          <div v-if="loading" class="mc-empty"><div class="spin"></div></div>
          <div v-else-if="err" class="mc-empty">
            <span>加载失败：{{ err }}</span>
            <button class="btn btn-ghost" @click="load">重试</button>
          </div>
          <div v-else-if="items.length === 0" class="mc-empty">
            <Icon name="chat" :size="26" />
            <span>还没有发表过评论</span>
          </div>
          <ul v-else class="mc-list">
            <li v-for="c in items" :key="c.id" class="mc-item">
              <div class="mi-top">
                <span class="mi-st" :class="STATUS[c.status]?.c">{{ STATUS[c.status]?.t || c.status }}</span>
                <button class="mi-title" :title="c.post_title" @click="openPost(c)">
                  <Icon name="doc" :size="12" />{{ c.post_title || '（文章已删除）' }}
                </button>
                <span class="mi-time">{{ fmt(c.created_at) }}<template v-if="c.edited_at"> · 已编辑</template></span>
              </div>

              <div v-if="editId === c.id" class="mi-edit">
                <textarea v-model="editDraft" :maxlength="MAX_LEN" rows="3"></textarea>
                <div class="mi-ops">
                  <button class="btn btn-ghost" @click="cancelEdit">取消</button>
                  <button class="btn btn-primary" :disabled="!editDraft.trim()" @click="saveEdit(c)">保存</button>
                </div>
              </div>
              <p v-else class="mi-txt">{{ c.deleted ? '该评论已撤回' : c.content }}</p>

              <div v-if="c.review_note" class="mi-note">审核说明：{{ c.review_note }}</div>
              <div v-if="c.flagged && c.flag_words?.length" class="mi-flag">命中词：{{ c.flag_words.join('、') }}</div>

              <div class="mi-ops">
                <button v-if="c.status === 'pending'" class="mi-op" @click="startEdit(c)">编辑</button>
                <button v-if="canWithdraw(c)" class="mi-op danger" @click="cnf = c">撤回</button>
                <button v-if="c.status !== 'deleted'" class="mi-op" @click="openPost(c)">查看文章</button>
              </div>
            </li>
          </ul>
        </div>

        <div v-if="total > pageSize" class="mc-foot">
          <button class="btn btn-ghost" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
          <span class="mc-pg">{{ page }} / {{ Math.max(1, Math.ceil(total / pageSize)) }}</span>
          <button class="btn btn-ghost" :disabled="page >= Math.ceil(total / pageSize)" @click="goPage(page + 1)">下一页</button>
        </div>
      </div>
    </div>
  </Teleport>

  <ConfirmDialog v-if="cnf" title="撤回评论"
    message="撤回后该评论不再展示且不可恢复；如需保留请选择编辑。" danger
    confirm-text="撤回" :busy="busy" @confirm="doWithdraw" @cancel="cnf = null" />
</template>

<style scoped>
.mc-mask{position:fixed;inset:0;z-index:480;display:grid;place-items:center;padding:20px;background:rgba(10,12,22,.4);backdrop-filter:blur(5px);animation:mcFade var(--dur-mid) var(--ease-out) both}
@keyframes mcFade{from{opacity:0}to{opacity:1}}
.mc-card{width:min(620px,94vw);max-height:min(680px,88vh);display:flex;flex-direction:column;background:var(--surface-4);border:1px solid var(--line);border-radius:16px;box-shadow:0 22px 56px -16px rgba(0,0,0,.45);overflow:hidden;animation:mcPop var(--dur-mid) var(--ease-out) both}
@keyframes mcPop{from{opacity:0;transform:translateY(14px) scale(.98)}to{opacity:1;transform:none}}
.mc-head{display:flex;align-items:baseline;gap:10px;padding:14px 14px 12px 20px;border-bottom:1px solid var(--line);flex-shrink:0}
.mc-head b{font-size:14px;font-weight:800;color:var(--ink)}
.mc-sub{flex:1;font-size:11.5px;color:var(--ink-3)}
.mc-body{flex:1;min-height:0;overflow:auto;padding:8px 12px 12px}
.mc-empty{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:56px 0;color:var(--ink-3);font-size:13px}
.mc-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.mc-item{padding:12px 12px 10px;border:1px solid var(--line);border-radius:12px;background:var(--surface-3)}
.mi-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.mi-st{font-size:10.5px;font-weight:700;padding:2px 8px;border-radius:99px;flex-shrink:0}
.st-pending{color:#8a6d00;background:rgba(255,179,64,.22)}
.st-published{color:#0a7a3a;background:rgba(48,209,88,.16)}
.st-rejected{color:#b3261e;background:rgba(255,55,95,.14)}
.st-hidden,.st-deleted{color:var(--ink-2);background:rgba(30,32,50,.08)}
.mi-title{display:inline-flex;align-items:center;gap:5px;max-width:52%;border:0;background:transparent;color:var(--brand);font-size:12.5px;font-weight:700;cursor:pointer;padding:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mi-title:hover{text-decoration:underline}
.mi-time{font-size:11px;color:var(--ink-3);margin-left:auto;flex-shrink:0}
.mi-txt{font-size:13px;line-height:1.7;color:var(--ink);margin:7px 0 0;white-space:pre-wrap;word-break:break-word}
.mi-edit{margin-top:8px}
.mi-edit textarea{width:100%;border:1px solid var(--line);border-radius:10px;background:var(--surface-3);color:var(--ink);font-size:13px;line-height:1.7;font-family:inherit;padding:8px 10px;outline:none;resize:vertical}
.mi-note,.mi-flag{font-size:11.5px;color:var(--ink-3);margin-top:6px;padding:5px 9px;border-radius:8px;background:rgba(30,32,50,.04)}
.mi-flag{color:#8a6d00;background:rgba(255,179,64,.14)}
.mi-ops{display:flex;gap:14px;margin-top:8px}
.mi-op{border:0;background:transparent;color:var(--ink-3);font-size:11.5px;font-weight:600;cursor:pointer;padding:0;transition:color var(--dur-fast)}
.mi-op:hover{color:var(--brand)}
.mi-op.danger:hover{color:#FF375F}
.mc-foot{display:flex;align-items:center;justify-content:center;gap:14px;padding:10px;border-top:1px solid var(--line);flex-shrink:0}
.mc-pg{font-size:12px;color:var(--ink-3);font-variant-numeric:tabular-nums}
</style>