<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Lenis from 'lenis'
import { useUiStore } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import BlogLeft from './BlogLeft.vue'
import BlogMain from './BlogMain.vue'
import BlogRight from './BlogRight.vue'
import BlogAbout from './BlogAbout.vue'
import BlogShowcase from './BlogShowcase.vue'
import BlogWorkbench from './BlogWorkbench.vue'
import Split from '@/components/Ui/Split.vue'
import BlogHero from './BlogHero.vue'
import { morphMid, rememberMid } from '@/composables/useMidMorph'
import { aboutApi } from '@/api/about'
import { useAuthStore } from '@/stores/auth'

const ui = useUiStore()
const blog = useBlogStore()
const auth = useAuthStore()
const scroller = ref<HTMLElement | null>(null)
const view = computed(() => ui.blogView)

// 工作台仅作者可见：持久化的 blogView 可能把读者带回 workbench。
// 身份是异步 me() 拉取的，checking 期间不能下结论，否则作者刚进入会被误踢回首页。
function guardWorkbench() {
  if (ui.blogView === 'workbench' && !auth.checking && !auth.isAuthor) ui.setBlogView('home')
}
watch([() => ui.blogView, () => auth.checking, () => auth.isAuthor], guardWorkbench, { immediate: true })

// 视图切换动效（第53轮重做）：
// 不再让「两个整页」淡入淡出，而是把变化拆到各部件上：左右栏整栏滑出/滑入、中区（.mid-face）
// 做矩形补间、内容先隐后显。于是「展示页 = 中区向右扩展 + 左右栏移出屏幕」而不是「换了一页」。
const swapDir = ref<'fwd' | 'back'>('fwd')   // fwd = 三栏→展示；back = 展示→三栏
watch(view, (next, prev) => {
  if (next === 'showcase' || next === 'workbench') swapDir.value = 'fwd'
  else if (prev === 'showcase' || prev === 'workbench') swapDir.value = 'back'
})

// ---- 第53轮：统一中间区域变形 ----
// 三块「面」按当前页面取：博客中区(.blog-main)/关于(.ab-card)/展示(.sc-frame)/知识库(.k-mid)。
// 顺序是硬性的：切换前量旧面（此时 DOM 还是旧布局）→ nextTick（DOM 已更新）→ 新面以旧矩形入场再补间。
// 用「单一监听」而不是按 mode/view/post 分别监听：多个监听会在同一次切换里互相覆盖「上一块面的矩形」，
// 而 watch 的 pre-flush 回调保证「量旧矩形」发生在 DOM 更新之前。
type MidRole = 'blog' | 'about' | 'showcase' | 'workbench' | 'kb'
function midRole(mode: string, v: string): MidRole {
  if (mode === 'kb') return 'kb'
  if (v === 'showcase') return 'showcase'
  if (v === 'workbench') return 'workbench'
  if (v === 'about') return 'about'
  return 'blog'
}
function midFace(role: MidRole) {
  return document.querySelector<HTMLElement>(`[data-mid-face="${role}"]`)
}
const midRoleNow = computed<MidRole>(() => midRole(ui.mode, view.value))
watch([midRoleNow, () => blog.currentPost?.id], ([role], [prevRole]) => {
  // 角色变了 → 旧面是另一个元素；角色没变（打开/关闭文章、首页信息流变高变矮）→ 还是这块面
  rememberMid(midFace(prevRole as MidRole) || midFace(role as MidRole))
  nextTick(() => morphMid(midFace(role as MidRole)))
})

// 欢迎 Hero 激活条件：博客模式 + 首页信息流 + 未打开文章 + 本次访问尚未看过。
// heroOnce 在 computed 内把关：① 已看过 → 不挂载（仅内存态，刷新后回到 false → 初始页重现）；
// ② 挂载期间为 false，直到 onEnter 的进入编排播完（HERO_SEQ.total，约 1.48s）才置 true → 保证编排不被瞬间卸载
const heroActive = computed(() => ui.mode === 'blog' && view.value === 'home' && !blog.currentPost && !ui.heroOnce)

// ---- Lenis 平滑滚动：接管 .layer-blog 原生滚动，让「下滑渐入 / 进入后滚动」都有阻尼手感 ----
let lenis: Lenis | null = null
function resetScroll(immediate = true) {
  if (lenis) lenis.scrollTo(0, { immediate })
  else if (scroller.value) scroller.value.scrollTop = 0
}
onMounted(() => {
  if (scroller.value) {
    lenis = new Lenis({
      wrapper: scroller.value,
      autoRaf: true,
      lerp: 0.18,                // 第16轮需求②：提高跟随性（0.085 太「重」跟手慢；0.18 保留阻尼又不拖沓）
      smoothWheel: true,         // 滚轮平滑
    })
  }
  // 预热「关于」内容：首次点开关于时组件就能以终态高度挂载，中区补间一次到位（见 api/about.ts）
  void aboutApi.get().catch(() => { /* 后端离线：保持加载态兜底 */ })
})
onBeforeUnmount(() => { lenis?.destroy(); lenis = null })

// ---- 封面切换式状态机 ----
// showing：封面（Hero）是否挂载。进入动画不再由本组件编排——Hero 逐帧推进进度 p 并写入
// html 的 --hp-* 变量，三栏只在自己身上挂 .bv-live，用 calc(var(--hp-*)) 映射位移/透明度。
// 好处：滚轮可 1:1 拖动动画、点击仍一键播完，且「文字 / 银河 / 三栏 / 顶栏」同源同步、绝不错位。
const showing = ref(false)

// 封面出现 → 内容藏于其后（三栏由 .bv-live 压到 p=0 的隐藏态）、滚动复位到顶部；离开 → 收尾。
// heroOnce：本次访问已看过则跳过（不重新挂载）；离开封面（无论进入/切走）都标记已看，避免再次打扰
watch(heroActive, async (v) => {
  if (v) {
    if (ui.heroOnce) return             // 本会话已看过 → 不再出现
    showing.value = true
    ui.heroOn = true          // 标记封面在线 → 顶栏由 --hp-text 驱动落入
    await nextTick()
    resetScroll()
  } else {
    if (showing.value) ui.setHeroOnce(true)   // 看过即记（进入完成或中途切走），本会话不再出现
    showing.value = false
    ui.heroOn = false         // Hero 卸载 → 顶栏回到常规层级（z6）与常规样式
  }
}, { immediate: true })

// 用户触发「进入首页」：进度已到达终点（Hero 内判定），此处只需标记已看过 → heroActive 转 false
// → 卸载 Hero、摘掉 .bv-live。此刻 p=1，三栏的进度样式与默认样式数值一致，故切换无跳变。
function onEnter() {
  ui.setHeroOnce(true)
}

// 任务3a：切换 view（首页↔关于↔展示）时复位滚动，避免「内容高度骤变 + 残留滚动位」叠加造成顶部抖动；
// 同时短暂抑制触顶/触底反弹（切换瞬间高度骤变易误判边界，造成抖动）
let bounceSuppressedUntil = 0
watch(view, () => { bounceSuppressedUntil = Date.now() + 700; resetScroll(true) })

// ---- 需求④：滚轮触顶/触底反弹小动效 ----
// 在滚动边界继续滚动时给内容一个短暂的「撞壁回弹」，动画结束回到原位（间距自然恢复）。
// 仅在边界方向匹配时拦截滚轮，正常滚动交给 Lenis，不影响平时的阻尼手感。
// 第17轮需求①（防抖动）：① 内容不足一屏时永不触发（scrollHeight≈clientHeight 时任何滚动
// 都在「边界上」，原实现会连续反弹造成抖动）；② 视图切换后 700ms 内不触发。
const contentEl = ref<HTMLElement | null>(null)
let bounceTimer = 0
function bounce(dir: 'top' | 'bottom') {
  const el = contentEl.value
  if (!el) return
  el.classList.remove('bounce-top', 'bounce-bottom')
  void el.offsetHeight            // 强制重排，让连续触发也能重启动画
  el.classList.add(dir === 'top' ? 'bounce-top' : 'bounce-bottom')
  window.clearTimeout(bounceTimer)
  bounceTimer = window.setTimeout(() => el.classList.remove('bounce-top', 'bounce-bottom'), 460)
}
function onWheelBounce(e: WheelEvent) {
  const el = scroller.value
  if (!el) return
  if (Date.now() < bounceSuppressedUntil) return
  if (el.scrollHeight <= el.clientHeight + 4) return   // 不可滚动 → 无边界可言
  if (el.scrollTop <= 0 && e.deltaY < 0) { e.preventDefault(); bounce('top') }
  else if (el.scrollTop + el.clientHeight >= el.scrollHeight - 1 && e.deltaY > 0) { e.preventDefault(); bounce('bottom') }
}
onBeforeUnmount(() => window.clearTimeout(bounceTimer))

// ---- 第48轮用户第9点：内容异步增高后同步 Lenis 的滚动上限 ----
// 现象：右栏组件（音乐卡/活跃度）在挂载后异步加载数据、高度变大，而 Lenis 的 limit
// 是创建时按当时内容高度算的；上限偏小 → 滚到底仍有内容被截在视口下边缘。
// 解决：监听 .bv-content 尺寸变化，防抖后调用 lenis.resize() 重算（不改变滚动位置与手感）。
let contentRO: ResizeObserver | null = null
let contentResizeTimer = 0
onMounted(() => {
  if (typeof ResizeObserver === 'undefined' || !contentEl.value) return
  contentRO = new ResizeObserver(() => {
    window.clearTimeout(contentResizeTimer)
    contentResizeTimer = window.setTimeout(() => lenis?.resize(), 120)
  })
  contentRO.observe(contentEl.value)
})
onBeforeUnmount(() => {
  contentRO?.disconnect(); contentRO = null
  window.clearTimeout(contentResizeTimer)
})
</script>

<template>
  <!-- 第46轮：与 KbView 对称——隐藏层只降 opacity，用 inert 移出键盘/辅助技术顺序。
       第52轮：按「进入侧延迟一拍」交叉淡入（见 app.css 的模式切换段），避免两层半透明叠在一起发灰。 -->
  <div class="layer layer-blog" ref="scroller" :inert="ui.mode !== 'blog'" @wheel="onWheelBounce">
    <!-- 全屏可交互欢迎封面：Teleport 到 body 覆盖全屏，与首页为「切换」关系，进入时推进进度 -->
    <BlogHero v-if="showing" @enter="onEnter" />

    <div class="bv-content" ref="contentEl"
      :class="{ 'bv-dir-fwd': swapDir === 'fwd', 'bv-dir-back': swapDir === 'back' }">
    <!-- 第53轮：两个视图同时在场（离场者留在文档流撑高，入场者绝对覆盖），但没有整页淡入淡出；
         方向类挂在 .bv-content 上，由 CSS 驱动「左右栏滑出/滑入 + 中区矩形补间」（见 scoped 样式） -->
    <Transition name="bv-swap">
      <!-- 常规三栏（首页/关于）：左右侧栏常驻同一实例，仅中间区域切换 -->
      <div v-if="view === 'home' || view === 'about'" key="cols" class="bv-root bv-cols"
        :class="{ 'bv-live': showing }">
        <aside class="bcol b-left">
          <BlogLeft />
        </aside>
        <Split v-model="ui.cols.b_l" :dir="1" :min="110" :max="340" />
        <main class="bcol b-mid">
          <!-- 首页信息流 / 关于卡片：面由 .mid-face 补间矩形，内容由 .mid-body 先隐后显。
               不再用 <Transition> 包：离场面的绝对定位与 enter/leave 的 transition 声明会和补间抢
               width/height（enter-active 只声明 opacity 时，补间会被整条覆盖 → 高度瞬间跳变）。
               旧面直接卸载、新面以旧矩形入场，读起来就是「同一块区域在变形」。 -->
          <BlogMain v-if="view === 'home'" key="home" />
          <BlogAbout v-else key="about" />
        </main>
        <Split v-model="ui.cols.b_r" :dir="-1" :min="130" :max="360" />
        <aside class="bcol b-right">
          <BlogRight />
        </aside>
      </div>

      <!-- 展示：左列表留在左侧（滑入/滑出），右侧 frame 就是中区（向右扩展成整块展示区） -->
      <div v-else-if="view === 'showcase'" key="showcase" class="bv-root bv-showcase">
        <BlogShowcase />
      </div>

      <!-- 工作台（仅作者）：与展示页同骨架（左面板库 + 右中区面），由 WorkbenchShell 自身持有 -->
      <div v-else key="workbench" class="bv-root bv-showcase">
        <BlogWorkbench />
      </div>
    </Transition>
    </div>
  </div>
</template>

<style scoped>
/* 内容区：占满滚动容器宽度；顶部预留顶栏高度 + 顶栏↔内容间距——
   第15轮需求①：间距公式与知识库统一为「16px * --mgap」（知识库 --st-top 同源），
   两模式切换时顶栏↔内容区间距保持一致观感 */
/* 宽度/顶距必须跟着舞台一起补间：舞台宽度与顶栏几何都是 --dur-page 过渡，内容若用更快的档位，
   切换瞬间会出现「三栏先就位、顶栏后滑」的相对错位（用户反馈的「区域跳动」）。 */
.bv-content{width:var(--sw);min-width:0;flex:none;margin:0 auto;padding-top:calc(var(--tb-h) + 16px * var(--mgap));position:relative;
  transition:width var(--dur-page) var(--ease-soft),padding-top var(--dur-page) var(--ease-soft)}
/* 常规三栏：无额外 gap，列间只由拖拽条(Split 11px)分隔，两侧与中间间隔紧凑 */
.bv-root{display:flex;align-items:flex-start;width:100%;min-width:0}
.bv-cols{gap:0}
/* 任务3a：中间栏锁最小高度，首页信息流(超长)↔关于(较矮)切换时中区不塌陷，消除垂直抖动。
   第45轮：加 position:relative —— 离场区块以中栏为定位基准绝对覆盖，否则会以 .bv-content 为基准上跳一截 */
.b-mid{min-height:calc(100vh - var(--tb-h) - var(--sp-3));position:relative}

/* ===== 三栏进入：进度驱动（.bv-live + --hp-*）=====
   Hero 逐帧把统一进度拆成 --hp-left / --hp-right / --hp-mid 写到 html（区间来自 heroTiming.ts 的 HERO_RANGE，
   与文字退场、银河渐隐同源），三栏只做「子进度 → 位移/透明度」的线性映射。
   这样滚轮可 1:1 拖动、点击一键播完，三栏与 Hero 严格同步；且不再需要 JS 定时器或 transition-delay。
   .bv-live 仅在 Hero 在线时挂上：p=0 → 三栏隐藏于封面之后；Hero 卸载即摘类 → 回落默认可见（p=1 与默认数值一致，无跳变）。

   ⚠ 中栏流畅度（历史修复，务必保留）：容器级 opacity 动画会把「含超长中栏的整组三栏」提升为巨型合成层，
   超出合成预算后浏览器会放弃提升、退回每帧主线程重绘 —— 即用户所感「中栏顿挫」。
   故：① 不做容器 opacity，逐栏独立；② 常驻 will-change 只留给内容较短的左右栏，中栏不强制常驻合成层。

   第59轮（用户诉求）：**不要再渐显** —— 左右栏「从屏幕外滑入」，中区「从下方抬入」。
   之前左右栏各只有 opacity 0→1（第56轮把横移收给了中区），读起来是「画面渐渐亮起」；
   现在回到纯位移：
     · 左右栏初值推到 --edge-x 之外（真正屏幕外），p=1 落回 0 —— 全程不透明，靠滑动进入；
     · 中区初值整体压到视口下方 100vh（封面期间完全不可见，不需要靠透明度藏），再抬回 0。
   这样三块内容都不存在「半透明中间态」，观感是「从屏幕外进来」，而不是「渐显」。 */
.bv-cols.bv-live .b-left,.bv-cols.bv-live .b-right{will-change:transform}
.bv-cols.bv-live .b-left{transform:translateX(calc((-100% - var(--split-w) - var(--edge-x,0px)) * (1 - var(--hp-left,0))))}
.bv-cols.bv-live .b-right{transform:translateX(calc((100% + var(--split-w) + var(--edge-x,0px)) * (1 - var(--hp-right,0))))}
.bv-cols.bv-live .b-mid{transform:translateY(calc(100vh * (1 - var(--hp-mid,0))))}
/* 分隔条随左栏一同立起：用陡壁（左栏进度 5% 内到 1）取代渐显——
   拖滚轮时只会在起步一瞬切换，不会读出「线在变淡」。 */
.bv-cols.bv-live .split{opacity:min(1,calc(var(--hp-left,0) * 20))}
/* 中间区块切换（首页 ↔ 关于）：矩形由 useMidMorph 补间，内容由 .mid-body 先淡出、后淡入
   （见 app.css 的统一中区段）。这里不再有整块内容的过渡，避免与补间同时改 width/height。 */
/* 展示视图：内部的左右两区域由 BlogShowcase 自身样式驱动 */
.bv-showcase{display:block}

/* ===== 第53轮：三栏 ↔ 展示（方向严格镜像）=====
   - 离开的一侧立即起：左右栏整栏滑出屏幕（左向左、右向右），中区内容先隐、矩形由 useMidMorph 接管。
   - 进入的一侧错半拍起：左栏/左列表从左侧滑入、右栏从右侧滑入。
   - 入场视图在整个过渡期间绝对定位且在上层：覆盖离场视图的滑出轨迹，不会把中区挤到第二屏。
     根只声明 transition 而不改变 opacity —— Vue 依据 transition 时长把入场流程撑满
     （过渡结束前不移除 enter-active），因此「绝对覆盖」能保持到动画末尾；全程没有祖先透明度。
   - 方向类挂在 .bv-content 上，保证离场阶段也命中反向样式。
   第55轮：离场视图**不再整层淡出**。展示 frame 是半透明玻璃，若离场的中区卡还在 0.72s 长淡出里，
   它的内容会透过 frame 显示 → 用户看到的「切到展示页有残影」。改为各部件自己控时：
   中区卡/分隔条**瞬间隐去**（0.18s 也够双曝光）；左右栏保持不透明滑到屏幕边缘、只在行程末端淡出
   （唯一例外：右侧栏会被 35% 半透明的 frame 覆盖，必须快淡，否则透过 frame 透出残影）。 */
.bv-swap-enter-active{position:absolute;left:0;right:0;top:calc(var(--tb-h) + 16px * var(--mgap));z-index:2;
  transition:opacity var(--dur-page) ease}
.bv-swap-leave-active{transition:opacity var(--dur-page) ease;pointer-events:none}
/* 三栏 → 展示：中区卡/分隔条瞬间隐去（否则会透在展示 frame 下面） */
.bv-dir-fwd .bv-swap-leave-to :is(.blog-main,.ab-card){opacity:0;
  transition:width var(--dur-page) var(--ease-soft),height var(--dur-page) var(--ease-soft),opacity 0s linear}
.bv-dir-fwd .bv-swap-leave-to .bv-cols .split{opacity:0;transition:opacity var(--dur-fast) ease}
/* 三栏 → 展示：左栏整栏滑出屏幕，淡出压到行程末端（左列表是不透明的，会像帘子一样盖住它，
   不需要提前化开）；右栏相反——frame 扩张时会盖到它上面，而 frame 补间期只有 35% 不透明度，
   留到末端就会透过 frame 透出残影，所以快淡。 */
.bv-dir-fwd .bv-swap-leave-to .b-left{opacity:0;transform:translateX(calc(-100% - var(--split-w) - var(--edge-x,0px)));
  transition:transform var(--dur-page) var(--ease-soft),opacity var(--dur-fast) ease calc(var(--dur-page) * .62)}
.bv-dir-fwd .bv-swap-leave-to .b-right{opacity:0;transform:translateX(calc(100% + var(--split-w) + var(--edge-x,0px)));
  transition:transform var(--dur-page) var(--ease-soft),opacity var(--dur-fast) ease}
/* 展示 → 三栏：左右栏从两侧滑入（错半拍，等展示页左列表先滑走） */
.bv-dir-back .bv-swap-enter-from .b-left{transform:translateX(calc(-100% - var(--split-w) - var(--edge-x,0px)))}
.bv-dir-back .bv-swap-enter-from .b-right{transform:translateX(calc(100% + var(--split-w) + var(--edge-x,0px)))}
.bv-dir-back .bv-swap-enter-active .b-left,.bv-dir-back .bv-swap-enter-active .b-right{
  transition-delay:calc(var(--dur-page) * .18)}
/* 展示 → 三栏：离场的 frame 瞬间隐去（博客中区卡以旧矩形长出来，任何淡出都会让 iframe 的内容
   透过半透明的中区卡显示 → 残影）
   ⚠ 必须用 :deep()：.sc-frame 不是 BlogShowcase 的根元素（根是 .bv-sc），拿不到本组件的 scope id，
   写成普通后代选择器会被 Vue 补上 [data-v-xxx] 而永不命中 —— 离场 frame 就会一直停在 opacity 1。 */
.bv-dir-back .bv-swap-leave-to :deep(.sc-frame){opacity:0;
  transition:width var(--dur-page) var(--ease-soft),height var(--dur-page) var(--ease-soft),opacity 0s linear}
/* ===== 第15轮需求④：滚轮触顶/触底反弹 =====
   内容短暂「撞壁回弹」后回到原位，顶栏↔三栏间距随之恢复（transform 动画终点为 0） */
@keyframes bnc-top{0%{transform:translateY(0)}32%{transform:translateY(9px)}100%{transform:translateY(0)}}
@keyframes bnc-bot{0%{transform:translateY(0)}32%{transform:translateY(-9px)}100%{transform:translateY(0)}}
.bv-content.bounce-top{animation:bnc-top var(--dur-mid) var(--ease-soft)}
.bv-content.bounce-bottom{animation:bnc-bot var(--dur-mid) var(--ease-soft)}
</style>
