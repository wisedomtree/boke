<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAccountStore } from '@/stores/account'
import WidgetBox from '@/components/widgets/WidgetBox.vue'
import Icon from '@/components/Ui/Icon'
import { buildBinaryEarth, drawBinaryEarth, type BinaryEarthPart } from '@/blog/binaryEarth'
import { RADII, DENSITIES } from '@/theme/tokens'

const ui = useUiStore()
const account = useAccountStore()

// 预览令牌直接取全局 RADII/DENSITIES（与实际渲染同源，保证缩略卡所见即所得）
const style = computed(() => ({
  '--pv-r': (RADII[ui.radius] || RADII.md).r,
  '--pv-gap': (DENSITIES[ui.density] || DENSITIES.comfy).gap,
}))
const title = computed(() => {
  const k: Record<string, string> = {
    personal: '个性化', account: '账号', ai: 'AI 设置',
    retrieve: '检索与生成', compile: '知识编译', blog: '博客配置',
  }
  return k[ui.settingsTab] || '设置'
})
// 预览窗框按当前配置分类取对应舞台形态
const winMode = computed<'blog' | 'kb'>(() =>
  ui.settingsTab === 'blog' ? 'blog' : ui.mode)
// 检索模式名/释义（与设置面板 retrievalModes 对应）
const modeMap: Record<string, { t: string; d: string }> = {
  fast: { t: '极速', d: '仅 Wiki · 快' },
  balanced: { t: '平衡', d: '级联 Wiki + 记录（推荐）' },
  quality: { t: '严谨', d: '双轨 + 交叉验证 · 准' },
}
const modeName = computed(() => modeMap[ui.aiRetrievalMode]?.t || '平衡')
const modeDesc = computed(() => modeMap[ui.aiRetrievalMode]?.d || '级联检索')
// 博客三栏宽度示意
const barPct = computed(() => {
  const cap = Math.max(1200, ui.cols.b_l + ui.cols.b_r + 240)
  const mid = (100 / cap) * (cap - ui.cols.b_l - ui.cols.b_r)
  return { l: (ui.cols.b_l / cap) * 100, m: mid, r: (ui.cols.b_r / cap) * 100 }
})
// 知识库左右栏宽度示意
const kbBar = computed(() => {
  const cap = Math.max(760, ui.cols.bl + ui.cols.br + 160)
  return { l: (ui.cols.bl / cap) * 100, m: (160 / cap) * 100, r: (ui.cols.br / cap) * 100 }
})
// 侧边栏实时排序预览：按当前页面方案（首页/详情/关于），左右两栏按 order 升序
const side = computed(() => ({
  left: ui.pageWidgets.filter((w) => w.slot === 'left' && w.enabled).sort((a, b) => a.order - b.order),
  right: ui.pageWidgets.filter((w) => w.slot === 'right' && w.enabled).sort((a, b) => a.order - b.order),
}))
// 左/右栏切换 + 按钮排序
const pvCol = ref<'left' | 'right'>('right')
// 在栏内按钮移动：idx 为当前下标，dir ±1；直接复用栏内重排逻辑
function moveCol(idx: number, dir: -1 | 1) {
  const to = idx + dir
  const col = side.value[pvCol.value]
  if (to < 0 || to >= col.length) return
  ui.reorderColumn(pvCol.value, idx, to)
}
const nameInitial = computed(() => {
  const n = (account.data?.name || '?').trim()
  return n ? n[0] : '?'
})
// AI 默认服务展示信息
const aiSvcMap: Record<string, { name: string; kind: string; bg: string; desc: string }> = {
  dsh: { name: 'DeepSeek Harness', kind: '本地', bg: 'linear-gradient(135deg,#0A84FF,#64D2FF)', desc: '本机 WebUI，经插件接入 Boke 后可对话检索。' },
  'deepseek-web': { name: 'DeepSeek 官网', kind: '网页', bg: 'linear-gradient(135deg,#FF9F0A,#FF375F)', desc: '右侧内嵌打开，用于免费澄清概念与聊天。' },
}
const aiSvc = computed(() => (ui.aiDefault === 'deepseek-web' ? aiSvcMap['deepseek-web'] : aiSvcMap.dsh))
const aiSvcName = computed(() => aiSvc.value.name)
const aiSvcKind = computed(() => aiSvc.value.kind)
const aiSvcBg = computed(() => aiSvc.value.bg)
const aiSvcDesc = computed(() => aiSvc.value.desc)
// 玻璃效果类型名（预览芯片展示当前选择）
const glassLabel = computed(() =>
  ui.glassType === 'solid' ? '实底' : ui.glassType === 'liquid' ? '液态玻璃' : '玻璃·磨砂')
// 字号缩略卡 Aa 预览：按当前档位缩放（视觉示意，非真实渲染字号）
const pvFsPx = computed(() => ({ xs: '8px', sm: '9px', md: '10px', lg: '11px', xl: '12px' } as const)[ui.fs])

// ============ 初始页 · 静态缩略卡（01 数字星球，颜色实时跟随主题/强调色） ============
const pvCvs = ref<HTMLCanvasElement | null>(null)
const pvAccent = ref('#5E5CE6')
const pvAccent2 = ref('#5AC8FA')
function pvSyncAccent() {
  const cs = getComputedStyle(document.documentElement)
  pvAccent.value = (cs.getPropertyValue('--brand') || '#5E5CE6').trim() || '#5E5CE6'
  pvAccent2.value = (cs.getPropertyValue('--brand-3') || '#5AC8FA').trim() || '#5AC8FA'
}
function drawEarthThumb() {
  const cv = pvCvs.value
  if (!cv) return
  const w = cv.clientWidth || 240
  const h = cv.clientHeight || 176
  const dpr = Math.min(2, window.devicePixelRatio || 1)
  cv.width = w * dpr
  cv.height = h * dpr
  const ctx = cv.getContext('2d')
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, w, h)
  const count = Math.round(160 + ui.heroFx * 4.2) // 密度随动效强度联动
  const parts = buildBinaryEarth(w, h, count)
  drawBinaryEarth(ctx, parts, w, h, 0, pvAccent.value, pvAccent2.value, ui.theme === 'dark' ? 'dark' : 'light', {
    centerX: w * 0.58,
    centerY: h * 0.46,
    radius: Math.min(w, h) * 0.30,
  })
}
watch(
  [() => ui.settingsTab, () => ui.accent, () => ui.theme, () => ui.heroFx],
  async () => {
    if (ui.settingsTab !== 'personal') return
    pvSyncAccent()
    await nextTick()
    drawEarthThumb()
  },
  { immediate: true },
)

// ============ 检索与生成：全流程流水线（按配置动态展示） ============
interface PipeStage {
  n: number
  t: string
  sub: string
  params: { k: string; v: string; on?: boolean }[]
  note: string
  accent?: boolean
}
const retrievePipeline = computed<PipeStage[]>(() => {
  const modeTag = modeMap[ui.aiRetrievalMode]
  return [
    {
      n: 1, t: '切分', sub: 'Chunking',
      params: [
        { k: '切片大小', v: String(ui.aiChunkSize) + ' 字符' },
        { k: '重叠长度', v: String(ui.aiChunkOverlap) + ' 字符' },
      ],
      note: '把长文档切成可检索的小块，相邻块保留重叠以维持上下文连续性。',
      accent: true,
    },
    {
      n: 2, t: '向量化', sub: 'Embedding',
      params: [
        { k: '向量模型', v: ui.aiEmbedModel },
        { k: '入库方式', v: '增量 · 实时' },
      ],
      note: '每个切片经嵌入模型转为向量并写入索引库，供语义召回。',
      accent: true,
    },
    {
      n: 3, t: 'Query 预处理', sub: 'Rewrite & Expand',
      params: [
        { k: '查询改写', v: ui.aiQueryRewrite ? '开' : '关', on: ui.aiQueryRewrite },
        { k: '系统提示词', v: 'BokeAgent 套用' },
      ],
      note: '对用户问题做同义/口语化改写，提升召回率；开启后自动生效。',
    },
    {
      n: 4, t: '检索', sub: 'Retrieval',
      params: [
        { k: '策略', v: (modeTag?.t || '平衡') + ' · ' + (modeTag?.d || '级联检索') },
        { k: 'Top-K', v: String(ui.aiTopK) + ' 条' },
        { k: '相似度阈值', v: ui.aiMinScore ? '≥ ' + ui.aiMinScore.toFixed(2) : '不过滤', on: !!ui.aiMinScore },
      ],
      note: (modeTag?.d || '）级联 Wiki 与记录') + (ui.aiRetrievalMode === 'fast' ? '，仅查询 Wiki 快速召回。' : '，按广度和精度组织召回。') + (ui.aiMinScore ? ' 低于阈值的低相关片段会被剔除，结果更精。' : ' 阈值关闭，保留所有相关度召回的片段。'),
      accent: true,
    },
    {
      n: 5, t: '增强 / 兜底', sub: 'Enhance & Fallback',
      params: [
        { k: '关联知识', v: ui.aiSchema.links === 'off' ? '关闭' : '自动' },
        { k: '无结果', v: '同义兜底 → 澄清追问' },
      ],
      note: '命中不足时用关联词扩展召回；未命中则引导用户澄清或联网澄清。',
    },
    {
      n: 6, t: '后处理', sub: 'Post-process',
      params: [
        { k: '答案摘要', v: '≤ ' + String(ui.aiSchema.summary_len) + ' 字' },
        { k: '采样温度', v: String(ui.aiTemperature) },
        { k: '引用来源', v: '附 sources 溯源' },
      ],
      note: '合并检索结果、生成结构化答案并附来源引用，最终流式返回。',
    },
  ]
})

// ============ 知识编译：Raw→Wiki→Schema 编译流水线 ============
const compilePipeline = computed<PipeStage[]>(() => [
  {
    n: 1, t: '素材', sub: 'Raw 记录/收集',
    params: [{ k: '来源', v: '记录 · 收集 · LLMwiki' }],
    note: '把发布「同时编译」或 AI 管理员挑选进入的文档作为编译输入。',
    accent: true,
  },
  {
    n: 2, t: '抽取', sub: 'Schema 字段',
    params: [
      { k: '标签', v: ui.aiSchema.tags === 'auto' ? '智能体自动' : ui.aiSchema.tags === 'frontmatter' ? '文档元数据' : '不生成' },
      { k: '关联', v: ui.aiSchema.links === 'off' ? '关闭' : '自动建立' },
    ],
    note: '按 Schema 抽取摘要、标签与关联规则，为整理成词条做准备。',
    accent: true,
  },
  {
    n: 3, t: '整理编目', sub: 'Raw → Wiki',
    params: [
      { k: '摘要长度', v: '≤ ' + String(ui.aiSchema.summary_len) + ' 字' },
      { k: '方式', v: 'Agent 编译' },
    ],
    note: '把分散素材改写整理为结构化词条，写入 LLMwiki 并登记整理日志（单一事实来源）。',
  },
  {
    n: 4, t: '权限门', sub: 'Write-back Gate',
    params: [{ k: 'Agent 写回', v: ui.aiAllowWrite ? '允许' : '禁止', on: ui.aiAllowWrite }],
    note: ui.aiAllowWrite
      ? '已授权：Agent 可把素材挑选进入/移出 LLMwiki，写回工具正常生效。'
      : '未授权：写回工具仅返回提示、零副作用，需先在「知识编译」中开启。',
  },
  {
    n: 5, t: '索引入库', sub: 'Index',
    params: [
      { k: '切片', v: String(ui.aiChunkSize) + ' / 重叠 ' + String(ui.aiChunkOverlap) },
      { k: '向量模型', v: ui.aiEmbedModel },
    ],
    note: '词条按当前切片与向量参数重建索引，供「检索与生成」流水线实时召回。',
    accent: true,
  },
])
</script>

<template>
  <div class="pv" :style="style" :data-theme="ui.theme">
    <div class="pv-head">
      <span class="pv-title">{{ title }}</span>
      <span class="pv-live"><span class="dot"></span>实时预览</span>
    </div>

    <!-- ============ 个性化：主题预览 ============ -->
    <template v-if="ui.settingsTab === 'personal'">
      <div class="pv-window">
        <div class="pv-top">
          <span class="pv-brand"></span>
          <i class="pv-cap"></i><i class="pv-cap sm"></i>
          <span class="pv-pill end"></span>
        </div>
        <div class="pv-grid">
          <i class="pv-side" :style="{ width: (ui.mode === 'kb' ? 26 : 22) + '%' }"></i>
          <div class="pv-mid">
            <b class="pv-mt" :style="{ width: (ui.mode === 'kb' ? 60 : 46) + '%' }"></b>
            <b class="pv-mt s" :style="{ width: (ui.mode === 'kb' ? 40 : 34) + '%' }"></b>
            <p class="pv-line"></p><p class="pv-line s"></p><p class="pv-line s"></p>
          </div>
          <i class="pv-side r"></i>
        </div>
      </div>

      <div class="pv-block">
        <div class="pv-bt">初始页 · 01 数字星球</div>
        <canvas ref="pvCvs" class="pv-earth"
          :style="{ background: ui.theme === 'dark' ? '#0b0d16' : '#F6F5F1' }"
          aria-hidden="true"></canvas>
        <div class="pv-caption" style="padding:0">由 01 数字组成星球，滚动/回车后迸发成银河系。颜色实时跟随强调色与主题。</div>
      </div>

      <div class="pv-block">
        <div class="pv-bt">配色与形态</div>
        <div class="pv-acc">
          <span v-for="a in ['violet','sky','emerald','rose','amber']" :key="a" class="pv-accd"
            :class="{ on: ui.accent === a }"></span>
          <span class="pv-fs" :style="{ fontSize: pvFsPx }">Aa</span>
        </div>
        <div class="pv-chips">
          <span class="pv-chip">{{ ui.radius === 'sm' ? '圆润' : ui.radius === 'lg' ? '饱满' : '标准' }}圆角</span>
          <span class="pv-chip">{{ ui.density === 'cozy' ? '紧凑' : ui.density === 'loose' ? '宽松' : '舒适' }}密度</span>
          <span class="pv-chip">{{ glassLabel }}</span>
          <span class="pv-chip">内容面 {{ ui.l2Opacity }}%</span>
          <span class="pv-chip">顶栏 {{ ui.glass }}%</span>
        </div>
      </div>

      <div class="pv-block">
        <div class="pv-bt">背景氛围</div>
        <div class="pv-bgbar"><i :style="{ width: ui.bgStrength + '%' }"></i></div>
        <div class="pv-caption">{{ ui.bgImage ? '壁纸已应用 · 不透明度 ' + ui.bgImageOpacity + '%' : (ui.bgEffect === 'on' ? '光斑动效：随背景漂移' : '背景动效：关闭（更节能）') }}</div>
      </div>

      <!-- 个性化内并入：知识库布局 -->
      <div class="pv-block" style="border-top:2px solid var(--line);padding-top:12px">
        <div class="pv-bt">知识库布局</div>
        <div class="pv-window">
          <div class="pv-top">
            <span class="pv-brand"></span>
            <i class="pv-cap"></i><i class="pv-cap sm"></i>
            <span class="pv-pill end"></span>
          </div>
          <div class="pv-grid">
            <i class="pv-side" style="width:26%"></i>
            <div class="pv-mid">
              <b class="pv-mt" style="width:60%"></b>
              <b class="pv-mt s" style="width:40%"></b>
              <p class="pv-line"></p><p class="pv-line s"></p><p class="pv-line s"></p>
            </div>
            <i class="pv-side r"></i>
          </div>
        </div>
        <div class="pv-bar" style="margin-top:10px">
          <span class="pv-seg" :style="`width:${kbBar.l}%`"><i class="pv-txt">左 {{ ui.cols.bl }}</i></span>
          <span class="pv-seg mid" :style="`width:${kbBar.m}%`"></span>
          <span class="pv-seg" :style="`width:${kbBar.r}%`"><i class="pv-txt">右 {{ ui.cols.br }}</i></span>
        </div>
        <div class="pv-caption" style="padding:0">知识库左右栏默认对称 {{ ui.cols.bl }}px / {{ ui.cols.br }}px，也可在界面拖拽调整。</div>
      </div>
    </template>

    <!-- ============ 账号：博客名片卡预览 ============ -->
    <template v-else-if="ui.settingsTab === 'account'">
      <div class="pv-card" v-if="account.data">
        <div class="pv-card-ava" :data-style="account.data?.avatar_style || 'ring'">
          <img v-if="account.hasAvatar" :src="account.avatarUrl" alt="avatar" />
          <span v-else class="pv-card-face">{{ nameInitial }}</span>
        </div>
        <div class="pv-card-name">{{ account.data.name || '你的名字' }}</div>
        <div class="pv-card-bio">{{ account.data.bio || '在这里写下你的简介…' }}</div>
        <div class="pv-card-social">
          <span v-for="l in account.links.filter(x => x.show && !!x.url)" :key="l.id" class="pv-sico on">
            <Icon :name="(['github','rss','mail'].includes(l.id) ? l.id : 'link') as 'github'" :size="12" />
          </span>
        </div>
      </div>
      <div v-else class="pv-hint">此名片显示在博客首页左栏顶部（头像/名称/简介/社交链接）。</div>
    </template>

    <!-- ============ AI 设置：三块概览 ============ -->
    <template v-else-if="ui.settingsTab === 'ai'">
      <div class="pv-block">
        <div class="pv-bt">Boke Agent</div>
        <div class="pv-ai-row"><b>Temperature</b><em>{{ ui.aiTemperature }}</em></div>
        <div class="pv-ai-row"><b>API Key</b><em>{{ ui.apiKeys.length ? ui.apiKeysEnabled.length + ' 个启用' : '未配置' }}</em></div>
        <div class="pv-ai-row"><b>切片</b><em>{{ ui.aiChunkSize }} / 重叠 {{ ui.aiChunkOverlap }}</em></div>
        <div class="pv-ai-row"><b>向量模型</b><em>{{ ui.aiEmbedModel }}</em></div>
        <div class="pv-ai-row"><b>编译 Schema</b><em>摘要 {{ ui.aiSchema.summary_len }} · {{ ui.aiSchema.tags }} · {{ ui.aiSchema.links }}</em></div>
      </div>

      <div class="pv-block">
        <div class="pv-bt">DeepSeek 官网</div>
        <div class="pv-ai-svc">
          <span class="pv-ai-dot" style="background:linear-gradient(135deg,#FF9F0A,#FF375F)"></span>
          <span class="pv-ai-t">内嵌可交互 <i>扫码登录</i></span>
        </div>
        <div class="pv-caption" style="padding:0;padding-top:4px">Electron 下以独立浏览器上下文承载官网，可完成扫码登录，登录态可清理。</div>
      </div>

      <div class="pv-block">
        <div class="pv-bt">DeepSeek Harness</div>
        <div class="pv-ai-svc">
          <span class="pv-ai-dot" style="background:linear-gradient(135deg,#0A84FF,#64D2FF)"></span>
          <span class="pv-ai-t">连通性检测 <i>{{ ui.aiHarnessUrl }}</i></span>
        </div>
        <div class="pv-caption" style="padding:0;padding-top:4px">经「接入 Boke」插件联通知识库后可用于对话检索；DSH 插件桥为后续迭代。</div>
      </div>
    </template>

    <!-- ============ 博客配置：三栏 / 侧栏排序实时预览 ============ -->
    <template v-else-if="ui.settingsTab === 'blog'">
      <!-- 侧边栏管理子项：右栏实时显示博客侧栏 + 拖拽排序 -->
      <template v-if="ui.blogTab === 'sidebar'">
        <div class="pv-colsel">
          <button class="pv-colbtn" :class="{ active: pvCol === 'left' }" @click="pvCol = 'left'">左栏</button>
          <button class="pv-colbtn" :class="{ active: pvCol === 'right' }" @click="pvCol = 'right'">右栏</button>
        </div>
        <div class="pv-sidelist">
          <div v-for="(w, i) in side[pvCol]" :key="w.id" class="pv-rcard">
            <span class="pv-grip">⠿</span>
            <div class="pv-rbody"><WidgetBox :wid="w" /></div>
            <span class="pv-arrows">
              <button class="pv-rbtn" :disabled="i === 0" title="上移" @click="moveCol(i, -1)"><Icon name="arrow-back" :size="11" /></button>
              <button class="pv-rbtn" :disabled="i === side[pvCol].length - 1" title="下移" @click="moveCol(i, 1)"><Icon name="arrow-r" :size="11" /></button>
            </span>
          </div>
          <div v-if="!side[pvCol].length" class="pv-cempty">{{ pvCol === 'left' ? '左' : '右' }}栏暂无启用组件</div>
        </div>
      </template>

      <!-- 其余博客子项：三栏舞台宽度 -->
      <template v-else>
        <div class="pv-window">
          <div class="pv-top">
            <span class="pv-brand"></span>
            <i class="pv-cap"></i><i class="pv-cap sm"></i>
            <span class="pv-pill end"></span>
          </div>
          <div class="pv-grid">
            <i class="pv-side" style="width:22%"></i>
            <div class="pv-mid">
              <b class="pv-mt" style="width:46%"></b>
              <b class="pv-mt s" style="width:34%"></b>
              <p class="pv-line"></p><p class="pv-line s"></p><p class="pv-line s"></p>
            </div>
            <i class="pv-side r"></i>
          </div>
        </div>
        <div class="pv-block">
          <div class="pv-bt">博客三栏宽度</div>
          <div class="pv-bar">
            <span class="pv-seg" :style="`width:${barPct.l}%`"><i class="pv-txt">{{ ui.cols.b_l }}</i></span>
            <span class="pv-seg mid" :style="`width:${barPct.m}%`"><i class="pv-txt"></i></span>
            <span class="pv-seg" :style="`width:${barPct.r}%`"><i class="pv-txt">{{ ui.cols.b_r }}</i></span>
          </div>
          <div class="pv-caption" style="padding:0">总宽上限 {{ ui.blogCap }}px · {{ ui.showCats ? '分类开' : '分类关' }} / {{ ui.showTags ? '标签开' : '标签关' }}</div>
        </div>
      </template>
    </template>

    <!-- ============ 检索与生成：全流程流水线预览（按配置动态展示） ============ -->
    <template v-else-if="ui.settingsTab === 'retrieve'">
      <div class="pv-brief">
        <div class="pv-brief-l">
          <span class="pv-modesel">{{ modeName }}</span>
          <span class="pv-brief-d">{{ modeDesc }}</span>
        </div>
        <div class="pv-brief-r">
          <Icon name="check" :size="11" />配置即改即生效
        </div>
      </div>

      <div class="pipe">
        <div v-for="(st, i) in retrievePipeline" :key="st.n" class="pipe-stage" :class="{ alt: !st.accent }">
          <div class="pipe-rail">
            <div class="pipe-node" :class="{ hot: st.accent }">{{ st.n }}</div>
            <div v-if="i < retrievePipeline.length - 1" class="pipe-link">
              <Icon name="arrow-r" :size="12" />
            </div>
          </div>
          <div class="pipe-card">
            <div class="pipe-head">
              <span class="pipe-title">{{ st.t }}</span>
              <span class="pipe-sub">{{ st.sub }}</span>
            </div>
            <div class="pipe-params">
              <span v-for="p in st.params" :key="p.k" class="pipe-param" :class="{ on: p.on }">
                <b>{{ p.k }}</b><em>{{ p.v }}</em>
              </span>
            </div>
            <p class="pipe-note">{{ st.note }}</p>
          </div>
        </div>
      </div>
    </template>

    <!-- ============ 知识编译：Raw→Wiki→Schema 编译流水线预览 ============ -->
    <template v-else-if="ui.settingsTab === 'compile'">
      <div class="pv-brief">
        <div class="pv-brief-l">
          <span class="pv-modesel">编译流水线</span>
          <span class="pv-brief-d">素材 → 抽取 → 整理 → 权限 → 索引</span>
        </div>
        <div class="pv-brief-r">
          <Icon name="check" :size="11" />写{{ ui.aiAllowWrite ? '已授权' : '未授权' }}
        </div>
      </div>

      <div class="pipe">
        <div v-for="(st, i) in compilePipeline" :key="st.n" class="pipe-stage" :class="{ alt: !st.accent }">
          <div class="pipe-rail">
            <div class="pipe-node" :class="{ hot: st.accent }">{{ st.n }}</div>
            <div v-if="i < compilePipeline.length - 1" class="pipe-link">
              <Icon name="arrow-r" :size="12" />
            </div>
          </div>
          <div class="pipe-card">
            <div class="pipe-head">
              <span class="pipe-title">{{ st.t }}</span>
              <span class="pipe-sub">{{ st.sub }}</span>
            </div>
            <div class="pipe-params">
              <span v-for="p in st.params" :key="p.k" class="pipe-param" :class="{ on: p.on }">
                <b>{{ p.k }}</b><em>{{ p.v }}</em>
              </span>
            </div>
            <p class="pipe-note">{{ st.note }}</p>
          </div>
        </div>
      </div>

      <div class="pv-compile-foot">
        <div class="pv-stat" style="flex:1">
          <b>{{ ui.editorAiTools ? '开' : '关' }}</b><span>编辑器工具</span>
        </div>
        <div class="pv-stat" style="flex:1">
          <b>{{ ui.aiAllowWrite ? '开' : '关' }}</b><span>写回权限</span>
        </div>
        <div class="pv-stat" style="flex:1">
          <b>{{ ui.aiSchema.tags }}</b><span>标签方式</span>
        </div>
      </div>
    </template>

    <!-- 最下提示 -->
    <div class="pv-foot">
      <Icon name="check" :size="12" />配置即时生效，点其他选项卡可返回
    </div>
  </div>
</template>

<style scoped>
.pv{display:flex;flex-direction:column;gap:12px;min-height:0}
.pv-head{display:flex;align-items:center;justify-content:space-between}
.pv-title{font-size:14px;font-weight:800}
.pv-live{display:flex;align-items:center;gap:5px;font-size:10px;color:var(--ink-3)}
.pv-live .dot{width:6px;height:6px;border-radius:50%;background:var(--mint);box-shadow:0 0 0 3px rgba(48,209,88,.18)}
.pv-window{background:rgba(30,32,50,.035);border:1px solid var(--line);border-radius:calc(var(--pv-r));padding:10px}
.pv-top{display:flex;align-items:center;gap:5px;margin-bottom:8px}
.pv-brand{width:14px;height:14px;border-radius:5px;background:linear-gradient(135deg,var(--brand),var(--brand-2))}
.pv-cap{width:34%;height:6px;border-radius:3px;background:rgba(30,32,50,.12)}
.pv-cap.sm{width:16%}
.pv-pill{width:24px;height:10px;border-radius:99px;background:var(--brand);margin-left:auto}
.pv-pill.end{width:10px;height:10px;border-radius:50%;background:rgba(30,32,50,.14)}
.pv-grid{display:flex;gap:8px;height:64px}
.pv-side{background:var(--paper);border:1px solid var(--line);border-radius:calc(var(--pv-r) - 4px);flex-shrink:0;box-shadow:0 2px 6px -2px rgba(31,35,60,.12)}
.pv-side.r{margin-left:auto}
.pv-mid{flex:1;min-width:0;background:var(--paper);border:1px solid var(--line);border-radius:calc(var(--pv-r) - 4px);padding:8px;box-shadow:0 2px 6px -2px rgba(31,35,60,.12)}
.pv-mt{display:block;height:7px;border-radius:3px;background:var(--brand);margin-bottom:6px}
.pv-mt.s{background:var(--brand-3);width:40%!important}
.pv-line{height:5px;border-radius:3px;background:rgba(30,32,50,.09);margin:5px 0}
.pv-line.s{width:84%}
.pv-block{background:rgba(30,32,50,.035);border:1px solid var(--line);border-radius:calc(var(--pv-r) - 4px);padding:10px 12px;display:flex;flex-direction:column;gap:8px}
.pv-bt{font-size:10.5px;font-weight:700;color:var(--ink-3)}
.pv-bar{display:flex;gap:3px;height:16px;align-items:stretch}
.pv-seg{border-radius:4px;background:var(--paper);border:1px solid var(--line);display:flex;align-items:center;justify-content:center;position:relative;overflow:hidden}
.pv-seg.mid{background:linear-gradient(180deg,var(--brand),var(--brand-2));border:none;min-width:60px}
.pv-txt{font-size:9px;color:var(--ink-3);font-style:normal;white-space:nowrap}
.pv-seg.mid .pv-txt{color:#fff}
.pv-acc{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pv-accd{width:14px;height:14px;border-radius:50%;opacity:.35;background:var(--brand)}
.pv-accd.on{opacity:1;box-shadow:0 0 0 3px rgba(94,92,230,.22)}
.pv-accd:first-child{background:#5E5CE6}
.pv-accd:nth-child(2){background:#0A84FF}
.pv-accd:nth-child(3){background:#30D158}
.pv-accd:nth-child(4){background:#FF375F}
.pv-accd:nth-child(5){background:#FF9F0A}
.pv-fs{margin-left:auto;font-weight:800;color:var(--ink)}
.pv-chips{display:flex;gap:6px;flex-wrap:wrap}
.pv-chip{font-size:9.5px;color:var(--ink-2);background:rgba(30,32,50,.06);padding:3px 8px;border-radius:99px}
.pv-bgbar{height:7px;border-radius:99px;background:rgba(30,32,50,.08);overflow:hidden}
.pv-bgbar i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,var(--brand),var(--brand-2));transition:width var(--dur-fast)}
.pv-caption{font-size:10.5px;color:var(--ink-3);line-height:1.55;padding:0 2px}
/* 初始页静态缩略卡 */
.pv-earth{width:100%;height:176px;display:block;border-radius:calc(var(--pv-r) - 4px);border:1px solid var(--line)}
.pv-hint{font-size:11px;color:var(--ink-3);line-height:1.7;background:rgba(30,32,50,.035);border:1px dashed var(--line);border-radius:calc(var(--pv-r) - 4px);padding:14px}
/* 名片预览 */
.pv-card{display:flex;flex-direction:column;align-items:center;gap:6px;text-align:center;background:var(--paper);border:1px solid var(--line);border-radius:calc(var(--pv-r) - 2px);box-shadow:0 12px 28px -16px rgba(31,35,60,.35);padding:22px 16px}
.pv-card-ava{width:54px;height:54px;border-radius:18px;overflow:hidden;flex-shrink:0;background:conic-gradient(from 210deg,#FF9F0A,#FF375F,#8E7BFF,#5AC8FA,#FF9F0A);padding:3px}
.pv-card-ava[data-style="none"]{background:transparent;padding:0}
.pv-card-ava[data-style="none"] img{width:100%;height:100%;border-radius:18px}
.pv-card-ava[data-style="accent"]{background:var(--brand)}
.pv-card-ava[data-style="gradient"]{background:linear-gradient(135deg,var(--brand),#FF375F)}
.pv-card-ava img,.pv-card-face{width:100%;height:100%;border-radius:15px;display:block;object-fit:cover}
.pv-card-face{background:var(--paper);display:grid;place-items:center;font-size:22px;font-weight:800;color:var(--brand)}
.pv-card-name{font-size:14px;font-weight:800;color:var(--ink)}
.pv-card-bio{font-size:10.5px;color:var(--ink-3);line-height:1.5;max-width:200px}
.pv-card-social{display:flex;gap:6px;margin-top:4px}
.pv-sico{width:24px;height:24px;border-radius:8px;display:grid;place-items:center;color:var(--ink-3);background:rgba(30,32,50,.05)}
.pv-sico.on{color:#fff;background:linear-gradient(135deg,var(--brand),var(--brand-2))}
/* API 统计 */
.pv-stats{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px}
.pv-stat{display:flex;flex-direction:column;align-items:center;gap:2px;background:var(--paper);border:1px solid var(--line);border-radius:calc(var(--pv-r) - 4px);padding:10px 4px;box-shadow:0 3px 10px -5px rgba(31,35,60,.25)}
.pv-stat b{font-size:13px;font-weight:800;color:var(--brand)}
.pv-stat span{font-size:9.5px;color:var(--ink-3)}
.pv-log{display:flex;flex-direction:column;gap:6px}
.pv-log-row{display:flex;align-items:center;gap:7px;padding:5px 8px;border-radius:8px;background:rgba(255,255,255,.55)}
.pv-lok{width:7px;height:7px;border-radius:50%;background:var(--mint);flex-shrink:0}
.pv-lok.bad{background:#FF9F0A}
.pv-ltx{font-size:10px;color:var(--ink-2);display:flex;flex-direction:column;gap:1px;line-height:1.3;min-width:0}
.pv-ltx b{font-weight:700;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pv-ltx i{font-style:normal;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* 侧边栏实时预览（选栏 + 真组件 + 按钮排序，无容器） */
.pv-colsel{display:flex;gap:4px;padding:3px;border-radius:12px;background:rgba(30,32,50,.05);border:1px solid rgba(30,32,50,.06)}
.pv-colbtn{flex:1;padding:7px 0;border-radius:9px;font-size:12px;font-weight:700;color:var(--ink-2);background:transparent;border:none;cursor:pointer;transition:all var(--dur-fast)}
.pv-colbtn.active{background:var(--paper);color:var(--brand);box-shadow:0 2px 8px -2px rgba(31,35,60,.25)}
.pv-sidelist{display:flex;flex-direction:column;gap:10px;margin-top:12px}
.pv-rcard{position:relative;display:flex;gap:8px;padding:10px;border:1px solid var(--line);border-radius:10px;background:var(--paper);transition:all var(--dur-fast);box-shadow:var(--sh-card)}
.pv-grip{flex-shrink:0;width:14px;color:var(--ink-3);font-size:13px;line-height:28px;user-select:none}
.pv-rbody{flex:1;min-width:0}
.pv-arrows{display:flex;flex-direction:column;gap:3px;flex-shrink:0}
.pv-rbtn{width:22px;height:22px;display:grid;place-items:center;border-radius:7px;border:1px solid var(--line);background:transparent;color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.pv-rbtn svg{width:11px;height:11px}
.pv-rbtn:hover:not(:disabled){color:var(--brand);border-color:rgba(94,92,230,.35);background:rgba(94,92,230,.08)}
.pv-rbtn:disabled{opacity:.3;cursor:default}
.pv-cempty{font-size:10px;color:var(--ink-3);padding:12px 2px;text-align:center}
.pv-foot{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--mint);font-weight:600}
/* AI 设置预览 */
.pv-ai-svc{display:flex;align-items:center;gap:9px;padding:9px 11px;border:1px solid var(--line);border-radius:calc(var(--pv-r) - 4px);background:var(--paper)}
.pv-ai-dot{width:24px;height:24px;border-radius:8px;flex-shrink:0}
.pv-ai-t{font-size:12.5px;font-weight:800;color:var(--ink);display:flex;align-items:center;gap:6px}
.pv-ai-t i{font-style:normal;font-size:9.5px;font-weight:700;color:var(--brand);background:rgba(94,92,230,.12);padding:1px 7px;border-radius:99px}
.pv-ai-row{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 4px;border-bottom:1px dashed var(--line);font-size:12px}
.pv-ai-row:last-child{border-bottom:none}
.pv-ai-row b{color:var(--ink);font-weight:700}
.pv-ai-row em{font-style:normal;color:var(--ink-3);font-size:10.5px;max-width:58%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pv-ai-tools{display:flex;align-items:center;gap:6px;font-size:12px;font-weight:600;color:var(--ink-2)}
.pv-ai-tools svg{width:12px;height:12px}
.pv-onoff{margin-left:auto;font-size:10px;font-weight:800;color:var(--ink-3);background:rgba(30,32,50,.07);padding:2px 9px;border-radius:99px}
.pv-onoff.on{color:#fff;background:var(--brand)}
/* 检索与生成 · 全流程流水线 */
.pv-brief{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:10px 12px;background:rgba(94,92,230,.08);border:1px solid rgba(94,92,230,.18);border-radius:calc(var(--pv-r) - 4px)}
.pv-brief-l{display:flex;align-items:center;gap:7px;min-width:0}
.pv-modesel{font-size:12px;font-weight:800;color:var(--brand);background:linear-gradient(135deg,var(--brand-2),var(--brand));color:#fff;padding:3px 10px;border-radius:99px;flex-shrink:0}
.pv-brief-d{font-size:10.5px;color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pv-brief-r{display:flex;align-items:center;gap:4px;font-size:10px;font-weight:700;color:var(--mint);flex-shrink:0}
.pipe{display:flex;flex-direction:column;gap:6px;max-height:100%;overflow:auto}
.pipe-stage{display:flex;gap:9px}
.pipe-rail{display:flex;flex-direction:column;align-items:center;flex-shrink:0;width:22px}
.pipe-node{width:20px;height:20px;border-radius:7px;display:grid;place-items:center;font-size:10.5px;font-weight:800;color:var(--ink-2);background:rgba(30,32,50,.08);outline:1px solid var(--line)}
.pipe-node.hot{color:#fff;background:var(--brand);outline:none;box-shadow:0 4px 10px -2px rgba(94,92,230,.5)}
.pipe-link{flex:1;display:grid;place-items:center;color:var(--ink-3);width:14px;border-left:1.5px dashed rgba(30,32,50,.18)}
.pipe-link svg{transform:translateY(1px) rotate(90deg);width:11px;height:11px}
.pipe-card{flex:1;min-width:0;display:flex;flex-direction:column;gap:6px;padding:8px 11px;border:1px solid var(--line);border-radius:10px;background:var(--paper);box-shadow:0 2px 8px -4px rgba(31,35,60,.28)}
.pipe-head{display:flex;align-items:baseline;gap:7px}
.pipe-title{font-size:12px;font-weight:800;color:var(--ink)}
.pipe-sub{font-size:9px;font-weight:700;color:var(--brand);letter-spacing:.2px;text-transform:uppercase}
.pipe-params{display:flex;flex-wrap:wrap;gap:5px}
.pipe-param{display:inline-flex;align-items:center;gap:5px;font-size:9.5px;padding:2px 8px;border-radius:99px;background:rgba(30,32,50,.05);color:var(--ink-2)}
.pipe-param b{font-weight:700;color:var(--ink-3)}
.pipe-param em{font-style:normal;font-weight:700;color:var(--ink)}
.pipe-param.on{background:rgba(48,209,88,.12);color:#1a9b3e}
.pipe-param.on em{color:#137a32}
.pipe-note{margin:0;font-size:10px;color:var(--ink-3);line-height:1.5}
.pv-compile-foot{display:flex;gap:8px}
.pv-compile-foot .pv-stat{box-shadow:none}
</style>
