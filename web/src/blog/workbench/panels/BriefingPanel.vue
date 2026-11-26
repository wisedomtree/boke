<script setup lang="ts">
// 简报面板（P2-6）：只读后端缓存产物，查看不触发抓取、不调用 AI。
// 数据来源 /api/workbench/briefings*；默认关闭时显示空状态，不轮询。
import { onMounted, ref } from 'vue'
import { workbenchApi, type Briefing } from '../../../api/workbench'

const dates = ref<string[]>([])
const enabled = ref(false)
const at = ref('08:30')
const current = ref<Briefing | null>(null)
const active = ref('')
const loading = ref(false)
const error = ref('')

async function loadIndex() {
  error.value = ''
  try {
    const r = await workbenchApi.briefings()
    enabled.value = r.enabled
    at.value = r.time || '08:30'
    dates.value = r.items.map((i) => i.date)
    if (dates.value.length) await select(dates.value[0])
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  }
}

async function select(day: string) {
  active.value = day
  loading.value = true
  error.value = ''
  try {
    current.value = await workbenchApi.briefing(day)
  } catch (e) {
    current.value = null
    error.value = e instanceof Error ? e.message : '读取失败'
  } finally {
    loading.value = false
  }
}

onMounted(loadIndex)
</script>

<template>
  <div class="bp">
    <div class="bp-head">
      <span class="bp-title">每日简报</span>
      <span class="bp-pill" :class="{ on: enabled }">
        {{ enabled ? `每天 ${at}` : '未开启' }}
      </span>
    </div>

    <p v-if="error" class="bp-msg err">{{ error }}</p>
    <p v-else-if="!dates.length" class="bp-msg">
      暂无简报。例行简报默认关闭；开启后每天自动生成一份趋势摘要。
    </p>

    <div v-else class="bp-body">
      <nav class="bp-dates" aria-label="简报日期">
        <button
          v-for="d in dates" :key="d" type="button"
          class="bp-date" :class="{ active: d === active }"
          @click="select(d)"
        >{{ d.slice(5) }}</button>
      </nav>

      <section class="bp-content">
        <div v-if="loading" class="bp-msg">读取中…</div>
        <template v-else-if="current">
          <div class="bp-meta">
            {{ current.date }} · 生成于 {{ current.generated_at.replace('T', ' ') }}
          </div>
          <ol class="bp-list">
            <li v-for="(it, i) in current.items" :key="it.full_name || i" class="bp-item">
              <div class="bp-row">
                <span class="bp-rank">{{ i + 1 }}</span>
                <a class="bp-name" :href="it.url" target="_blank" rel="noreferrer noopener">
                  {{ it.full_name }}
                </a>
                <span v-if="it.language" class="bp-lang">{{ it.language }}</span>
                <span v-if="it.stars_today" class="bp-stars">+{{ it.stars_today }}</span>
              </div>
              <p v-if="it.description" class="bp-desc">{{ it.description }}</p>
            </li>
          </ol>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.bp{flex:1;min-height:0;display:flex;flex-direction:column;gap:10px;padding:12px}
.bp-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
.bp-title{font-size:13px;font-weight:700;color:var(--ink)}
.bp-pill{font-size:11px;color:var(--ink-3);border:1px solid var(--line);border-radius:99px;padding:2px 9px}
.bp-pill.on{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 35%,transparent)}
.bp-msg{font-size:12px;color:var(--ink-3);line-height:1.7;margin:0}
.bp-msg.err{color:#c2453f}
.bp-body{flex:1;min-height:0;display:flex;gap:10px}
.bp-dates{width:58px;flex-shrink:0;display:flex;flex-direction:column;gap:4px;overflow:auto}
.bp-date{font-size:11.5px;color:var(--ink-3);background:transparent;border:1px solid transparent;border-radius:8px;padding:5px 0;cursor:pointer}
.bp-date:hover{background:var(--surface-2);color:var(--ink-2)}
.bp-date.active{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 30%,transparent);background:color-mix(in srgb,var(--brand) 7%,transparent);font-weight:700}
.bp-content{flex:1;min-width:0;overflow:auto;display:flex;flex-direction:column;gap:8px}
.bp-meta{font-size:11px;color:var(--ink-3)}
.bp-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:11px}
.bp-item{display:flex;flex-direction:column;gap:3px}
.bp-row{display:flex;align-items:center;gap:7px;min-width:0}
.bp-rank{font-size:11px;color:var(--ink-3);width:14px;text-align:right;flex-shrink:0}
.bp-name{font-size:12.5px;font-weight:650;color:var(--ink);text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bp-name:hover{color:var(--brand);text-decoration:underline}
.bp-lang{font-size:10.5px;color:var(--ink-3);border:1px solid var(--line);border-radius:99px;padding:0 6px;flex-shrink:0}
.bp-stars{font-size:10.5px;color:var(--ink-3);margin-left:auto;flex-shrink:0}
.bp-desc{margin:0 0 0 21px;font-size:11.5px;color:var(--ink-2);line-height:1.6;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
</style>
