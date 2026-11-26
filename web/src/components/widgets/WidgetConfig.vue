<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import type { WidgetItem } from '@/stores/ui'
import { DEFAULT_TYPES } from './registry'
import MusicLibraryConfig from './MusicLibraryConfig.vue'

const props = defineProps<{ wid: WidgetItem }>()
const ui = useUiStore()

type Draft = Record<string, unknown> & {
  max?: number
  showCount?: boolean
  types?: { k: string; ico: string }[]
}
const draft = reactive<Draft>({})

watch(
  () => props.wid,
  (w) => {
    Object.keys(draft).forEach((k) => delete draft[k])
    Object.assign(draft, w.config ? JSON.parse(JSON.stringify(w.config)) : {})
    if (w.id === 'types' && !Array.isArray(draft.types)) draft.types = [...DEFAULT_TYPES].map((t) => ({ ...t }))
  },
  { immediate: true },
)

function addType() {
  const list = draft.types || (draft.types = [])
  list.push({ k: `形态${list.length}`, ico: '✦' })
}
function removeType(i: number) {
  draft.types?.splice(i, 1)
}
// 与已保存配置是否不同（用于顶部「保存/取消」的可用态）
const dirty = computed(() => JSON.stringify(draft) !== JSON.stringify(props.wid.config))
function save() {
  const w = props.wid
  w.config = JSON.parse(JSON.stringify(draft))
  ui.saveWidgets([...ui.pageWidgets])
  ui.toast('组件配置已保存')
}
function revert() {
  Object.keys(draft).forEach((k) => delete draft[k])
  Object.assign(draft, props.wid.config ? JSON.parse(JSON.stringify(props.wid.config)) : {})
  if (props.wid.id === 'types' && !Array.isArray(draft.types)) draft.types = [...DEFAULT_TYPES].map((t) => ({ ...t }))
}
defineExpose({ save, revert, dirty })
</script>

<template>
  <div class="wc">
    <!-- 内容形态：可编辑类型清单 -->
    <template v-if="wid.id === 'types'">
      <div class="wc-t">内容形态清单</div>
      <div class="wc-hint" style="margin-bottom:4px">决定「内容形态」栏显示的筛选项，可增删改，作用于真实文章的 `type` 字段。</div>
      <div v-for="(t, i) in draft.types || []" :key="i" class="wc-row">
        <input class="wc-ico" v-model="t.ico" maxlength="2" />
        <input class="wc-name" v-model="t.k" placeholder="形态名称（如 文章）" />
        <button class="icon-btn" title="删除" @click="removeType(i)"><Icon name="close" :size="13" /></button>
      </div>
      <button class="btn btn-ghost" style="padding:6px 12px;font-size:12px;width:100%;justify-content:center" @click="addType">
        <Icon name="plus" :size="13" />新增形态
      </button>
    </template>

    <!-- 分类 / 标签：显示上限与计数 -->
    <template v-else-if="wid.id === 'cats' || wid.id === 'tags'">
      <div class="wc-t">{{ wid.id === 'cats' ? '分类' : '标签' }}显示设置</div>
      <div class="wc-hint" style="margin-bottom:6px">
        数据来自公开文章{{ wid.id === 'cats' ? '的 category 字段' : '的 tags 字段' }}真实聚合，非写死。
      </div>
      <label class="fld"><span>最多显示{{ wid.id === 'cats' ? '分类' : '标签' }}数</span>
        <input v-model.number="draft.max" type="number" min="1" max="50" />
      </label>
      <div class="set-row" style="margin-top:8px">
        <span class="set-t">显示数量角标</span>
        <button class="switch" :class="{ on: !!draft.showCount }" @click="draft.showCount = !draft.showCount"><i></i></button>
      </div>
    </template>

    <!-- 最新发表：条数 -->
    <template v-else-if="wid.id === 'recent'">
      <div class="wc-t">最新发表</div>
      <label class="fld"><span>最多显示条数</span>
        <input v-model.number="draft.max" type="number" min="1" max="20" />
      </label>
    </template>

    <!-- 音乐播放器：左侧配置区挂音乐库管理（仅作者，独立组件） -->
    <MusicLibraryConfig v-else-if="wid.id === 'music'" />

    <!-- 其余：暂无更多配置 -->
    <div v-else class="wc-hint" style="padding:4px 0">
      「{{ wid.title }}」暂无更多可配置项，数据均来自知识库公开内容。
    </div>
  </div>
</template>

<style scoped>
.wc{display:flex;flex-direction:column;gap:8px}
.wc-t{font-size:13px;font-weight:800}
.wc-hint{font-size:11.5px;color:var(--ink-3);line-height:1.6}
.wc-row{display:flex;gap:6px;align-items:center}
.wc-ico{width:44px;text-align:center;border:1px solid rgba(30,32,50,.13);border-radius:8px;padding:6px 4px;font-size:14px;outline:none;background:var(--surface-3)}
.wc-ico:focus{border-color:var(--brand)}
.wc-name{flex:1;min-width:0;border:1px solid rgba(30,32,50,.13);border-radius:8px;padding:6px 10px;font-size:12.5px;outline:none;background:var(--surface-3);color:var(--ink)}
.wc-name:focus{border-color:var(--brand)}
</style>