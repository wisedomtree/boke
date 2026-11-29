<script setup lang="ts">
// 设置中心 G5：知识编译 Schema —— 完整字段规则查看 + 高级约束编辑（区间校验）
import { onBeforeUnmount, onMounted, ref, computed } from 'vue'
import { settingsApi, type WikiSchemaManifest } from '@/api/settings'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'

// 滑杆填充比例：让自定义轨道按当前值着色（按 min~max 区间线性计算）
function rangeStyle(v: number, max = 100, min = 0) {
  const p = ((v - min) / (max - min)) * 100
  return { '--p': Math.max(0, Math.min(100, p)).toFixed(1) + '%' } as Record<string, string>
}

const ui = useUiStore()
const box = ref<WikiSchemaManifest | null>(null)
const showDetail = ref(false)
const advMode = ref(false)
const busy = ref(false)
const saved = ref(false)

// 高级模式：可编辑约束（同时镜像到 compile_advanced；基础字段不变）
const c = ref({
  summary_len: 160, tags_min: 1, tags_max: 5,
  key_points_min: 3, key_points_max: 8, aliases_max: 5, sections_max: 8,
})
const rows: { key: keyof typeof c.value; label: string; min: number; max: number; step: number }[] = [
  { key: 'summary_len', label: '摘要长度上限', min: 60, max: 600, step: 10 },
  { key: 'tags_min', label: '标签数量 · 最小', min: 0, max: 8, step: 1 },
  { key: 'tags_max', label: '标签数量 · 最大', min: 1, max: 12, step: 1 },
  { key: 'key_points_min', label: '要点数量 · 最小', min: 1, max: 8, step: 1 },
  { key: 'key_points_max', label: '要点数量 · 最大', min: 2, max: 12, step: 1 },
  { key: 'aliases_max', label: '别名数量上限', min: 1, max: 10, step: 1 },
  { key: 'sections_max', label: '小节数量上限', min: 1, max: 16, step: 1 },
]
const rangeOk = computed(() => c.value.tags_min <= c.value.tags_max && c.value.key_points_min <= c.value.key_points_max)

async function load() {
  try { box.value = await settingsApi.getWikiSchema() } catch { box.value = null }
  try {
    const r = await settingsApi.getCompile()
    if (r.compile_advanced) Object.assign(c.value, r.compile_advanced)
  } catch { /* 离线用默认 */ }
}
// T28⑦：保存提示定时器跟踪句柄（卸载时清除，防泄漏与无效写 ref）
let savedTimer: number | undefined
async function save() {
  if (busy.value || !rangeOk.value) return
  busy.value = true
  try {
    await settingsApi.putCompile({ compile_advanced: { ...c.value } })
    saved.value = true
    if (savedTimer) clearTimeout(savedTimer)
    savedTimer = window.setTimeout(() => (saved.value = false), 1600)
    box.value = await settingsApi.getWikiSchema()
  } catch { ui.toast('编译约束保存失败') }
  finally { busy.value = false }
}
onMounted(load)
onBeforeUnmount(() => { if (savedTimer) clearTimeout(savedTimer) })
</script>

<template>
  <div class="cs">
    <div class="sp-block">
      <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
        <span>编译 Schema（Raw→Wiki）</span>
        <button class="btn btn-ghost btn-sm" @click="showDetail = !showDetail">
          <Icon :name="showDetail ? 'close' : 'doc'" :size="12" />{{ showDetail ? '收起规则' : '查看完整规则' }}</button>
      </div>
      <transition name="fade">
        <div v-if="showDetail && box" class="schema-detail">
          <div class="sf-row head"><span>字段</span><span>类型</span><span>必填</span><span>约束</span></div>
          <div v-for="f in box.fields" :key="f.name" class="sf-row">
            <b>{{ f.name }}</b><i>{{ f.type }}</i>
            <span :class="{ req: f.required }">{{ f.required ? '必填' : '可选' }}</span>
            <small>{{ f.constraints }}</small>
          </div>
          <div class="schema-note"><b>frontmatter</b>：{{ box.frontmatter_rules }}</div>
          <details class="schema-example">
            <summary>示例词条 JSON</summary>
            <pre>{{ box.example }}</pre>
          </details>
        </div>
      </transition>
    </div>

    <div class="sp-block">
      <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
        <span>高级约束编辑</span>
        <button class="switch" :class="{ on: advMode }" @click="advMode = !advMode"><i></i></button>
      </div>
      <template v-if="advMode">
        <div class="adv-row" v-for="r in rows" :key="r.key">
          <span>{{ r.label }}</span>
          <input class="set-range" type="range" :min="r.min" :max="r.max" :step="r.step" v-model.number="c[r.key]" :style="rangeStyle(c[r.key], r.max, r.min)" />
          <b>{{ c[r.key] }}</b>
        </div>
        <div v-if="!rangeOk" class="range-warn">标签/要点的最小值不能大于最大值，请修正后保存。</div>
        <div class="set-row adv-save">
          <span class="set-hint">保存后即改即生效：摘要长度、标签/要点数量区间、别名与小节上限将约束 LLM 编译输出。</span>
          <button class="btn btn-primary btn-sm" :disabled="busy || !rangeOk" @click="save">
            <Icon name="check" :size="13" />{{ saved ? '已保存' : '保存约束' }}</button>
        </div>
      </template>
      <div v-else class="set-hint">开启「高级编辑」后可调整摘要长度、标签/要点数量上下限、别名上限与小节上限。默认值即可满足多数场景。</div>
    </div>
  </div>
</template>

<style scoped>
.schema-detail{display:flex;flex-direction:column;gap:4px;margin-top:8px}
.sf-row{display:grid;grid-template-columns:72px 88px 40px 1fr;gap:6px;align-items:center;padding:6px 8px;border-radius:7px;font-size:11px}
.sf-row.head{background:color-mix(in srgb,var(--brand) 8%,transparent);color:var(--brand);font-weight:700}
.sf-row b{color:var(--ink);font-weight:700}
.sf-row i{font-style:normal;color:var(--ink-2)}
.sf-row span.req{color:var(--brand)}
.sf-row small{color:var(--ink-3);line-height:1.4}
.schema-note{font-size:11px;color:var(--ink-2);margin-top:8px;background:rgba(30,32,50,.05);padding:8px;border-radius:8px;line-height:1.6}
.schema-example{margin-top:8px}
.schema-example summary{font-size:11px;cursor:pointer;color:var(--brand)}
.schema-example pre{font-size:10px;line-height:1.5;overflow:auto;background:rgba(30,32,50,.05);padding:8px;border-radius:8px;color:var(--ink)}
.adv-row{display:flex;align-items:center;gap:8px;margin-bottom:10px}
.adv-row span{font-size:11px;color:var(--ink-2);width:110px;flex-shrink:0}
.adv-row .set-range{flex:1}
.adv-row b{font-size:12px;color:var(--ink);min-width:30px;text-align:right}
.range-warn{font-size:11px;color:#D70040;margin:4px 0 8px}
.adv-save{align-items:center;justify-content:space-between}
.btn-sm{padding:6px 12px;font-size:11.5px;border-radius:8px}
.fade-enter-active,.fade-leave-active{transition:opacity var(--dur-fast)}
.fade-enter-from,.fade-leave-to{opacity:0}
</style>
