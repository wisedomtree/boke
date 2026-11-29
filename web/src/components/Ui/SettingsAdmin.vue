<script setup lang="ts">
// 数据后台：白名单业务表的通用增删改查（元数据驱动）+ 写审计查看。
// 表/列结构完全由后端注册表下发，本组件只按列类型渲染控件与做值转换。
import { computed, onMounted, ref } from 'vue'
import { adminApi, type AdminAuditLog, type AdminColumn, type AdminRow, type AdminTable } from '@/api/admin'
import { ApiError } from '@/api/client'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import ConfirmDialog from '@/components/Ui/ConfirmDialog.vue'

const ui = useUiStore()

const loading = ref(true)
const tables = ref<AdminTable[]>([])
const current = ref<AdminTable | null>(null)

const rows = ref<AdminRow[]>([])
const total = ref(0)
const limit = ref(20)
const offset = ref(0)
const q = ref('')
const listLoading = ref(false)

// ---- 编辑弹层 ----
const editorOpen = ref(false)
const editingRow = ref<AdminRow | null>(null)   // null = 新增
// 表单值统一为 string | boolean：text/int/json 用字符串承载，bool 用布尔（v-model 类型安全）
const form = ref<Record<string, string | boolean>>({})
const saving = ref(false)

// ---- 删除确认 ----
const confirmOpen = ref(false)
const pendingDelete = ref<AdminRow | null>(null)
const deleting = ref(false)

// ---- 写审计 ----
const auditOpen = ref(false)
const auditLogs = ref<AdminAuditLog[]>([])

const editing = computed(() => editingRow.value !== null)
// 表格列：排除虚拟列（虚拟列不是真实列，行数据里不存在）
const dataCols = computed(() => current.value?.columns.filter((c) => !c.virtual) ?? [])
// 表单列：仅可编辑列（含虚拟列，如 users 的初始密码）
const formCols = computed(() => current.value?.columns.filter((c) => c.editable) ?? [])

const pageFrom = computed(() => (total.value === 0 ? 0 : offset.value + 1))
const pageTo = computed(() => Math.min(offset.value + rows.value.length, total.value))

const deleteMsg = computed(() => {
  const t = current.value
  const r = pendingDelete.value
  if (!t || !r) return ''
  const pk = String(r[t.pk])
  const extra = t.name === 'documents'
    ? '将同时删除磁盘上的 Markdown 文件，且无法撤销。'
    : '此操作不可撤销。'
  return `确认删除「${t.label}」中 ${t.pk} = ${pk} 的记录？${extra}`
})

// ---- 加载 ----
async function loadTables() {
  const r = await adminApi.listTables()
  tables.value = r.tables
}

async function loadRows() {
  if (!current.value) return
  listLoading.value = true
  try {
    const r = await adminApi.listRows(current.value.name, { limit: limit.value, offset: offset.value, q: q.value })
    rows.value = r.rows
    total.value = r.total
  } catch (e) {
    ui.toast(errMsg(e))
  } finally {
    listLoading.value = false
  }
}

async function selectTable(t: AdminTable) {
  if (current.value?.name === t.name) return
  current.value = t
  rows.value = []
  total.value = 0
  offset.value = 0
  q.value = ''
  auditOpen.value = false
  auditLogs.value = []
  await loadRows()
}

onMounted(async () => {
  try {
    await loadTables()
    if (tables.value.length) await selectTable(tables.value[0])
  } catch (e) {
    ui.toast(errMsg(e))
  } finally {
    loading.value = false
  }
})

function errMsg(e: unknown) {
  return e instanceof ApiError ? e.message : '请求失败'
}

// ---- 搜索 / 翻页 ----
function applySearch() {
  offset.value = 0
  loadRows()
}
function clearSearch() {
  q.value = ''
  applySearch()
}
function prevPage() {
  offset.value = Math.max(0, offset.value - limit.value)
  loadRows()
}
function nextPage() {
  offset.value += limit.value
  loadRows()
}

// ---- 展示转换 ----
// 长文本列用 textarea 呈现（按列名启发式判断，避免把简介/歌词塞进单行输入框）
const LONG_TEXT = new Set(['lrc_text', 'bio', 'query', 'error', 'note', 'body', 'content', 'summary', 'changes'])
function isLong(c: AdminColumn) {
  return c.type === 'text' && LONG_TEXT.has(c.name)
}

// 表单值与 input 元素互转：表单值可能是布尔（bool 列），直接 v-model 会破坏 input 的字符串契约
function str(v: unknown) {
  return v === null || v === undefined ? '' : String(v)
}
function onText(e: Event) {
  return (e.target as HTMLInputElement | HTMLTextAreaElement).value
}

function cellText(c: AdminColumn, row: AdminRow): string {
  const v = row[c.name]
  if (v === null || v === undefined || v === '') return '—'
  if (c.type === 'bool') return v ? '是' : '否'
  if (c.type === 'json') return typeof v === 'string' ? v : JSON.stringify(v)
  return String(v)
}

// ---- 表单值 ↔ 提交值 ----
function toPayload(c: AdminColumn, raw: unknown): unknown {
  if (c.type === 'bool') return !!raw
  const s = String(raw ?? '').trim()
  if (c.type === 'int') {
    if (s === '') return null
    const n = Number(s)
    if (!Number.isFinite(n)) throw new Error(`${c.label} 必须是整数`)
    return Math.trunc(n)
  }
  if (c.type === 'json') {
    if (s === '') return null
    try {
      return JSON.parse(s)
    } catch {
      throw new Error(`${c.label} 不是合法的 JSON`)
    }
  }
  return String(raw ?? '')
}

// 原始值归一化，用于「只提交真正改动的字段」（更新走部分更新）
function normalize(c: AdminColumn, v: unknown): unknown {
  if (c.type === 'bool') return !!v
  if (v === null || v === undefined) return c.type === 'text' ? '' : null
  if (c.type === 'int') {
    const n = Number(v)
    return Number.isFinite(n) ? Math.trunc(n) : null
  }
  if (c.type === 'json') {
    if (typeof v === 'string') {
      try {
        return JSON.parse(v)
      } catch {
        return v
      }
    }
    return v
  }
  return String(v)
}

function openNew() {
  editingRow.value = null
  const f: Record<string, string | boolean> = {}
  for (const c of formCols.value) f[c.name] = c.type === 'bool' ? false : ''
  form.value = f
  editorOpen.value = true
}

function openEdit(row: AdminRow) {
  editingRow.value = { ...row }
  const f: Record<string, string | boolean> = {}
  for (const c of formCols.value) {
    const v = row[c.name]
    if (c.type === 'bool') f[c.name] = !!v
    else if (c.type === 'json') f[c.name] = v === null || v === undefined ? '' : (typeof v === 'string' ? v : JSON.stringify(v, null, 2))
    else f[c.name] = v === null || v === undefined ? '' : String(v)
  }
  form.value = f
  editorOpen.value = true
}

function closeEditor() {
  if (saving.value) return
  editorOpen.value = false
  editingRow.value = null
  form.value = {}
}

async function save() {
  const t = current.value
  if (!t) return
  const payload: AdminRow = {}
  for (const c of formCols.value) {
    const raw = form.value[c.name]
    if (c.virtual) {
      // 虚拟列（初始密码）：留空表示不改；新增时留空由后端给出必填提示
      const s = String(raw ?? '').trim()
      if (s) payload[c.name] = s
      continue
    }
    let next: unknown
    try {
      next = toPayload(c, raw)
    } catch (e) {
      ui.toast((e as Error).message)
      return
    }
    if (editing.value) {
      if (JSON.stringify(next) !== JSON.stringify(normalize(c, editingRow.value?.[c.name]))) payload[c.name] = next
    } else if (c.type === 'bool' || (next !== null && next !== '')) {
      payload[c.name] = next
    }
  }
  if (editing.value && Object.keys(payload).length === 0) {
    ui.toast('没有需要保存的改动')
    return
  }

  saving.value = true
  const wasEditing = editing.value
  try {
    if (wasEditing) {
      const pk = String(editingRow.value?.[t.pk])
      await adminApi.updateRow(t.name, pk, payload)
    } else {
      await adminApi.createRow(t.name, payload)
    }
    editorOpen.value = false
    editingRow.value = null
    form.value = {}
    ui.toast(wasEditing ? '已保存' : '已新增')
    await Promise.all([loadRows(), loadTables()])
    if (auditOpen.value) loadAudit()
  } catch (e) {
    ui.toast(errMsg(e))
  } finally {
    saving.value = false
  }
}

// ---- 删除 ----
function askDelete(row: AdminRow) {
  pendingDelete.value = row
  confirmOpen.value = true
}

async function doDelete() {
  const t = current.value
  const r = pendingDelete.value
  if (!t || !r) return
  deleting.value = true
  try {
    const res = await adminApi.deleteRow(t.name, String(r[t.pk]))
    confirmOpen.value = false
    pendingDelete.value = null
    ui.toast(res.file_removed ? '已删除记录与磁盘 Markdown 文件' : '已删除')
    await Promise.all([loadRows(), loadTables()])
    if (auditOpen.value) loadAudit()
  } catch (e) {
    ui.toast(errMsg(e))
  } finally {
    deleting.value = false
  }
}

// ---- 写审计 ----
async function toggleAudit() {
  auditOpen.value = !auditOpen.value
  if (auditOpen.value) await loadAudit()
}

async function loadAudit() {
  if (!current.value) return
  try {
    auditLogs.value = (await adminApi.listAudit({ limit: 30, table: current.value.name })).logs
  } catch (e) {
    ui.toast(errMsg(e))
  }
}

function actionLabel(a: AdminAuditLog['action']) {
  return a === 'insert' ? '新增' : a === 'update' ? '修改' : '删除'
}

function summary(log: AdminAuditLog): string {
  const c = log.changes
  if (!c) return '—'
  const keys = Object.keys(c)
  if (log.action === 'update') {
    return keys.map((k) => `${k}: ${fmt((c[k] as { old?: unknown })?.old)} → ${fmt((c[k] as { new?: unknown })?.new)}`).join('；')
  }
  return keys.slice(0, 6).join('、') + (keys.length > 6 ? ` 等 ${keys.length} 项` : '')
}

function fmt(v: unknown): string {
  if (v === null || v === undefined) return '空'
  if (typeof v === 'object') return JSON.stringify(v)
  const s = String(v)
  return s.length > 40 ? s.slice(0, 40) + '…' : s
}
</script>

<template>
  <div>
    <div class="sp-title">数据后台</div>
    <div class="sp-desc">对白名单业务表直接增删改查；每次写入都会留下审计记录（谁、何时、改了哪一行哪些字段）。仅作者可用。</div>

    <div v-if="loading" class="set-hint">加载中…</div>
    <div v-else-if="!tables.length" class="set-hint">暂无可管理的表。</div>
    <div v-else class="ad-wrap">
      <!-- 左：表清单 -->
      <aside class="ad-tables">
        <button v-for="t in tables" :key="t.name" class="ad-tab" :class="{ active: current?.name === t.name }"
          @click="selectTable(t)">
          <span class="ad-tab-t">{{ t.label }}</span>
          <span class="ad-tab-c">{{ t.count }}</span>
        </button>
      </aside>

      <!-- 右：数据区 -->
      <section v-if="current" class="ad-main">
        <div class="ad-head">
          <div class="ad-head-l">
            <b class="ad-title">{{ current.label }}</b>
            <code class="ad-tname">{{ current.name }}</code>
            <span v-if="current.derived" class="ad-badge warn">派生索引</span>
            <span v-if="!current.writable" class="ad-badge">只读</span>
          </div>
          <div class="ad-head-r">
            <div class="ad-search">
              <Icon name="search" :size="14" />
              <input v-model="q" placeholder="搜索…" @keyup.enter="applySearch" />
              <button v-if="q" class="ad-x" title="清空" @click="clearSearch"><Icon name="close" :size="12" /></button>
            </div>
            <button class="btn btn-ghost" title="刷新" :disabled="listLoading" @click="loadRows"><Icon name="repeat" :size="14" /></button>
            <button v-if="current.writable" class="btn btn-primary" @click="openNew"><Icon name="plus" :size="14" />新增</button>
          </div>
        </div>

        <div v-if="current.note" class="ad-note">{{ current.note }}</div>

        <div class="ad-tablewrap">
          <table class="ad-table">
            <thead>
              <tr>
                <th v-for="c in dataCols" :key="c.name">{{ c.label }}</th>
                <th class="ad-ops-col">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in rows" :key="i">
                <td v-for="c in dataCols" :key="c.name" :title="cellText(c, row)">{{ cellText(c, row) }}</td>
                <td class="ad-ops-col">
                  <template v-if="current.writable">
                    <button class="icon-btn" title="编辑" @click="openEdit(row)"><Icon name="pencil" :size="14" /></button>
                    <button class="icon-btn danger" title="删除" @click="askDelete(row)"><Icon name="close" :size="14" /></button>
                  </template>
                  <span v-else class="set-hint">—</span>
                </td>
              </tr>
              <tr v-if="!rows.length && !listLoading">
                <td :colspan="dataCols.length + 1" class="ad-empty">暂无数据</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="ad-pager">
          <span class="set-hint">共 {{ total }} 行 · 当前 {{ pageFrom }}–{{ pageTo }}</span>
          <span class="sp"></span>
          <button class="btn btn-ghost" :disabled="offset === 0 || listLoading" @click="prevPage">上一页</button>
          <button class="btn btn-ghost" :disabled="offset + limit >= total || listLoading" @click="nextPage">下一页</button>
        </div>

        <button class="spb-t spb-toggle" @click="toggleAudit">
          <Icon name="clock" :size="14" />写审计（最近 30 条）{{ auditOpen ? '▾' : '▸' }}
        </button>
        <div v-if="auditOpen" class="ad-audit">
          <div v-for="log in auditLogs" :key="log.id" class="ad-audit-row">
            <span class="ad-audit-ts">{{ log.ts }}</span>
            <span class="ad-audit-op">{{ log.username || log.operator }}</span>
            <span class="ad-badge" :class="log.action">{{ actionLabel(log.action) }}</span>
            <span class="ad-audit-pk">{{ log.pk }}</span>
            <span class="ad-audit-sum" :title="summary(log)">{{ summary(log) }}</span>
          </div>
          <div v-if="!auditLogs.length" class="set-hint">暂无审计记录。</div>
        </div>
      </section>
    </div>

    <!-- 新增 / 编辑 -->
    <div v-if="editorOpen" class="ad-mask" @click.self="closeEditor">
      <div class="ad-card" role="dialog" aria-modal="true">
        <div class="ad-card-head">
          <b>{{ editing ? '编辑' : '新增' }} · {{ current?.label }}</b>
          <button class="icon-btn" title="关闭" :disabled="saving" @click="closeEditor"><Icon name="close" :size="14" /></button>
        </div>
        <div class="ad-card-body">
          <label v-for="c in formCols" :key="c.name" class="ad-field">
            <span class="ad-fl">{{ c.label }}<em v-if="c.required">*</em></span>
            <button v-if="c.type === 'bool'" class="switch" :class="{ on: !!form[c.name] }" type="button"
              @click="form[c.name] = !form[c.name]"><i></i></button>
            <textarea v-else-if="c.type === 'json'" :value="str(form[c.name])" class="inf-input mono" rows="4"
              :placeholder="c.virtual ? '留空表示不修改' : 'JSON，留空则为空'"
              @input="form[c.name] = onText($event)"></textarea>
            <input v-else-if="c.type === 'int'" :value="str(form[c.name])" class="inf-input" type="number"
              :placeholder="c.required ? '必填' : '留空则为空'" @input="form[c.name] = onText($event)" />
            <textarea v-else-if="isLong(c)" :value="str(form[c.name])" class="inf-input" rows="3"
              :placeholder="c.required ? '必填' : c.virtual ? '留空表示不修改' : '留空则为空'"
              @input="form[c.name] = onText($event)"></textarea>
            <input v-else :value="str(form[c.name])" class="inf-input" :type="c.virtual ? 'password' : 'text'"
              :placeholder="c.required ? '必填' : c.virtual ? '留空表示不修改' : '留空则为空'"
              @input="form[c.name] = onText($event)" />
          </label>
          <div v-if="current?.derived" class="set-hint">该表为派生索引，此处改动会在下次重建后被覆盖。</div>
        </div>
        <div class="ad-card-ops">
          <button class="btn btn-ghost" :disabled="saving" @click="closeEditor">取消</button>
          <button class="btn btn-primary" :disabled="saving" @click="save">
            <Icon name="check" :size="14" />{{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>

    <ConfirmDialog v-if="confirmOpen" title="删除确认" :message="deleteMsg" confirm-text="删除"
      danger :busy="deleting" @confirm="doDelete" @cancel="confirmOpen = false; pendingDelete = null" />
  </div>
</template>

<style scoped>
.ad-wrap{display:flex;gap:16px;align-items:flex-start}
.ad-tables{width:150px;flex-shrink:0;display:flex;flex-direction:column;gap:3px;position:sticky;top:0}
.ad-tab{display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:9px;border:1px solid transparent;
  background:transparent;color:var(--ink-2);font-size:13px;font-weight:600;cursor:pointer;text-align:left;transition:all var(--dur-fast)}
.ad-tab:hover{background:rgba(30,32,50,.05);color:var(--ink)}
.ad-tab.active{background:var(--surface-3);color:var(--brand);border-color:color-mix(in srgb,var(--brand) 18%,transparent);box-shadow:0 3px 10px -3px rgba(31,35,60,.22)}
.ad-tab-t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ad-tab-c{font-size:11px;font-weight:700;color:var(--ink-3);font-variant-numeric:tabular-nums}
.ad-tab.active .ad-tab-c{color:var(--brand)}

.ad-main{flex:1;min-width:0}
.ad-head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:10px}
.ad-head-l{display:flex;align-items:center;gap:8px;min-width:0}
.ad-head-r{display:flex;align-items:center;gap:8px}
.ad-title{font-size:var(--fs);font-weight:800;color:var(--ink)}
.ad-tname{font-size:11.5px;color:var(--ink-3);font-family:ui-monospace,Consolas,monospace;
  background:rgba(30,32,50,.05);padding:2px 6px;border-radius:6px}
.ad-badge{font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px;background:rgba(30,32,50,.07);color:var(--ink-2)}
.ad-badge.warn{background:rgba(255,159,10,.16);color:#b26a00}
.ad-badge.insert{background:rgba(48,209,88,.16);color:#1d8a3c}
.ad-badge.update{background:rgba(10,132,255,.14);color:#0a63bf}
.ad-badge.delete{background:rgba(255,55,95,.14);color:#c31f43}

.ad-search{display:flex;align-items:center;gap:6px;padding:0 9px;height:32px;border-radius:9px;
  border:1px solid var(--line);background:var(--surface-3);color:var(--ink-3)}
.ad-search input{border:none;outline:none;background:transparent;font-size:13px;color:var(--ink);width:130px}
.ad-x{display:grid;place-items:center;border:none;background:none;color:var(--ink-3);cursor:pointer;padding:0}
.ad-x:hover{color:var(--ink)}

.ad-note{font-size:12px;color:var(--ink-2);line-height:1.6;background:rgba(30,32,50,.04);
  border-left:3px solid color-mix(in srgb,var(--brand) 40%,transparent);border-radius:6px;padding:8px 10px;margin-bottom:10px}

.ad-tablewrap{overflow:auto;border:1px solid var(--line);border-radius:10px;max-height:52vh}
.ad-table{border-collapse:collapse;width:100%;font-size:12.5px}
.ad-table th{position:sticky;top:0;z-index:1;background:var(--surface-3);text-align:left;font-weight:700;color:var(--ink-2);
  padding:9px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
.ad-table td{padding:8px 10px;border-bottom:1px solid rgba(30,32,50,.06);color:var(--ink);
  max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ad-table tr:last-child td{border-bottom:none}
.ad-table tbody tr:hover{background:rgba(30,32,50,.03)}
.ad-ops-col{width:76px;white-space:nowrap}
.icon-btn.danger:hover{background:rgba(255,55,95,.12);color:#c31f43}
.ad-empty{text-align:center;color:var(--ink-3);padding:22px 0 !important}

.ad-pager{display:flex;align-items:center;gap:8px;margin-top:10px}

.ad-audit{margin-top:8px;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.ad-audit-row{display:flex;align-items:center;gap:8px;padding:7px 10px;font-size:12px;border-bottom:1px solid rgba(30,32,50,.06)}
.ad-audit-row:last-child{border-bottom:none}
.ad-audit-ts{color:var(--ink-3);font-variant-numeric:tabular-nums;flex-shrink:0}
.ad-audit-op{color:var(--ink-2);font-weight:600;flex-shrink:0}
.ad-audit-pk{color:var(--ink-3);font-family:ui-monospace,Consolas,monospace;font-size:11px;flex-shrink:0}
.ad-audit-sum{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--ink-2)}

.ad-mask{position:fixed;inset:0;z-index:500;display:grid;place-items:center;background:rgba(10,12,22,.42);backdrop-filter:blur(5px)}
.ad-card{width:min(560px,92vw);max-height:86vh;display:flex;flex-direction:column;background:var(--surface-4);
  border:1px solid var(--line);border-radius:14px;box-shadow:0 22px 56px -16px rgba(0,0,0,.45);padding:4px}
.ad-card-head{display:flex;align-items:center;justify-content:space-between;padding:14px 16px 8px;font-size:13.5px;font-weight:800;color:var(--ink)}
.ad-card-body{padding:4px 16px 10px;overflow-y:auto;display:flex;flex-direction:column;gap:12px}
.ad-card-ops{display:flex;justify-content:flex-end;gap:8px;padding:10px 16px 14px}
.ad-field{display:flex;flex-direction:column;gap:5px}
.ad-fl{font-size:12.5px;font-weight:700;color:var(--ink-2)}
.ad-fl em{color:#ff375f;font-style:normal;margin-left:3px}
.inf-input{width:100%;box-sizing:border-box;padding:8px 10px;border-radius:9px;border:1px solid var(--line);
  background:var(--surface-3);color:var(--ink);font-size:13px;resize:vertical;outline:none}
.inf-input:focus{border-color:var(--brand)}
.inf-input.mono{font-family:ui-monospace,Consolas,monospace;font-size:12px}
</style>
