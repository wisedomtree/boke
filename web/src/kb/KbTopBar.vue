<script setup lang="ts">
// 知识库中栏「统一顶栏」：面包屑/计数 + 组内页签 + 搜索/排序/视图 + 组内动作。
// 为什么单独拆出来：原先 KbExplorer 自带 head+tools、收集另有标题描述块、wiki 另有 stats 与
// 子页签，三条不同的顶栏各写一套 → 高度/间距/交互都在漂移。现在三组共用这一条功能行，
// 列表体（KbExplorer）只渲染条目，标题类文字描述一律不进入顶栏。
import { computed } from 'vue'
import { REC_ALL, useKbStore, type BrowseSort } from '@/stores/kb'
import Icon from '@/components/Ui/Icon'

type WikiTab = 'read' | 'map'

const props = defineProps<{
  group: 'mine' | 'other' | 'wiki'
  // wiki 子页签由父级持有（它还要驱动阅读区/地图区），这里做受控展示
  wikiTab?: WikiTab
  mapAvailable?: boolean
  mapNodes?: number
  // wiki 进入词条阅读/地图/时间线时没有「文件浏览器」，隐藏面包屑与搜索工具
  browsable?: boolean
  // 详情态：第一枚按钮换成「返回」，把返回固定在全页最左上角（wiki 双栏时也成立）
  detail?: boolean
}>()
const emit = defineEmits<{
  (e: 'new'): void
  (e: 'upload'): void
  (e: 'web'): void
  (e: 'import'): void
  (e: 'back'): void
  (e: 'update:wikiTab', v: WikiTab): void
}>()

const kb = useKbStore()

const pref = computed(() => kb.browse[props.group])
const kw = computed(() => pref.value.q.trim())
// 浏览器工具只在「正在浏览文件夹列表」时有意义：
// mine/other 的顶栏本就只在浏览态渲染；wiki 由父级传入 browsable（阅读二级页时为 false）
const showBrowser = computed(() => props.group !== 'wiki' || props.browsable !== false)
// 地图/时间线没有条目列表，搜索/排序/视图一并隐藏，顶栏只留页签与导入
const showTools = computed(() => showBrowser.value && props.wikiTab !== 'map')

// 面包屑：记录只分「已发布 / 未发布 总览 / 未归类 / 具体文件夹」——两区即两种发布态
const folderLabel = computed(() => {
  if (props.group === 'mine') {
    const f = kb.recFolder
    if (f === REC_ALL) return kb.recState === 'priv' ? '未发布' : '已发布'
    if (!f) return '未归类'
    return kb.folders.find((x) => x.id === f)?.name || '文件夹'
  }
  const p = props.group === 'other' ? kb.collectFolder : kb.wikiFolder
  return p ? p.split('/').join(' / ') : '未归类'
})
const crumbs = computed(() => (props.group === 'mine'
  ? ['记录', folderLabel.value]
  : [props.group === 'other' ? '收集' : 'LLMwiki', folderLabel.value]))

// 时间线只在「已发布总览」下提供：草稿没有发布日，混进时间线会误导阅读节奏
const showTimeline = computed(() => props.group === 'mine' && kb.recState === 'pub')
// 离开已发布后 timeline 偏好仍在内存里：这里回落到列表，避免列表按钮无选中态
const view = computed(() => (props.group === 'mine' && kb.recState !== 'pub' && pref.value.view === 'timeline'
  ? 'list'
  : pref.value.view))

// 计数取 store 过滤后的结果：搜索/格式筛选生效时，数字与列表始终一致
const total = computed(() => (props.group === 'mine'
  ? kb.recFolderDocs.length
  : props.group === 'other' ? kb.collectFolderDocs.length : kb.wikiFolderDocs.length))

const sortOpts = computed<{ k: BrowseSort; t: string }[]>(() => {
  if (props.group === 'mine') return [{ k: 'time', t: '更新时间' }, { k: 'name', t: '名称' }]
  if (props.group === 'wiki') return [{ k: 'time', t: '更新时间' }, { k: 'name', t: '名称' }, { k: 'chunks', t: '分块数' }]
  return [{ k: 'name', t: '名称' }, { k: 'size', t: '大小' }]
})
// 格式筛选属于收集条目属性（不属于文件夹层级），放在顶栏比列表上方另起一行的胶囊更省空间
const collectFmts = computed(() => ['all', ...Array.from(new Set(kb.collects.map((c) => c.format))).sort()])

function setQ(v: string) { kb.setBrowseQ(props.group, v) }
function setSort(v: string) { kb.setBrowseSort(props.group, v as BrowseSort) }
</script>

<template>
  <div class="mid-top">
    <!-- 命令区（第64轮）：高频操作固定在最左，工具区（搜索/排序/视图）固定在右。
         同一栏只保留一个品牌实底主按钮，其余 ghost / icon，让「最左的实底按钮 = 当前最常用动作」。 -->
    <div class="mt-cmd">
      <button v-if="detail" class="back-btn" title="返回列表" @click="emit('back')">
        <Icon name="arrow-back" :size="13" />返回
      </button>
      <template v-else-if="group === 'mine'">
        <button class="btn btn-primary mt-act" @click="emit('new')">
          <Icon name="plus" :size="13" />新建
        </button>
      </template>
      <template v-else-if="group === 'other'">
        <button class="btn btn-primary mt-act" title="支持多选与拖拽" @click="emit('upload')">
          <Icon name="plus" :size="14" />上传
        </button>
        <button class="btn btn-ghost mt-act" title="收藏网页链接（web 类型）" @click="emit('web')">
          <Icon name="link" :size="14" />收藏 URL
        </button>
      </template>
      <button v-else class="btn btn-primary mt-act" title="导入 md / txt / pdf 到当前文件夹" @click="emit('import')">
        <Icon name="plus" :size="13" />导入
      </button>
    </div>
    <span v-if="detail || showBrowser || group === 'wiki'" class="mt-div"></span>

    <div v-if="showBrowser" class="mt-crumbs">
      <template v-for="(c, i) in crumbs" :key="c + i">
        <span v-if="i" class="mt-sep">/</span>
        <b :class="{ on: i === crumbs.length - 1 }">{{ c }}</b>
      </template>
      <span class="mt-count">{{ total }}</span>
    </div>

    <!-- wiki 页签：阅读 / 知识地图。
         位置必须锚在面包屑之后（两者在 read/map 下都存在且内容相同），不能靠右对齐：
         地图模式会隐藏搜索/排序/视图、且中栏会变宽，靠右对齐会让页签整组左右滑动（用户第60轮反馈）。 -->
    <div v-if="group === 'wiki'" class="mt-tabs">
      <button class="mt-tb" :class="{ active: wikiTab === 'read' }" @click="emit('update:wikiTab', 'read')">
        <Icon name="note" :size="12" />阅读
      </button>
      <button v-if="mapAvailable" class="mt-tb" :class="{ active: wikiTab === 'map' }" @click="emit('update:wikiTab', 'map')">
        <Icon name="kb" :size="12" />知识地图
        <span v-if="mapNodes" class="mt-tb-badge">{{ mapNodes }} 节点</span>
      </button>
    </div>

    <span class="mt-flex"></span>

    <div v-if="showTools" class="mt-search">
      <Icon name="search" :size="13" />
      <input class="mt-input" :value="pref.q" :placeholder="group === 'other' ? '搜索文件名' : '搜索名称 / 分类 / 标签'"
        @input="setQ(($event.target as HTMLInputElement).value)" />
      <button v-if="kw" class="mt-clear" title="清空搜索" @click="setQ('')"><Icon name="close" :size="11" /></button>
    </div>

    <select v-if="showTools && group === 'other'" class="mt-sel" :value="kb.collectFilter" title="按格式筛选"
      @change="kb.setCollectFilter(($event.target as HTMLSelectElement).value)">
      <option v-for="f in collectFmts" :key="f" :value="f">{{ f === 'all' ? '全部格式' : f.toUpperCase() }}</option>
    </select>

    <select v-if="showTools" class="mt-sel" :value="pref.sort" title="排序方式" @change="setSort(($event.target as HTMLSelectElement).value)">
      <option v-for="o in sortOpts" :key="o.k" :value="o.k">{{ o.t }}</option>
    </select>

    <div v-if="showTools" class="mt-view">
      <button class="mt-vbtn" :class="{ on: view === 'list' }" title="列表视图" @click="kb.setBrowseView(group, 'list')">
        <Icon name="list" :size="14" />
      </button>
      <button class="mt-vbtn" :class="{ on: view === 'grid' }" title="网格视图" @click="kb.setBrowseView(group, 'grid')">
        <Icon name="grid" :size="14" />
      </button>
      <!-- 已发布总览的第三种视图：按年月分组的发布时间线（用户第58轮要求） -->
      <button v-if="showTimeline" class="mt-vbtn" :class="{ on: view === 'timeline' }" title="时间线视图（按月份分组）"
        @click="kb.setBrowseView(group, 'timeline')">
        <Icon name="clock" :size="14" />
      </button>
    </div>

  </div>
</template>
