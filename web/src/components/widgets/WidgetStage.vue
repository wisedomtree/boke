<script setup lang="ts">
// 组件统一弹窗容器（第29轮需求② + 第46~49轮迭代 + 详情态框架 P1 §11）：
// 所有组件共用同一弹出体验——玻璃遮罩 + 同一张卡片 + 关闭；ESC / 遮罩 / 关闭键均可退出。
// 详情态框架（v1.1）与旧实现的差异：
// - 不再用 zoom 整体缩放内容，改为 .wstage-body 容器查询 + 13px 基准栅格（放大 = 换一层信息）；
// - 窗口尺寸按 layout 记忆（dashboard/split/list 三键），不再所有组件共用一个键；
// - 最小化改 v-show 保活：DOM、滚动位置、已取数据都不丢；
// - ESC 逐层退出：最小化 → 恢复；全屏 → 窗口；窗口 → 关闭；
// - 焦点：打开时记录来源、关闭后归还，面板内 Tab 循环。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import Icon from '@/components/Ui/Icon'
import MusicStage from './MusicStage.vue'
import { resolveDetail, widgetDef } from './registry'
import { useLayerGlass } from '@/composables/useL2Glass'
import type { WidgetItem } from '@/stores/ui'

const ui = useUiStore()
const blog = useBlogStore()

// 弹窗内渲染的组件定义
const def = computed(() => (ui.widgetPopup ? widgetDef(ui.widgetPopup) : undefined))
// 详情元数据：layout 决定外壳栅格与默认/最小尺寸；未声明 detail 的组件沿用旧基线（880×620）
const detail = computed(() => resolveDetail(ui.widgetPopup))
// 弹窗内组件的 wid：优先复用当前页面方案里的真实配置（作者层自定义不丢失），缺省按 registry 默认值合成
const wid = computed<WidgetItem | null>(() => {
  const id = ui.widgetPopup
  if (!id) return null
  const found = ui.widgets.find((w) => w.id === id && w.page === ui.widgetPage)
  if (found) return found
  const d = def.value
  if (!d) return null
  return { id: d.id, type: d.type, title: d.title, slot: d.slot, page: ui.widgetPage, enabled: true, order: 0, config: d.defaultConfig ? { ...d.defaultConfig } : {} }
})

// ---- 图层4 折射玻璃（默认关，可选开）：作用于弹窗卡片（与顶栏/区域面共用同一组合式函数）----
const cardRef = ref<HTMLElement | null>(null)
useLayerGlass(cardRef, 'l4')

const isMusic = computed(() => ui.widgetPopup === 'music')
// 墨黑舞台（第48轮用户第6点）：舞台铺满整张卡片后，右上按钮落在黑底上，
// 沿用浅色纸面的深色字会几乎看不见；这里把卡片标记出来，供 CSS 换成浅色玻璃按钮。
const inkMusic = computed(() => isMusic.value && ui.fx.stageEnv === 'ink')

// 第47轮（用户第2点）：控制按钮统一收为 3 个——最小化 / 全屏(窗口) / 关闭。
// 最小化 = 收成右下角的一枚胶囊（保持播放与状态），点击胶囊原样恢复；不是「关闭」的别名。
const mini = ref(false)

// ---- 尺寸：按 layout 记忆（§11.2.3）----
// dashboard 与 list 的最佳尺寸差异很大，共用一键会让列表被撑成大片空白。
const LEGACY_SIZE_KEY = 'boke.widgetstage.size.v1'
const sizeKeyFor = (layout: string): string => `boke.widgetstage.size.v2.${layout}`

function clampSize(w: number, h: number): { w: number; h: number } {
  const min = detail.value.minSize
  const maxW = Math.max(min.w, window.innerWidth - 32)
  const maxH = Math.max(min.h, window.innerHeight - 32)
  return {
    w: Math.min(Math.max(w, min.w), maxW),
    h: Math.min(Math.max(h, min.h), maxH),
  }
}
function parseSize(raw: string | null): { w: number; h: number } | null {
  if (!raw) return null
  try {
    const v = JSON.parse(raw) as { w?: number; h?: number }
    return typeof v.w === 'number' && typeof v.h === 'number' ? { w: v.w, h: v.h } : null
  } catch { return null } // 存储损坏 → 当作没有记忆
}
function readSaved(key: string): { w: number; h: number } | null {
  try { return parseSize(localStorage.getItem(key)) } catch { return null } // 隐私模式禁用存储
}
// 读取顺序：新键 → 旧键（一次性迁移）→ layout 默认尺寸
function loadSize(): { w: number; h: number } {
  const d = detail.value
  const fresh = readSaved(sizeKeyFor(d.layout))
  if (fresh) return clampSize(fresh.w, fresh.h)
  const legacy = readSaved(LEGACY_SIZE_KEY)
  if (legacy) return clampSize(legacy.w, legacy.h)
  return clampSize(d.defaultSize.w, d.defaultSize.h)
}
const winSize = ref(loadSize())
// 全屏模式不持久化：每次打开都从「记住的窗口尺寸」开始
const full = ref(false)
const cardStyle = computed(() => (full.value ? undefined : { width: winSize.value.w + 'px', height: winSize.value.h + 'px' }))

let saveTimer = 0
function persistSize(): void {
  window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => {
    try { localStorage.setItem(sizeKeyFor(detail.value.layout), JSON.stringify(winSize.value)) } catch { /* 忽略 */ }
  }, 280)
}

// ---- 右下角拖拽缩放（不用 CSS resize：它不写回内联尺寸，状态一更新就会「弹回」）----
let rs: { x: number; y: number; w: number; h: number } | null = null
function onResizeMove(e: PointerEvent): void {
  if (!rs) return
  winSize.value = clampSize(rs.w + (e.clientX - rs.x), rs.h + (e.clientY - rs.y))
}
function onResizeEnd(): void {
  if (!rs) return
  rs = null
  window.removeEventListener('pointermove', onResizeMove)
  window.removeEventListener('pointerup', onResizeEnd)
  persistSize()
}
function startResize(e: PointerEvent): void {
  if (full.value || !cardRef.value) return
  const r = cardRef.value.getBoundingClientRect()
  rs = { x: e.clientX, y: e.clientY, w: r.width, h: r.height }
  window.addEventListener('pointermove', onResizeMove)
  window.addEventListener('pointerup', onResizeEnd)
}

// 全屏↔窗口的过渡（第49轮用户第4点）：原先只是切换 class，卡片尺寸/圆角在一帧内突变，
// 观感非常突兀。这里用 FLIP（先记旧矩形 → 改状态 → 用 transform 从旧矩形补间到新矩形），
// 中间帧是连续的「同一张卡片长大/缩回」，比直接过渡 width/height 更稳（auto ↔ px 无法补间）。
let fullAnim: Animation | null = null
async function toggleFull(): Promise<void> {
  const el = cardRef.value
  const before = el ? el.getBoundingClientRect() : null
  fullAnim?.cancel()                       // 先取消上一段，避免测量到中间帧
  full.value = !full.value
  // 退出全屏时按当前视口重新夹取，避免上次记住的尺寸大于现在的窗口
  if (!full.value) winSize.value = clampSize(winSize.value.w, winSize.value.h)
  if (!el || !before) return
  await nextTick()
  const after = el.getBoundingClientRect()
  if (!after.width || !after.height) return
  const dx = (before.left + before.width / 2) - (after.left + after.width / 2)
  const dy = (before.top + before.height / 2) - (after.top + after.height / 2)
  const sx = before.width / after.width
  const sy = before.height / after.height
  const rFrom = full.value ? 20 : 0
  const rTo = full.value ? 0 : 20
  fullAnim = el.animate([
    { transform: `translate(${dx}px, ${dy}px) scale(${sx}, ${sy})`, borderRadius: `${rFrom}px` },
    { transform: 'none', borderRadius: `${rTo}px` },
  ], { duration: 420, easing: 'cubic-bezier(.22,.68,.24,1)' })
}

// 打开时：回到窗口模式，按 layout 读取记忆尺寸，并把焦点交给面板；
// 关闭时：归还焦点给「放大」按钮（键盘用户不会丢位置）。
let opener: HTMLElement | null = null
watch(() => ui.widgetPopup, (id) => {
  if (id) {
    opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
    full.value = false
    mini.value = false
    winSize.value = loadSize()
    nextTick(() => cardRef.value?.focus())
  } else {
    full.value = false
    mini.value = false
    opener?.focus?.()
    opener = null
  }
}, { immediate: true })

// 视口变化（如全屏切换/浏览器缩放）时避免卡片超出屏幕
function onWinResize(): void {
  winSize.value = clampSize(winSize.value.w, winSize.value.h)
}
onMounted(() => {
  document.addEventListener('keydown', onKey)
  window.addEventListener('resize', onWinResize)
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  window.removeEventListener('resize', onWinResize)
  onResizeEnd()
  window.clearTimeout(saveTimer)
})

function onKey(e: KeyboardEvent): void {
  if (!ui.widgetPopup) return
  if (e.key === 'Escape') {
    // ESC 逐层退出：最小化 → 恢复；全屏 → 窗口；窗口 → 关闭
    if (mini.value) mini.value = false
    else if (full.value) void toggleFull()
    else ui.closeWidgetPopup()
    return
  }
  if (e.key === 'Tab' && !mini.value) trapTab(e)
}
// 焦点陷阱（§11.2.8）：Tab 在卡片内循环，不逃到背后的页面
function trapTab(e: KeyboardEvent): void {
  const root = cardRef.value
  if (!root) return
  const list = Array.from(root.querySelectorAll<HTMLElement>(
    'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])',
  )).filter((el) => el.offsetParent !== null)
  if (!list.length) { e.preventDefault(); root.focus(); return }
  const first = list[0]
  const last = list[list.length - 1]
  const active = document.activeElement as HTMLElement | null
  if (!active || !root.contains(active)) {
    e.preventDefault()
    ;(e.shiftKey ? last : first).focus()
    return
  }
  if (!e.shiftKey && active === last) { e.preventDefault(); first.focus() }
  else if (e.shiftKey && active === first) { e.preventDefault(); last.focus() }
}

// 第43轮：弹窗属「当前页面」的浮层——切页（博客↔知识库模式、首页/关于/展示、进出文章）即关闭，
// 避免播放器控制条跨页残留（关掉后由侧栏音乐组件继续控制播放）。
watch(
  () => [ui.mode, ui.blogView, blog.currentPost?.id ?? ''] as const,
  () => { if (ui.widgetPopup) ui.closeWidgetPopup() },
)
</script>

<template>
  <Teleport to="body">
    <!-- 卡片用 v-if 管「有无」、v-show 管「最小化」：最小化只隐藏不卸载，
         滚动位置/选中项/已取数据全部保留（§11.2.5） -->
    <Transition name="wst">
      <div v-if="ui.widgetPopup" v-show="!mini" class="wstage" :class="{ 'is-fullwrap': full }"
        @click.self="ui.closeWidgetPopup()">
        <div ref="cardRef" class="wstage-card" :class="{ 'is-music': isMusic, 'is-full': full, 'is-ink': inkMusic }"
          :style="cardStyle" role="dialog" aria-modal="true" tabindex="-1"
          :aria-label="def?.title || '组件面板'">
          <!-- 顶部操作：3 个按钮——最小化 / 全屏↔窗口 / 关闭（所有组件一致） -->
          <button class="wstage-ico wstage-min" type="button" title="最小化" aria-label="最小化"
            @click="mini = true"><Icon name="minus" :size="14" /></button>
          <button class="wstage-ico wstage-full" type="button" :title="full ? '窗口模式' : '全屏模式'"
            :aria-label="full ? '窗口模式' : '全屏模式'" @click="toggleFull()">
            <Icon :name="full ? 'collapse' : 'expand'" :size="14" />
          </button>
          <button class="wstage-ico wstage-x" type="button" title="关闭" aria-label="关闭面板"
            @click="ui.closeWidgetPopup()"><Icon name="close" :size="14" /></button>

          <div class="wstage-content">
            <!-- 播放器：专用面板（舞台 + 药丸，见 MusicStage），不进通用详情栅格 -->
            <MusicStage v-if="isMusic" :fullscreen="full" />
            <!-- 其余组件：复用 registry.component 的详情分支（mode="detail"），
                 外层 .wstage-body 用容器查询做真响应式，不再整体 zoom -->
            <div v-else-if="def?.component && wid" class="wstage-body">
              <component :is="def!.component" :wid="wid" mode="detail" />
            </div>
          </div>

          <!-- 窗口模式：右下角拖拽缩放；全屏时隐藏 -->
          <div v-if="!full" class="wstage-rs" title="拖动调整大小" @pointerdown.prevent="startResize">
            <i /><i />
          </div>
        </div>
      </div>
    </Transition>
    <!-- 最小化后的胶囊：点击恢复（音乐最小化后仍在播放，只是看不到舞台） -->
    <Transition name="wst">
      <button v-if="ui.widgetPopup" v-show="mini" class="wstage-mini" type="button"
        :aria-label="`恢复${def?.title || '组件面板'}`" @click="mini = false">
        <Icon name="expand" :size="13" />
        <span>{{ def?.title || '组件面板' }}</span>
      </button>
    </Transition>
  </Teleport>
</template>

<style scoped>
/* 遮罩：玻璃淡压；所有组件统一居中 */
.wstage{position:fixed;inset:0;z-index:96;display:grid;place-items:center;padding:16px;
  background:rgba(20,20,32,.34);backdrop-filter:blur(7px);-webkit-backdrop-filter:blur(7px)}
/* 第48轮用户第2点（全屏偏移 bug）：遮罩容器带 16px padding，全屏卡片宽高是 100vw/100vh，
   作为「超出网格区的子项」会被浏览器按起始边对齐 → 卡片从 (16,16) 开始，右/下各被裁掉 16px，
   观感就是「画面偏向右下、左侧上方没盖住」。全屏时去掉遮罩内边距，卡片改用 inset:0 绝对定位。 */
.wstage.is-fullwrap{padding:0}
/* 图层4（浮层/弹窗）：随 --l4-a 通透；默认 100% 不透明，保证内容可读。
   尺寸由 JS 写入（窗口模式）或由 .is-full 覆盖（全屏模式）。 */
.wstage-card{position:relative;display:flex;flex-direction:column;overflow:hidden;
  padding:clamp(12px, 2.3cqi, 22px);
  background:var(--surface-4);
  border:1px solid var(--glass-edge);border-radius:20px;
  box-shadow:var(--sh-card,0 24px 60px -20px rgba(20,20,40,.45)),var(--glass-glow,0 0 0 0 transparent);isolation:isolate;
  container-type:inline-size;container-name:wstage}
/* 焦点由打开时的「首焦点」承担，卡片本身不需要可见焦点框 */
.wstage-card:focus{outline:none}
.wstage-card.is-full{position:absolute;inset:0;width:auto!important;height:auto!important;border-radius:0;border-width:0;padding:0}
/* 音乐面板「无边框」：去掉外层描边/内边距/阴影，舞台铺满整张卡片（用户第5点）。
   注意要显式 border:none（只把 border-color 设透明仍占 1px，会在舞台外留一圈缝）。
   底色仍沿用图层4 玻璃，保证可视化与歌词有稳定的底，不会直接透出网页内容。 */
.wstage-card.is-music{padding:0;border:0;box-shadow:none}
.wstage-card.is-music .wstage-ico{background:color-mix(in srgb,var(--ink) 12%,transparent);
  color:color-mix(in srgb,var(--ink) 78%,transparent)}
/* 墨黑舞台：黑底上必须换浅色玻璃按钮，否则深色图标 ≈ 隐形（见 inkMusic 计算属性） */
.wstage-card.is-music.is-ink .wstage-ico{background:rgba(255,255,255,.10);color:rgba(235,237,245,.86)}
.wstage-card.is-music.is-ink .wstage-ico:hover{background:rgba(255,255,255,.18);color:#fff}
.wstage-card.is-music.is-ink .wstage-rs{color:rgba(255,255,255,.28)}
.wstage-card.is-music.is-ink .wstage-rs:hover{color:rgba(255,255,255,.5)}
.wstage-content{position:relative;z-index:1;flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden}
/* 顶部安全区（§11.10）：右上角三个窗口按钮绝对定位占用 10~38px，
   内容组件一律从 44px 以下开始排版，避免「刷新」等标题行操作与窗口按钮重合。
   全屏 / <640 sheet 的专属规则在下方覆盖为 52px。 */
.wstage-card:not(.is-music) .wstage-content{padding-top:34px}
/* 详情内容区 = 唯一滚动容器（§11.6）：容器查询驱动内部断点，13px 基准字号。
   放大不再整体缩放——详情是另一套排版，缩放只会让「窗口越大、字号越大、一屏信息越少」。 */
.wstage-body{flex:1;min-height:0;overflow:auto;scrollbar-width:thin;
  container-type:inline-size;font-size:13px;line-height:1.55}
/* 弹窗内组件自带的「放大」按钮是冗余入口（点了只会重开同一个弹窗），隐藏避免误解 */
.wstage-body :deep(.wt-exp){display:none}
.wstage-card.is-music .wstage-content{overflow:hidden}
/* 全屏时普通组件补内边距（顶栏按钮占位）；音乐面板本来就自管边距 */
.wstage-card.is-full:not(.is-music) .wstage-content{padding:52px 26px 26px}
/* 窄视口（<640）下窗口态等同于 sheet：最大尺寸铺满，避免 380×320 的可用区 */
@media (max-width:640px){
  .wstage{padding:0}
  .wstage-card:not(.is-full){width:100%!important;height:100%!important;border-radius:0;border-width:0}
  .wstage-card:not(.is-full) .wstage-content{padding:52px 16px 16px}
  /* sheet 态没有「窗口」概念，缩放手柄只会误导 */
  .wstage-rs{display:none}
}

/* 顶部 3 个操作按钮：最小化 / 全屏↔窗口 / 关闭 */
.wstage-ico{position:absolute;top:10px;width:28px;height:28px;display:grid;place-items:center;border:none;border-radius:9px;
  background:color-mix(in srgb,var(--ink) 7%,transparent);color:var(--ink-3);cursor:pointer;
  transition:background var(--dur-fast),color var(--dur-fast);z-index:6}
.wstage-ico:hover{background:color-mix(in srgb,var(--ink) 13%,transparent);color:var(--ink)}
.wstage-min{right:78px}
.wstage-full{right:44px}
.wstage-x{right:10px}

/* 最小化胶囊：固定在右下角，点击恢复原面板（不阻断页面操作） */
.wstage-mini{position:fixed;right:22px;bottom:22px;z-index:97;display:inline-flex;align-items:center;gap:7px;
  padding:10px 15px;border-radius:var(--r-pill);border:1px solid var(--glass-edge);cursor:pointer;
  background:color-mix(in srgb,var(--glass-bg) calc(var(--l4-a,1) * 92%),transparent);
  backdrop-filter:blur(18px) saturate(1.5);-webkit-backdrop-filter:blur(18px) saturate(1.5);
  color:var(--ink);font-size:12px;font-weight:700;box-shadow:var(--sh-card);
  transition:transform var(--dur-fast) var(--ease-out)}
.wstage-mini:hover{transform:translateY(-1px)}
.wstage-mini .ic{color:var(--brand)}

/* 右下角缩放手柄：两道折线，命中区 18×18 */
.wstage-rs{position:absolute;right:2px;bottom:2px;width:18px;height:18px;display:grid;place-items:center;
  cursor:nwse-resize;z-index:6;touch-action:none;color:color-mix(in srgb,var(--ink) 26%,transparent)}
.wstage-rs::before{content:'';position:absolute;inset:0;
  background:linear-gradient(135deg,transparent 46%,currentColor 46%,currentColor 52%,transparent 52%),
    linear-gradient(135deg,transparent 66%,currentColor 66%,currentColor 72%,transparent 72%)}
.wstage-rs:hover{color:color-mix(in srgb,var(--ink) 48%,transparent)}

/* 进出场：遮罩淡入 + 卡片上浮缩放（与桌面玻璃层动效同语言） */
.wst-enter-active,.wst-leave-active{transition:opacity var(--dur-mid) ease}
.wst-enter-active .wstage-card,.wst-leave-active .wstage-card{transition:transform var(--dur-mid) var(--ease-out),opacity var(--dur-fast) ease}
.wst-enter-from,.wst-leave-to{opacity:0}
.wst-enter-from .wstage-card,.wst-leave-to .wstage-card{transform:translateY(14px) scale(.97);opacity:0}
</style>
