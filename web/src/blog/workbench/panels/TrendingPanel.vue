<script setup lang="ts">
// 趋势面板（M6）：GitHub Trending 浏览 + 仓库详情 + 一键带入对话。
// 外部内容只读；不做自动轮询，避免后台请求。
import { onMounted, ref } from 'vue'
import { useWorkspacePanel } from '../usePanelContext'
import { workbenchApi, type RepoDetail, type TrendingItem } from '../../../api/workbench'

const panel = useWorkspacePanel()
const LANGS = [
  { v: '', t: '全部' }, { v: 'go', t: 'Go' }, { v: 'python', t: 'Python' },
  { v: 'typescript', t: 'TypeScript' }, { v: 'rust', t: 'Rust' },
  { v: 'javascript', t: 'JavaScript' }, { v: 'java', t: 'Java' },
]
const SINCE = [{ v: 'daily', t: '今日' }, { v: 'weekly', t: '本周' }, { v: 'monthly', t: '本月' }] as const

const language = ref('')
const since = ref<'daily' | 'weekly' | 'monthly'>('daily')
const items = ref<TrendingItem[]>([])
const fetchedAt = ref('')
const loading = ref(false)
const error = ref('')
const detail = ref<RepoDetail | null>(null)
const detailLoading = ref(false)

async function load() {
  loading.value = true
  error.value = ''
  detail.value = null
  try {
    const r = await workbenchApi.trending(language.value, since.value, 20)
    items.value = r.items
    fetchedAt.value = r.fetched_at
  } catch (e) {
    items.value = []
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function openRepo(it: TrendingItem) {
  detailLoading.value = true
  error.value = ''
  try {
    detail.value = await workbenchApi.repo(it.full_name)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '仓库详情读取失败'
  } finally {
    detailLoading.value = false
  }
}

function ask(full: string) {
  const [owner, name] = full.split('/')
  panel.workspace.sendContext('chat', {
    kind: 'ask',
    question: `请总结 ${full} 的用途、关键设计与适用场景`,
    attachment: { kind: 'repo', owner, name },
  })
}

onMounted(load)
</script>

<template>
  <div class="tp">
    <div class="tp-bar">
      <select v-model="language" class="tp-sel" aria-label="语言" @change="load">
        <option v-for="l in LANGS" :key="l.v" :value="l.v">{{ l.t }}</option>
      </select>
      <div class="tp-seg">
        <button v-for="s in SINCE" :key="s.v" type="button"
                :class="{ on: since === s.v }"
                @click="since = s.v; load()">{{ s.t }}</button>
      </div>
      <button class="tp-refresh" type="button" title="刷新" @click="load">↻</button>
    </div>

    <div v-if="detail" class="tp-detail">
      <button class="tp-back" type="button" @click="detail = null">← 返回列表</button>
      <div class="tp-dname">
        <a :href="detail.url" target="_blank" rel="noreferrer noopener">{{ detail.full_name }}</a>
      </div>
      <div class="tp-dmeta">
        ★ {{ detail.stars }} · Fork {{ detail.forks }}
        <span v-if="detail.language">· {{ detail.language }}</span>
      </div>
      <p v-if="detail.description" class="tp-ddesc">{{ detail.description }}</p>
      <div class="tp-topics">
        <span v-for="t in detail.topics.slice(0, 6)" :key="t" class="tp-topic">{{ t }}</span>
      </div>
      <button class="tp-ask" type="button" @click="ask(detail.full_name)">带到对话里问 AI</button>
      <pre class="tp-readme">{{ detail.readme.slice(0, 6000) || '（暂无 README）' }}</pre>
    </div>

    <template v-else>
      <p v-if="error" class="tp-msg err">{{ error }}</p>
      <p v-else-if="loading" class="tp-msg">加载中…</p>
      <p v-else-if="!items.length" class="tp-msg">这个筛选下暂无趋势数据。</p>
      <ol v-else class="tp-list">
        <li v-for="(it, i) in items" :key="it.full_name" class="tp-item">
          <div class="tp-row">
            <span class="tp-rank">{{ i + 1 }}</span>
            <button class="tp-name" type="button" @click="openRepo(it)">{{ it.full_name }}</button>
            <span v-if="it.language" class="tp-lang">{{ it.language }}</span>
            <span v-if="it.stars_today" class="tp-stars">+{{ it.stars_today }}</span>
          </div>
          <p v-if="it.description" class="tp-desc">{{ it.description }}</p>
          <div class="tp-actions">
            <button type="button" @click="ask(it.full_name)">问 AI</button>
            <a :href="it.url" target="_blank" rel="noreferrer noopener">GitHub ↗</a>
          </div>
        </li>
      </ol>
      <p v-if="fetchedAt && !loading" class="tp-foot">抓取于 {{ fetchedAt.replace('T', ' ') }} · 外部内容只读</p>
    </template>
  </div>
</template>

<style scoped>
.tp{flex:1;min-height:0;display:flex;flex-direction:column;gap:9px;padding:12px;overflow:auto}
.tp-bar{display:flex;align-items:center;gap:7px;flex-shrink:0}
.tp-sel{font-size:11.5px;color:var(--ink-2);background:var(--surface-2);border:1px solid var(--line);border-radius:8px;padding:4px 6px}
.tp-seg{display:flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.tp-seg button{font-size:11px;padding:4px 8px;background:transparent;border:0;color:var(--ink-3);cursor:pointer}
.tp-seg button.on{background:color-mix(in srgb,var(--brand) 12%,transparent);color:var(--brand);font-weight:700}
.tp-refresh{margin-left:auto;font-size:13px;background:transparent;border:0;color:var(--ink-3);cursor:pointer}
.tp-msg{font-size:12px;color:var(--ink-3);margin:2px 0}
.tp-msg.err{color:#c2453f}
.tp-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:13px}
.tp-item{display:flex;flex-direction:column;gap:4px}
.tp-row{display:flex;align-items:center;gap:7px;min-width:0}
.tp-rank{font-size:11px;color:var(--ink-3);width:14px;text-align:right;flex-shrink:0}
.tp-name{font-size:12.5px;font-weight:650;color:var(--ink);background:transparent;border:0;padding:0;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tp-name:hover{color:var(--brand);text-decoration:underline}
.tp-lang{font-size:10.5px;color:var(--ink-3);border:1px solid var(--line);border-radius:99px;padding:0 6px;flex-shrink:0}
.tp-stars{font-size:10.5px;color:var(--ink-3);margin-left:auto;flex-shrink:0}
.tp-desc{margin:0 0 0 21px;font-size:11.5px;color:var(--ink-2);line-height:1.6;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tp-actions{display:flex;gap:10px;margin-left:21px}
.tp-actions button,.tp-actions a{font-size:10.5px;color:var(--brand);background:transparent;border:0;padding:0;cursor:pointer;text-decoration:none}
.tp-foot{font-size:10px;color:var(--ink-3);margin:0}
.tp-detail{display:flex;flex-direction:column;gap:7px}
.tp-back{align-self:flex-start;font-size:11px;color:var(--ink-3);background:transparent;border:0;padding:0;cursor:pointer}
.tp-dname a{font-size:13px;font-weight:700;color:var(--ink);text-decoration:none}
.tp-dname a:hover{color:var(--brand)}
.tp-dmeta{font-size:11px;color:var(--ink-3)}
.tp-ddesc{margin:0;font-size:12px;color:var(--ink-2);line-height:1.65}
.tp-topics{display:flex;flex-wrap:wrap;gap:5px}
.tp-topic{font-size:10.5px;color:var(--ink-3);border:1px solid var(--line);border-radius:99px;padding:0 7px}
.tp-ask{align-self:flex-start;font-size:11px;color:var(--brand);background:color-mix(in srgb,var(--brand) 9%,transparent);border:1px solid color-mix(in srgb,var(--brand) 30%,transparent);border-radius:8px;padding:4px 10px;cursor:pointer}
.tp-readme{margin:0;font-size:11px;line-height:1.6;color:var(--ink-2);white-space:pre-wrap;word-break:break-word;background:var(--surface-2);border:1px solid var(--line);border-radius:8px;padding:9px}
</style>
