<script setup lang="ts">
// 知识库顶栏搜索命中浮层（N10）：按来源分组（记录 / LLMwiki），无结果给建议。
import { computed } from 'vue'
import type { SearchHit, SearchResp } from '@/api/types'
import Icon from '@/components/Ui/Icon'

const props = defineProps<{
  query: string
  results: SearchResp | null
  loading: boolean
  error: string
  scopeLabel?: string
}>()
const emit = defineEmits<{ pick: [hit: SearchHit]; close: [] }>()

const groups = computed(() => {
  const hits = props.results?.hits || []
  const g: { key: string; label: string; ico: 'note' | 'kb'; items: SearchHit[] }[] = []
  const personal = hits.filter((h) => h.source?.source_type === 'personal')
  const wiki = hits.filter((h) => h.source?.source_type === 'llmwiki')
  if (personal.length) g.push({ key: 'personal', label: `记录 ${personal.length}`, ico: 'note', items: personal })
  if (wiki.length) g.push({ key: 'wiki', label: `LLMwiki ${wiki.length}`, ico: 'kb', items: wiki })
  return g
})
</script>

<template>
  <div class="ksr" @click.stop>
    <div v-if="loading" class="ksr-state"><span class="spin"></span>检索中…</div>
    <div v-else-if="error" class="ksr-state warn">{{ error }}</div>
    <div v-else-if="!results" class="ksr-state">回车执行统一检索（记录 + LLMwiki）</div>
    <div v-else-if="groups.length === 0" class="ksr-state">
      没有命中「{{ query }}」<br />
      <span class="ksr-hint">可尝试更短关键词；若开启了相似度阈值，可到「设置 → 检索与生成」调低再试。</span>
    </div>
    <template v-else>
      <div v-for="g in groups" :key="g.key" class="ksr-group">
        <div class="ksr-gt"><Icon :name="g.ico" :size="11" />{{ g.label }}</div>
        <button v-for="h in g.items" :key="h.source?.source_type + ':' + h.doc_id" class="ksr-item" @click="emit('pick', h)">
          <Icon :name="g.ico" :size="13" />
          <span class="ksr-bd">
            <b>{{ h.title || '未命名' }}
              <em v-if="h.hit_via === 'graph'" class="ksr-badge" title="由关联条目扩散命中">关联</em>
              <em v-else-if="h.domain" class="ksr-badge dom" :title="'主域：' + h.domain">{{ h.domain }}</em>
            </b>
            <i>{{ h.snippet }}</i>
          </span>
          <span class="ksr-score">{{ Math.round(h.score * 100) }}</span>
        </button>
      </div>
      <div class="ksr-foot">
        <span v-if="scopeLabel" class="ksr-scope" title="检索作用域">{{ scopeLabel }}</span>
        点击条目跳转 · Esc 关闭
      </div>
    </template>
  </div>
</template>

<style scoped>
.ksr{position:absolute;top:calc(100% + 8px);left:0;right:0;z-index:80;background:var(--surface-4);border:1px solid var(--line);border-radius:13px;box-shadow:0 20px 48px -14px rgba(20,22,40,.4);padding:6px;display:flex;flex-direction:column;gap:4px;max-height:60vh;overflow-y:auto}
.ksr-state{font-size:12px;color:var(--ink-3);text-align:center;padding:20px 12px;line-height:1.8;display:flex;align-items:center;justify-content:center;gap:7px}
.ksr-state.warn{color:var(--ink-2)}
.ksr-hint{font-size:11px;color:var(--ink-3)}
.ksr-group{display:flex;flex-direction:column;gap:2px}
.ksr-gt{display:flex;align-items:center;gap:6px;font-size:10.5px;font-weight:800;color:var(--ink-3);padding:6px 9px 3px;letter-spacing:.3px}
.ksr-gt svg{width:11px;height:11px}
.ksr-item{display:flex;align-items:center;gap:9px;padding:8px 10px;border-radius:9px;text-align:left;cursor:pointer;transition:background var(--dur-fast)}
.ksr-item:hover{background:color-mix(in srgb,var(--brand) 8%,transparent)}
.ksr-item svg{width:13px;height:13px;color:var(--brand);flex-shrink:0}
.ksr-bd{flex:1;min-width:0}
.ksr-bd b{display:block;font-size:12.5px;font-weight:700;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ksr-bd i{display:block;font-style:normal;font-size:11px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:1px}
.ksr-score{font-size:10px;font-weight:800;color:var(--brand);flex-shrink:0}
.ksr-badge{display:inline-block;font-style:normal;font-size:9.5px;font-weight:700;line-height:1.5;padding:0 5px;margin-left:5px;border-radius:5px;background:color-mix(in srgb,var(--brand) 14%,transparent);color:var(--brand);vertical-align:middle}
.ksr-badge.dom{background:rgba(120,120,140,.14);color:var(--ink-3)}
.ksr-foot{font-size:10px;color:var(--ink-3);text-align:center;padding:6px 0 2px;display:flex;align-items:center;justify-content:center;gap:8px}
.ksr-scope{font-weight:700;color:var(--brand);background:color-mix(in srgb,var(--brand) 12%,transparent);padding:1px 7px;border-radius:6px}
.spin{width:13px;height:13px;border:2px solid color-mix(in srgb,var(--brand) 25%,transparent);border-top-color:var(--brand);border-radius:50%;animation:ksrSpin .7s linear infinite}
@keyframes ksrSpin{to{transform:rotate(360deg)}}
</style>
