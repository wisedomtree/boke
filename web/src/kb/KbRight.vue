<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useKbStore } from '@/stores/kb'
import { useUiStore } from '@/stores/ui'
import { parseToc } from '@/utils/markdown'
import { searchApi } from '@/api/search'
import { collectApi } from '@/api/collect'
import { domainApi, type DocDomainRef } from '@/api/domains'
import { linksApi, type BacklinkItem, type OutLinkItem } from '@/api/links'
import type { SearchHit } from '@/api/types'
import Icon from '@/components/Ui/Icon'
import SettingsPreview from '@/components/Ui/SettingsPreview.vue'
import AiPanel from '@/components/kb/AiPanel.vue'

const kb = useKbStore()
const ui = useUiStore()

const tab = ref<'toc' | 'ai' | 'rec' | 'rel' | 'files'>('ai')

// 收集的 md 预览正文：中栏的收藏预览状态是局部变量，右栏要单独取一份才能解析目录。
// 只对文本类请求（后端 read_preview 支持），不在这里再拉 pdf/office。
const collectText = ref('')
async function loadCollectText(path: string) {
  if (!/\.(md|markdown|txt)$/i.test(path)) { collectText.value = ''; return }
  try { collectText.value = (await collectApi.content(path)).text || '' }
  catch { collectText.value = '' }
}
watch(() => kb.selectedCollect?.path, (p) => {
  if (p) { void loadCollectText(p); tab.value = 'files' }
  else collectText.value = ''
}, { immediate: true })

const selWikiEntry = computed(() => {
  if (kb.group !== 'wiki' || !kb.wikiSel) return ''
  const w = kb.wikiDocs.find((x) => x.id === kb.wikiSel)
  if (!w) return ''
  const t = w.wiki_title || w.name
  return kb.wikiEntries.find((e) => e.title === t)?.content || ''
})

// 目录只在「确实有正文」时出现：文件夹浏览态给一个永远空着的目录页只会制造噪音（用户第60轮反馈）。
// 收集：只有 md/txt 预览有意义；wiki：选中词条后用整理后的正文解析。
const tocText = computed(() => {
  if (kb.group === 'mine') return kb.current?.content || ''
  if (kb.group === 'other') return collectText.value
  if (kb.group === 'wiki') return selWikiEntry.value
  return ''
})
const showToc = computed(() => tocText.value.trim().length > 0)
const toc = computed(() => (showToc.value ? parseToc(tocText.value) : []))

// 收集详情：右栏列出「同一文件夹」的其他文件，点一下即可切换预览（不必回中栏列表）
const showFiles = computed(() => kb.group === 'other' && !!kb.selectedCollect)
const siblings = computed(() => (showFiles.value ? kb.collectFolderDocs : []))
// 目录/文件列表消失时不要把 tab 停在一个已渲染的空白页上
watch([showToc, showFiles], ([t, f]) => {
  if (tab.value === 'toc' && !t) tab.value = 'ai'
  if (tab.value === 'files' && !f) tab.value = 'ai'
})

function scrollTo(id: string) {
  if (!id) return
  const el = document.getElementById(id)
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

// ---- 推荐 Tab：仅编辑态可见，基于当前文档标题/分类/标签检索收集与 Wiki ----
const showRec = computed(() => kb.group === 'mine' && !!kb.current && kb.editing)
const recHits = ref<SearchHit[]>([])
const recBusy = ref(false)
const recDone = ref(false)
async function loadRec() {
  const c = kb.current
  if (!c) return
  const parts = [c.title, c.category, ...c.tags].filter(Boolean)
  const q = parts.join(' ').trim()
  if (!q) { recHits.value = []; recDone.value = true; return }
  recBusy.value = true
  try {
    const r = await searchApi.unified(q, 'unified')
    recHits.value = r.hits.filter((h) => h.doc_id !== c.id).slice(0, 8)
  } catch { recHits.value = [] }
  recBusy.value = false
  recDone.value = true
}
watch(tab, (t) => { if (t === 'rec') loadRec() })
watch(() => kb.current?.id, () => { if (tab.value === 'rec') loadRec() })
function insertRec(h: SearchHit) {
  kb.requestInsert(`[${h.title}](boke://doc/${h.doc_id})`)
  ui.toast('已插入引用链接')
}

// ---- 关联 Tab（P2 关系层）：域归属 / 出链 / 入链 / 标签 ----
// 仅记录组且有当前文档时可见；数据全部来自派生索引（domains / links），只读查询。
const showRel = computed(() => kb.group === 'mine' && !!kb.current)
const relBusy = ref(false)
const relDomains = ref<DocDomainRef[]>([])
const outLinks = ref<OutLinkItem[]>([])
const backLinks = ref<BacklinkItem[]>([])
// 当前主域选择值：'' 表示未归类；其余为域名称
const domainPick = ref('')

async function loadRel() {
  const c = kb.current
  if (!c || !c.id) { relDomains.value = []; outLinks.value = []; backLinks.value = []; return }
  relBusy.value = true
  try {
    const [doms, outs, ins] = await Promise.all([
      domainApi.docDomains(c.id), linksApi.outlinks(c.id), linksApi.backlinks(c.id),
    ])
    relDomains.value = doms
    outLinks.value = outs
    backLinks.value = ins
    const primary = doms.find((d) => d.role === 'primary')
    domainPick.value = primary ? primary.name : ''
  } catch { /* 后端离线保持现状 */ }
  relBusy.value = false
}
watch(tab, (t) => { if (t === 'rel') loadRel() })
watch(() => kb.current?.id, () => { if (tab.value === 'rel') loadRel() })

// 归属下拉选项：未归类 + 已采纳的各域（包含当前主域，避免选项缺失）
const domainOptions = computed(() => {
  const names = kb.activeDomains.map((d) => d.name)
  const cur = (kb.current?.domain || '').trim()
  if (cur && !names.includes(cur)) names.unshift(cur)
  return names
})
async function applyDomain() {
  const c = kb.current
  if (!c || !c.id) return
  const name = domainPick.value
  try {
    await kb.assignDocDomain(c.id, name)
    c.domain = name
    await loadRel()
    ui.toast(name ? `已归入域「${name}」` : '已置为未归类')
  } catch { ui.toast('归属设置失败') }
}
function openLinked(id: string | null) {
  if (!id) return
  kb.setGroup('mine')
  kb.openDoc(id)
}
</script>


<template>
  <div class="rp-wrap" style="height:100%;display:flex;flex-direction:column;min-height:0">
    <!-- 设置：右栏实时预览 -->
    <template v-if="kb.group === 'settings'">
      <div class="rp-settings-preview" style="flex:1;min-height:0;overflow-y:auto;padding:18px 16px">
        <SettingsPreview />
      </div>
    </template>

    <template v-else>
    <div class="rp-tabs">
      <button v-if="showToc" class="rp-tab" :class="{ active: tab === 'toc' }" @click="tab = 'toc'"><Icon name="toc" :size="14" />目录</button>
      <button v-if="showFiles" class="rp-tab" :class="{ active: tab === 'files' }" @click="tab = 'files'">
        <Icon name="folder" :size="14" />同文件夹
      </button>
      <button v-if="showRel" class="rp-tab" :class="{ active: tab === 'rel' }" @click="tab = 'rel'"><Icon name="link" :size="14" />关联</button>
      <button class="rp-tab" :class="{ active: tab === 'ai' }" @click="tab = 'ai'"><Icon name="chat" :size="14" />AI 对话</button>
      <button v-if="showRec" class="rp-tab" :class="{ active: tab === 'rec' }" @click="tab = 'rec'"><Icon name="star" :size="14" />推荐</button>
    </div>

    <!-- 同文件夹：收集预览时列出上级文件夹的文件，点一下就地切换（省去回中栏列表再点） -->
    <div class="rp-pane" :class="{ active: tab === 'files' }">
      <div class="sib">
        <div class="sib-head">
          <b>{{ kb.collectFolder ? kb.collectFolder.split('/').pop() : '未归类' }}</b>
          <span class="sib-n">{{ siblings.length }} 个文件</span>
        </div>
        <button v-for="f in siblings" :key="f.path" class="sib-item" :class="{ on: f.path === kb.selectedCollect?.path }"
          :title="f.path" @click="kb.selectCollect(f)">
          <span class="sib-ic">{{ f.format.slice(0, 3).toUpperCase() }}</span>
          <span class="sib-nm">{{ f.name }}</span>
        </button>
        <div v-if="!siblings.length" class="rel-empty">该文件夹暂无其他文件</div>
      </div>
    </div>

    <!-- AI 对话（LLMwiki 自动呈现为 AI 管理员；记录侧为 DeepSeek 对话） -->
    <div class="rp-pane" :class="{ active: tab === 'ai' }">
      <AiPanel />
    </div>

    <!-- 关联：域归属 / 出链 / 入链 / 标签（P2 关系层，全部只读派生查询） -->
    <div class="rp-pane" :class="{ active: tab === 'rel' }">
      <div class="rel">
        <div class="rel-sec">
          <div class="rel-tt"><Icon name="tag" :size="12" />域归属</div>
          <div class="rel-dom">
            <select v-model="domainPick" class="rel-sel" :disabled="!kb.current?.id" @change="applyDomain">
              <option value="">未归类</option>
              <option v-for="n in domainOptions" :key="n" :value="n">{{ n }}</option>
            </select>
          </div>
          <div v-for="d in relDomains.filter((x) => x.source === 'auto')" :key="'auto-' + d.domain_id" class="rel-auto">
            <span class="rel-auto-dot"></span>推断：{{ d.name }}（{{ (d.confidence * 100).toFixed(0) }}%）
          </div>
        </div>

        <div class="rel-sec">
          <div class="rel-tt"><Icon name="link" :size="12" />出链 <span class="rel-n">{{ outLinks.length }}</span></div>
          <template v-if="outLinks.length">
            <button v-for="l in outLinks" :key="'o-' + l.title" class="rel-item" :class="{ dangling: !l.doc_id }"
              :title="l.doc_id ? '跳转到该条目' : '目标尚不存在（待创建）'" @click="openLinked(l.doc_id)">
              <Icon :name="l.doc_id ? 'doc' : 'plus'" :size="12" />{{ l.title }}
            </button>
          </template>
          <div v-else class="rel-empty">暂无出链</div>
        </div>

        <div class="rel-sec">
          <div class="rel-tt"><Icon name="link" :size="12" />入链 <span class="rel-n">{{ backLinks.length }}</span></div>
          <template v-if="backLinks.length">
            <button v-for="b in backLinks" :key="'b-' + b.doc_id + b.anchor" class="rel-item" @click="openLinked(b.doc_id)">
              <Icon name="doc" :size="12" />{{ b.title || '未命名' }}
            </button>
          </template>
          <div v-else class="rel-empty">暂无入链</div>
        </div>

        <div class="rel-sec">
          <div class="rel-tt"><Icon name="tag" :size="12" />标签</div>
          <div class="rel-tags">
            <span v-for="t in kb.current?.tags || []" :key="t" class="rel-chip">{{ t }}</span>
            <span v-if="!(kb.current?.tags || []).length" class="rel-empty">暂无标签</span>
          </div>
        </div>

        <div class="rel-tip">在正文里写 <code>[[标题]]</code> 即可建立双向链接；标题被引用后会自动出现入链。</div>
        <div v-if="relBusy" class="rel-empty" style="text-align:center"><div class="spin"></div></div>
      </div>
    </div>

    <!-- 推荐：基于当前文档标题/分类/标签检索收集与 Wiki，点击插入引用 -->
    <div class="rp-pane" :class="{ active: tab === 'rec' }">
      <div class="rec">
        <div class="rec-head">
          <b>知识推荐</b>
          <button class="icon-btn" title="刷新" @click="loadRec"><Icon name="undo" :size="13" /></button>
        </div>
        <div class="rec-desc">基于当前文档的标题 / 分类 / 标签，推荐相关收集素材与 Wiki 词条，点击插入引用链接。</div>
        <div v-if="recBusy" class="rec-empty"><div class="spin"></div></div>
        <template v-else-if="recHits.length">
          <button v-for="h in recHits" :key="h.doc_id" class="rec-item" @click="insertRec(h)">
            <span class="rec-k">{{ h.kind }}</span>
            <span class="rec-t">{{ h.title }}</span>
            <span class="rec-s">{{ h.snippet }}</span>
          </button>
        </template>
        <div v-else-if="recDone" class="rec-empty">暂无相关推荐，可先补充标题 / 分类 / 标签后刷新。</div>
      </div>
    </div>

    <!-- 目录 -->
    <div class="rp-pane" :class="{ active: tab === 'toc' }">
      <div class="toc">
        <div class="tt">文档目录</div>
        <template v-if="toc.length">
          <div v-for="t in toc" :key="t.anchor + t.level" class="toc-item" :class="'lv' + t.level" @click="scrollTo(t.anchor)">
            <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ t.text }}</span>
          </div>
        </template>
        <div v-else class="empty" style="padding:24px 6px">
          <div class="big">☰</div>当前文档暂无标题结构
        </div>
      </div>
    </div>
    </template>
  </div>
</template>

<style scoped>
/* 关联面板（P2）：紧凑分区，沿用全局设计令牌，素净无渐变
   第59轮：每个分区画一圈淡框 + 极浅底——右栏是一列「块」，不能和左栏一样糊成一整块白面。 */
.rel{display:flex;flex-direction:column;gap:14px;padding:12px 12px 20px;overflow-y:auto}
.rel-sec{display:flex;flex-direction:column;gap:6px;padding:9px 10px;border:1px solid var(--kb-inner);border-radius:10px;background:var(--kb-tile)}
.rel-tt{display:flex;align-items:center;gap:5px;font-size:11px;font-weight:700;color:var(--ink-3);letter-spacing:.02em}
.rel-n{font-size:10px;font-weight:700;color:var(--ink-3);opacity:.8}
.rel-dom select.rel-sel{width:100%;padding:6px 8px;border-radius:8px;font-size:12px;font-weight:600;
  color:var(--ink);background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);border:1px solid var(--line);cursor:pointer}
.rel-sel:focus{outline:none;border-color:var(--brand)}
.rel-auto{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--ink-3)}
.rel-auto-dot{width:6px;height:6px;border-radius:50%;background:var(--orange,#FF9F0A);flex-shrink:0}
.rel-item{display:flex;align-items:center;gap:7px;padding:6px 8px;border-radius:8px;font-size:12px;font-weight:600;
  color:var(--ink);background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);border:1px solid var(--line);cursor:pointer;text-align:left;
  transition:all var(--dur-fast);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rel-item:hover{border-color:color-mix(in srgb,var(--brand) 45%,transparent);color:var(--brand)}
.rel-item.dangling{border-style:dashed;color:var(--ink-3)}
.rel-tags{display:flex;flex-wrap:wrap;gap:5px}
.rel-chip{padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;
  color:var(--ink-2);background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);border:1px solid var(--line)}
.rel-empty{font-size:11px;color:var(--ink-3);padding:2px 0}
/* 同文件夹列表（第60轮）：收集预览时右栏直接可切换 */
.sib{display:flex;flex-direction:column;gap:4px;padding:12px 12px 20px;overflow-y:auto}
.sib-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0 2px 6px}
.sib-head b{font-size:12px;font-weight:800;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sib-n{font-size:10.5px;font-weight:700;color:var(--ink-3);flex-shrink:0}
.sib-item{display:flex;align-items:center;gap:8px;padding:6px 8px;border-radius:8px;font-size:12px;font-weight:600;
  color:var(--ink-2);background:var(--kb-tile);border:1px solid var(--kb-inner);cursor:pointer;text-align:left;
  transition:border-color var(--dur-fast),color var(--dur-fast),background var(--dur-fast)}
.sib-item:hover{border-color:color-mix(in srgb,var(--ink) 26%,transparent);color:var(--ink)}
.sib-item.on{border-color:color-mix(in srgb,var(--brand) 55%,transparent);color:var(--brand);
  background:color-mix(in srgb,var(--brand) 8%,transparent);box-shadow:inset 3px 0 0 0 var(--brand)}
.sib-ic{display:grid;place-items:center;flex-shrink:0;min-width:30px;height:18px;padding:0 4px;border-radius:5px;
  font-size:9px;font-weight:800;letter-spacing:.02em;color:var(--brand);
  background:color-mix(in srgb,var(--brand) 12%,transparent)}
.sib-nm{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rel-tip{font-size:11px;line-height:1.6;color:var(--ink-3);border-top:1px solid var(--line);padding-top:10px}
.rel-tip code{padding:1px 5px;border-radius:5px;background:var(--surface-3);border:1px solid var(--line);
  font-size:11px;color:var(--brand)}
</style>