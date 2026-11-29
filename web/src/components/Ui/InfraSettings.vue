﻿﻿<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { settingsApi, type InfraSettings } from '@/api/settings'
import { openApi, type OpenApiKeyItem } from '@/api/openApi'
import { kbApi, type TrashItem } from '@/api/kb'
import { downloadExport } from '@/api/workbench'
import { embedApi } from '@/utils/deepseekEmbed'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'

// 滑杆填充比例：让自定义轨道按当前值着色（按 min~max 区间线性计算）
function rangeStyle(v: number, max = 100, min = 0) {
  const p = ((v - min) / (max - min)) * 100
  return { '--p': Math.max(0, Math.min(100, p)).toFixed(1) + '%' } as Record<string, string>
}

const ui = useUiStore()
const saving = ref(false)
const loading = ref(true)
const form = reactive<InfraSettings>({
  vector_backend: 'bruteforce',
  rebuild_on_startup: true,
  rebuild_batch: 200,
  embed_batch_size: 64,
  git_enabled: false,
  git_auto_commit: false,
  git_ignore: '',
  eval_set_path: 'eval/set.json',
  eval_dashboard: true,
  open_api_enabled: false,
  notify_enabled: false,
  notify_webhook: '',
  notify_channel: 'auto',
})

onMounted(async () => {
  try {
    const s = await settingsApi.getKb()
    Object.assign(form, s)
  } catch { /* 后端离线时保留默认值 */ }
  finally { loading.value = false }
  void loadTrash()
  void loadKeys()
})

const vectorBackends: { k: 'bruteforce' | 'sqlite_vec'; t: string; d: string }[] = [
  { k: 'bruteforce', t: '暴力检索', d: '纯 Python 内积，零依赖' },
  { k: 'sqlite_vec', t: 'sqlite-vec', d: 'C 扩展向量索引（M4 预留）' },
]

async function save(silent = false) {
  saving.value = true
  try {
    const { data_root: _dr, ...rest } = form   // data_root 只读展示，不回传
    await settingsApi.putKb({ ...rest })
    if (!silent) ui.toast('基础设施设置已保存')
    return true
  } catch {
    if (!silent) ui.toast('保存失败（后端离线？）')
    return false
  } finally { saving.value = false }
}

// IM 出站推送（ADR-99）：测试前先保存，避免"输入了新地址却测到旧地址"
const notifyChannels: { k: InfraSettings['notify_channel']; t: string; d: string }[] = [
  { k: 'auto', t: '自动识别', d: '按域名判断飞书 / 企微' },
  { k: 'feishu', t: '飞书', d: 'open.feishu.cn 机器人 Webhook' },
  { k: 'wecom', t: '企业微信', d: '群机器人 Webhook' },
  { k: 'generic', t: '通用', d: '自建服务接收 {"text": …}' },
]
const notifyTesting = ref(false)
async function testNotify() {
  if (notifyTesting.value || !form.notify_webhook.trim()) return
  if (!await save(true)) return
  notifyTesting.value = true
  try {
    const r = await settingsApi.testNotify()
    ui.toast(`测试消息已发送（${r.channel || '自动'}）`)
  } catch (e) {
    ui.toast((e as Error).message || '发送失败')
  } finally { notifyTesting.value = false }
}

// N19：数据存储位置透明化——打开目录（Electron）/ 拷贝路径（剪贴板）
async function openDataRoot() {
  if (!form.data_root) return
  const r = await embedApi.openDataRoot(form.data_root)
  if (!r.ok) ui.toast('请手动打开该目录（当前非桌面版环境）')
}
async function copyDataRoot() {
  if (!form.data_root) return
  try {
    await navigator.clipboard.writeText(form.data_root)
    ui.toast('路径已拷贝')
  } catch {
    const ta = document.createElement('textarea')
    ta.value = form.data_root
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    ta.remove()
    ui.toast('路径已拷贝')
  }
}

// 目录级导出：打包事实源 zip（不含 boke.db、媒体与 settings.json）
const exportScopes = [
  { k: 'kb', t: '记录 kb/' },
  { k: 'wiki', t: 'Wiki llmwiki/' },
  { k: 'domains', t: '动态域 domains/' },
  { k: 'memory', t: '记忆 memory/' },
  { k: 'collect', t: '收集 collect/' },
  { k: 'all', t: '一键导出（全部文本事实源）' },
]
const exporting = ref('')
async function doExport(scope: string) {
  if (exporting.value) return
  exporting.value = scope
  try {
    await downloadExport(scope)
    ui.toast('导出已开始下载')
  } catch (e) {
    ui.toast((e as Error).message || '导出失败')
  } finally {
    exporting.value = ''
  }
}

// C-7 回收站：删除只移入回收站，可恢复或彻底清除
const trash = ref<TrashItem[]>([])
const trashBusy = ref(false)
async function loadTrash() {
  try {
    trash.value = await kbApi.listTrash()
  } catch { /* 未登录/离线时静默 */ }
}
async function restoreTrash(id: string) {
  if (trashBusy.value) return
  trashBusy.value = true
  try {
    await kbApi.restoreTrash(id)
    ui.toast('已恢复到原位置')
    await loadTrash()
  } catch (e) {
    ui.toast((e as Error).message || '恢复失败')
  } finally { trashBusy.value = false }
}
async function purgeTrash(id: string) {
  if (trashBusy.value || !window.confirm('彻底删除后不可恢复，确定继续？')) return
  trashBusy.value = true
  try {
    await kbApi.purgeTrash(id)
    await loadTrash()
  } catch (e) {
    ui.toast((e as Error).message || '清除失败')
  } finally { trashBusy.value = false }
}
async function clearTrash() {
  if (trashBusy.value || !window.confirm('清空回收站后不可恢复，确定继续？')) return
  trashBusy.value = true
  try {
    await kbApi.clearTrash()
    trash.value = []
  } catch (e) {
    ui.toast((e as Error).message || '清空失败')
  } finally { trashBusy.value = false }
}

// ---- 开放 API（只读，ADR-98）：Key 明文只在创建时展示一次 ----
const keys = ref<OpenApiKeyItem[]>([])
const keyName = ref('')
const newKey = ref('')
const creating = ref(false)
const revokeBusy = ref('')

async function loadKeys() {
  try {
    keys.value = (await openApi.list()).keys
  } catch { /* 未登录/离线时静默 */ }
}

async function createKey() {
  const name = keyName.value.trim()
  if (!name || creating.value) return
  creating.value = true
  try {
    const r = await openApi.create(name)
    newKey.value = r.key
    keyName.value = ''
    await loadKeys()
    ui.toast('Key 已创建，请立即保存明文')
  } catch (e) {
    ui.toast((e as Error).message || '创建失败')
  } finally { creating.value = false }
}

async function copyNewKey() {
  if (!newKey.value) return
  try {
    await navigator.clipboard.writeText(newKey.value)
    ui.toast('Key 已拷贝')
  } catch {
    ui.toast('拷贝失败，请手动选中复制')
  }
}

async function revokeKey(k: OpenApiKeyItem) {
  if (revokeBusy.value || !window.confirm(`撤销后使用该 Key 的调用将立即失效，确定撤销「${k.name}」？`)) return
  revokeBusy.value = k.id
  try {
    await openApi.revoke(k.id)
    await loadKeys()
    ui.toast('Key 已撤销')
  } catch (e) {
    ui.toast((e as Error).message || '撤销失败')
  } finally { revokeBusy.value = '' }
}
</script>

<template>
  <div>
    <div class="sp-title">基础设施</div>
    <div class="sp-desc">索引后端、重建与 Git 版本化、评估集——影响数据根，需作者权限。</div>
    <div v-if="loading" class="set-hint">加载中…</div>
    <template v-else>
      <div class="sp-block">
        <div class="spb-t">索引与重建</div>
        <div class="set-row"><span class="set-t">索引后端</span><span class="set-v">{{ vectorBackends.find(v => v.k === form.vector_backend)?.t }}</span></div>
        <div class="seg">
          <button v-for="v in vectorBackends" :key="v.k" class="seg-btn" :class="{ active: form.vector_backend === v.k }"
            @click="form.vector_backend = v.k">
            <span class="seg-t">{{ v.t }}</span>
            <small class="seg-d">{{ v.d }}</small>
          </button>
        </div>
        <div class="set-row">
          <span class="set-t">启动后台增量重建</span>
          <button class="switch" :class="{ on: form.rebuild_on_startup }" @click="form.rebuild_on_startup = !form.rebuild_on_startup"><i></i></button>
        </div>
        <div class="set-row"><span class="set-t">重建分页批次</span><span class="set-v">{{ form.rebuild_batch }}</span></div>
        <input class="set-range" type="range" min="50" max="500" step="10" v-model.number="form.rebuild_batch" :style="rangeStyle(form.rebuild_batch, 500, 50)" />
        <div class="set-row"><span class="set-t">Embedding 批量节流</span><span class="set-v">{{ form.embed_batch_size }}</span></div>
        <input class="set-range" type="range" min="1" max="256" v-model.number="form.embed_batch_size" :style="rangeStyle(form.embed_batch_size, 256, 1)" />
        <div class="set-hint">批次越大启动重建越快，常驻资源占用越高。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">Git 版本化</div>
        <div class="set-row">
          <span class="set-t">启用数据根 Git</span>
          <button class="switch" :class="{ on: form.git_enabled }" @click="form.git_enabled = !form.git_enabled"><i></i></button>
        </div>
        <div class="set-row">
          <span class="set-t">导入/编译/删除后自动提交</span>
          <button class="switch" :class="{ on: form.git_auto_commit }" :disabled="!form.git_enabled"
            @click="form.git_auto_commit = !form.git_auto_commit"><i></i></button>
        </div>
        <div class="set-row"><span class="set-t">.gitignore 追加规则</span></div>
        <textarea v-model="form.git_ignore" class="inf-input" rows="3" :disabled="!form.git_enabled"
          placeholder="一行一条，例如：&#10;personal/&#10;*.bin"></textarea>
        <div class="set-hint">启用后将对数据根执行 git init 并生成 .gitignore（含上述规则）。</div>
      </div>

      <div class="sp-block">
        <div class="spb-t">评估集与看板</div>
        <div class="set-row"><span class="set-t">评估集路径</span><span class="set-v">{{ form.eval_set_path }}</span></div>
        <input class="inf-input" v-model="form.eval_set_path" placeholder="eval/set.json（相对数据根）" />
        <div class="set-row">
          <span class="set-t">健康度/指标看板</span>
          <button class="switch" :class="{ on: form.eval_dashboard }" @click="form.eval_dashboard = !form.eval_dashboard"><i></i></button>
        </div>
        <div class="set-hint">评估集是用户维护的 JSON（query + relevant_docs），用于零成本跑 Hit@K/MRR/NDCG。</div>
      </div>

      <!-- IM 出站推送（ADR-99）：只出不进，默认关闭；地址含机器人 Token，仅存本地 -->
      <div class="sp-block">
        <div class="spb-t">IM 通知（出站推送）</div>
        <div class="set-row">
          <span class="set-t">启用通知</span>
          <button class="switch" :class="{ on: form.notify_enabled }"
            @click="form.notify_enabled = !form.notify_enabled"><i></i></button>
        </div>
        <div class="set-row">
          <span class="set-t">渠道</span>
          <span class="set-v">{{ notifyChannels.find(c => c.k === form.notify_channel)?.t }}</span>
        </div>
        <div class="seg">
          <button v-for="c in notifyChannels" :key="c.k" class="seg-btn"
            :class="{ active: form.notify_channel === c.k }" @click="form.notify_channel = c.k">
            <span class="seg-t">{{ c.t }}</span>
            <small class="seg-d">{{ c.d }}</small>
          </button>
        </div>
        <div class="set-row"><span class="set-t">Webhook 地址</span></div>
        <input class="inf-input" v-model.trim="form.notify_webhook"
          placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/…" />
        <div class="inf-actions" style="justify-content:flex-start;margin-top:8px">
          <button class="btn btn-ghost" :disabled="notifyTesting || !form.notify_webhook.trim()"
            @click="testNotify">
            <Icon name="check" :size="14" />{{ notifyTesting ? '发送中…' : '发送测试' }}
          </button>
        </div>
        <div class="set-hint">
          单向出站：每日简报生成后推送「日期 + Top3 仓库」。发送失败只记日志，不影响简报落盘；
          地址含机器人 Token，仅保存在本地 settings.json。
        </div>
        <div class="set-hint">「发送测试」会先保存当前设置再发送，可用来验证地址与网络是否可用。</div>
      </div>

      <!-- 开放 API（只读，ADR-98）：默认关闭；Key 明文只在创建时回显一次 -->
      <div class="sp-block">
        <div class="spb-t">开放 API（只读）</div>
        <div class="set-row">
          <span class="set-t">启用开放 API</span>
          <button class="switch" :class="{ on: form.open_api_enabled }"
            @click="form.open_api_enabled = !form.open_api_enabled"><i></i></button>
        </div>
        <div class="set-hint">
          默认关闭；开启后第三方可凭 API Key 只读公开文章与检索公开内容，知识库私域与 LLMwiki 不对外。
          关闭时 <code>/api/open/v1/*</code> 一律返回 401。需点击底部「保存设置」生效。
        </div>

        <div class="oa-create">
          <input v-model="keyName" class="inf-input" maxlength="40" placeholder="Key 名称，例如：Obsidian 插件" @keyup.enter="createKey" />
          <button class="btn btn-ghost" :disabled="creating || !keyName.trim()" @click="createKey">
            <Icon name="plus" :size="14" />{{ creating ? '创建中…' : '创建 Key' }}
          </button>
        </div>

        <div v-if="newKey" class="oa-new">
          <div class="oa-new-h"><b>新 Key（仅显示这一次）</b>
            <button class="btn btn-ghost" @click="copyNewKey"><Icon name="check" :size="13" />复制</button>
          </div>
          <code class="oa-key">{{ newKey }}</code>
          <small>请立即保存到密码管理器；关闭本页后无法再次查看明文。</small>
        </div>

        <div v-if="!keys.length" class="set-hint" style="padding:6px 2px">尚未创建 Key</div>
        <div v-else class="oa-list">
          <div v-for="k in keys" :key="k.id" class="oa-item" :class="{ revoked: k.revoked_at }">
            <div class="oa-meta">
              <b>{{ k.name }}</b>
              <small>{{ k.prefix }}… · {{ k.scopes.join(' / ') }} ·
                {{ k.last_used_at ? `最近使用 ${k.last_used_at}` : '尚未使用' }} · {{ k.created_at }}</small>
            </div>
            <span v-if="k.revoked_at" class="oa-tag">已撤销</span>
            <button v-else class="btn btn-ghost" :disabled="revokeBusy === k.id" @click="revokeKey(k)">撤销</button>
          </div>
        </div>
        <div class="set-hint">
          调用方式：<code>Authorization: Bearer bk_…</code> 或 <code>X-API-Key: bk_…</code>；
          每个 Key 默认限流 60 次/分钟，超限返回 429。
        </div>
      </div>

      <div class="spb">
        <div class="spb-t">导出与备份</div>
        <div class="set-hint">按目录打包 Markdown 事实源（zip）。不含 boke.db、媒体与 settings.json（含 Key）。</div>
        <div class="exp-grid">
          <button v-for="s in exportScopes" :key="s.k" class="btn btn-ghost exp-btn"
            :disabled="!!exporting" @click="doExport(s.k)">
            <Icon name="download" :size="14" />{{ exporting === s.k ? '打包中…' : s.t }}
          </button>
        </div>
      </div>

      <div class="spb">
        <div class="spb-t">回收站</div>
        <div class="set-hint">删除的记录会先移入回收站，可从原位置恢复；彻底删除后不可找回。</div>
        <div v-if="!trash.length" class="set-hint" style="padding:6px 2px">回收站为空</div>
        <div v-else class="trash-list">
          <div v-for="t in trash" :key="t.id" class="trash-item">
            <div class="trash-meta">
              <b>{{ t.title }}</b>
              <small>{{ t.category || '未分类' }} · {{ t.kind }} · {{ t.deleted_at }}</small>
            </div>
            <div class="trash-acts">
              <button class="btn btn-ghost" :disabled="trashBusy" @click="restoreTrash(t.id)">恢复</button>
              <button class="btn btn-ghost" :disabled="trashBusy" @click="purgeTrash(t.id)">彻底删除</button>
            </div>
          </div>
          <div class="trash-clear">
            <button class="btn btn-ghost" :disabled="trashBusy" @click="clearTrash">清空回收站</button>
          </div>
        </div>
      </div>

      <div class="inf-actions">
        <button class="btn btn-ghost" :disabled="saving" @click="save()">
          <Icon name="check" :size="14" />{{ saving ? '保存中…' : '保存设置' }}
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.inf-input{width:100%;box-sizing:border-box;padding:8px 10px;border-radius:9px;border:1px solid var(--line);
  background:var(--surface-3);color:var(--ink);font-size:13px;resize:vertical;outline:none}
.inf-input:focus{border-color:var(--brand)}
.inf-input:disabled{opacity:.5;cursor:not-allowed}
.dr-path{width:100%;box-sizing:border-box;margin:2px 0 8px;padding:8px 10px;border-radius:9px;border:1px dashed var(--line);
  background:var(--surface-3);color:var(--ink-2);font-size:12px;font-family:ui-monospace,Consolas,monospace;word-break:break-all}
.dr-actions{display:flex;gap:8px;margin-bottom:2px}
.inf-actions{display:flex;justify-content:flex-end;margin-top:6px}
.exp-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-top:8px}
.exp-btn{justify-content:flex-start;font-size:12px}
.trash-list{display:flex;flex-direction:column;gap:6px;margin-top:8px}
.trash-item{display:flex;align-items:center;justify-content:space-between;gap:10px;
  padding:8px 10px;border:1px solid var(--line);border-radius:9px;background:var(--surface-3)}
.trash-meta{display:flex;flex-direction:column;gap:2px;min-width:0}
.trash-meta b{font-size:13px;font-weight:600;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.trash-meta small{font-size:11px;color:var(--ink-2)}
.trash-acts{display:flex;gap:6px;flex-shrink:0}
.trash-clear{display:flex;justify-content:flex-end;margin-top:2px}
/* 开放 API：Key 创建与列表 */
.oa-create{display:flex;gap:8px;margin-top:10px}
.oa-create .inf-input{flex:1}
.oa-new{margin-top:10px;padding:10px 12px;border:1px solid color-mix(in srgb,var(--brand) 35%,transparent);border-radius:10px;
  background:color-mix(in srgb,var(--brand) 6%,transparent);display:flex;flex-direction:column;gap:6px}
.oa-new-h{display:flex;align-items:center;justify-content:space-between;font-size:12px;color:var(--ink)}
.oa-key{display:block;padding:8px 10px;border-radius:8px;background:var(--surface-3);border:1px dashed var(--line);
  font-size:12px;word-break:break-all;color:var(--ink)}
.oa-new small{font-size:10.5px;color:var(--ink-3);line-height:1.6}
.oa-list{display:flex;flex-direction:column;gap:6px;margin-top:10px}
.oa-item{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;
  border:1px solid var(--line);border-radius:9px;background:var(--surface-3)}
.oa-item.revoked{opacity:.55}
.oa-meta{display:flex;flex-direction:column;gap:2px;min-width:0}
.oa-meta b{font-size:13px;font-weight:600;color:var(--ink)}
.oa-meta small{font-size:10.5px;color:var(--ink-3);line-height:1.5}
.oa-tag{font-size:10.5px;font-weight:700;color:var(--ink-3);border:1px solid var(--line);
  border-radius:99px;padding:2px 8px;flex-shrink:0}
</style>