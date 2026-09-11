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
import Split from '@/components/Ui/Split.vue'
import BlogHero from './BlogHero.vue'

const ui = useUiStore()
const blog = useBlogStore()
const scroller = ref<HTMLElement | null>(null)
const view = computed(() => ui.blogView)

// 需求①（第23轮）：视图切换按「分区编排 + 两段式严格顺序」演播。
// 去展示(bv-in-sc)：两栏向两侧滑出 + 中区淡出至 0（退出段）；随后左区自左滑入 + 右区淡入（进入段）
// 回首页/关于(bv-in-home)：展示左区左出 + 右区淡出（退出段）；随后两栏自两侧进入 + 中区淡入（进入段）
// 关键：enter/leave 都对齐「退出段 + 进入段」总时长——
//   ① 离场者全程留在文档流撑住高度，入场绝对层不会被压成 0（否则出现「内容被切断 + 闪烁」）；
//   ② 入场所需的 transition 一律延迟「退出段时长」启动 → 旧内容 100% 消失后新内容才进入；
//   ③ 显式指定 :duration，避免 Vue 提前摘除过渡类把最后一段动画掐断（原先 800ms 会掐掉 900ms 的进入）
const TRANS_OUT = 400      // 退出段：与 --dur-mid(.4s) 对齐
const TRANS_IN = 900       // 进入段：与 --dur-slow(.9s) 对齐
const transName = computed(() => (view.value === 'showcase' ? 'bv-in-sc' : 'bv-in-home'))
const transDur = { enter: TRANS_OUT + TRANS_IN, leave: TRANS_OUT + TRANS_IN }

// 欢迎 Hero 激活条件：博客模式 + 首页信息流 + 未打开文章 + 本次访问尚未看过。
// heroOnce 在 computed 内把关：① 已看过 → 不挂载（仅内存态，刷新后回到 false → 初始页重现）；
// ② 挂载期间为 false，直到 onEnter 的退场编排播完（1600ms）才置 true → 保证编排不被瞬间卸载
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
})
onBeforeUnmount(() => { lenis?.destroy(); lenis = null })

// ---- 封面切换式状态机 ----
// showing：封面是否挂载；leaving：是否正在播放退场编排；assembled：三栏容器是否开始显影；
// asmL/asmM/asmR：左/中/右栏各自的进场开关（第17轮需求③：分段进入，不再三栏同飞）
const showing = ref(false)
const leaving = ref(false)
const assembled = ref(false)
const asmL = ref(false)
const asmM = ref(false)
const asmR = ref(false)

// 封面出现 → 内容藏于其后、滚动复位到顶部，等待进入时组装；离开 → 收尾。
// heroOnce：本次访问已看过则跳过（不重新挂载）；离开封面（无论进入/切走）都标记已看，避免再次打扰
watch(heroActive, async (v) => {
  if (v) {
    if (ui.heroOnce) return             // 本会话已看过 → 不再出现
    showing.value = true
    leaving.value = false
    assembled.value = false
    asmL.value = asmM.value = asmR.value = false
    ui.setHero(0)             // 每次进入封面，滚动进度归零（顶栏/文案回到初始态）
    ui.heroOn = true          // 标记封面在线 → 顶栏隐藏，待滚动渐入
    await nextTick()
    resetScroll()
  } else {
    if (showing.value) ui.setHeroOnce(true)   // 看过即记（进入完成或中途切走），本会话不再出现
    showing.value = false
    leaving.value = false
    ui.heroOn = false
    assembled.value = true                    // 封面未激活 → 三栏必须可见（直接落在文章/切走后返回首页时兜底）
    asmL.value = asmM.value = asmR.value = true
  }
}, { immediate: true })

// 用户触发「进入首页」：播放封面退场编排（与 BlogHero 时间线对齐）：
// 一阶段(0~1.1s) 左字+播放器左出/右字右出/星球成银河 → 二阶段(1.1~1.5s) 银河成型即炸开
// → 三阶段(0.5s 起与炸开同步) 左/右/中三栏同时移入，速度放慢为原来的 0.75 倍（时长 ×1.333）
// 顶栏层级（第23轮需求②a）：退场期间保持 heroOn=true（.topbar.tb-hero z70）——顶栏始终压在 Hero(z60) 之上，
// 随 hero 进度从上方滑入；直到 Hero 卸载才复位为 z6，避免「先被 Hero 盖住消失、卸载后又出现」的闪烁
// T28⑦：过渡定时器跟踪句柄（组件卸载时清除，防切换 mode 后无效回调）
let enterTimers: number[] = []
function onEnter() {
  if (leaving.value) return
  leaving.value = true
  enterTimers.push(window.setTimeout(() => {
    assembled.value = true
    asmL.value = asmM.value = asmR.value = true   // 三阶段：与银河炸开同步，三栏同时移入
  }, 500))
  enterTimers.push(window.setTimeout(() => {
    showing.value = false
    leaving.value = false
    ui.heroOn = false           // Hero 卸载后才让顶栏回到常规层级（z6）
    ui.setHeroOnce(true)        // 过渡完整播完后才标记，保证退场编排不被打断
  }, 1600))
}
onBeforeUnmount(() => { enterTimers.forEach(clearTimeout); enterTimers = [] })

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
</script>

<template>
  <div class="layer layer-blog" ref="scroller" @wheel="onWheelBounce">
    <!-- 全屏可交互欢迎封面：Teleport 到 body 覆盖全屏，与首页为「切换」关系，进入时驱动三栏组装 -->
    <BlogHero v-if="showing" :leaving="leaving" @enter="onEnter" />

    <div class="bv-content" ref="contentEl">
    <!-- 第17轮需求②：去掉 out-in——离场与入场同时进行（离场者留在文档流，入场者绝对定位覆盖），
         中间区域因此「一直存在」：首页→展示时中区原地不动、由展示右区横扩覆盖；
         展示→首页时右区收拢回中区、两栏从两侧进入 -->
    <Transition :name="transName" :duration="transDur">
      <!-- 常规三栏（首页/关于）：左右侧栏常驻同一实例，仅中间区域切换；按退场编排分段进入 -->
      <div v-if="view === 'home' || view === 'about'" key="cols" class="bv-root bv-cols"
        :class="{ assemble: assembled, 'asm-l': asmL, 'asm-m': asmM, 'asm-r': asmR }">
        <aside class="bcol b-left" :style="{ width: ui.cols.b_l + 'px' }">
          <BlogLeft />
        </aside>
        <Split v-model="ui.cols.b_l" :dir="1" :min="110" :max="340" />
        <main class="bcol b-mid">
          <Transition name="mid" mode="out-in">
            <!-- 首页信息流 / 关于卡片：只此区块变化，关于从下方上滑 -->
            <BlogMain v-if="view === 'home'" key="home" />
            <BlogAbout v-else key="about" />
          </Transition>
        </main>
        <Split v-model="ui.cols.b_r" :dir="-1" :min="130" :max="360" />
        <aside class="bcol b-right" :style="{ width: ui.cols.b_r + 'px' }">
          <BlogRight />
        </aside>
      </div>

      <!-- 展示：左栏合并容器 + 中右合并成完整区域（向右侧扩展） -->
      <div v-else key="showcase" class="bv-root bv-showcase">
        <BlogShowcase />
      </div>
    </Transition>
    </div>
  </div>
</template>

<style scoped>
/* 内容区：占满滚动容器宽度；顶部预留顶栏高度 + 顶栏↔内容间距——
   第15轮需求①：间距公式与知识库统一为「16px * --mgap」（知识库 --st-top 同源），
   两模式切换时顶栏↔内容区间距保持一致观感 */
.bv-content{width:var(--sw);min-width:0;flex:none;margin:0 auto;padding-top:calc(var(--tb-h) + 16px * var(--mgap));position:relative}
/* 常规三栏：无额外 gap，列间只由拖拽条(Split 11px)分隔，两侧与中间间隔紧凑 */
.bv-root{display:flex;align-items:flex-start;width:100%;min-width:0}
.bv-cols{gap:0}
/* 任务3a：中间栏锁最小高度，首页信息流(超长)↔关于(较矮)切换时 out-in 间隙不塌陷，消除垂直抖动 */
.b-mid{min-height:calc(100vh - var(--tb-h) - var(--sp-3))}

/* ===== 三栏分段组装（第17/19轮需求）：容器先显影，各栏依次/同时进入 =====
   时长 = --dur-slow × 1.333（≈1.2s）——第19轮需求③：三阶段速度放慢为原来的 0.75 倍；
   曲线 --ease-soft（减速无回弹），与 Hero 退场时间线对齐 */
.bv-cols{opacity:0;transition:opacity var(--dur-mid) ease}
.bv-cols.assemble{opacity:1}
.bv-cols .bcol{opacity:0;will-change:transform,opacity}
.bv-cols .b-left{transform:translateX(-120px)}
.bv-cols .b-mid{transform:translateY(88px)}
.bv-cols .b-right{transform:translateX(120px)}
.bv-cols .split{opacity:0}
.bv-cols.asm-l .b-left,
.bv-cols.asm-r .b-right,
.bv-cols.asm-m .b-mid{opacity:1;transform:none;
  transition:opacity calc(var(--dur-slow) * 1.333) ease,transform calc(var(--dur-slow) * 1.333) var(--ease-soft)}
.bv-cols.asm-m .split{opacity:1;transform:none;
  transition:opacity calc(var(--dur-slow) * 1.333) ease .1s}
/* 中间区块切换（首页信息流 ↔ 关于卡片）：关于从下方柔和上滑 */
.mid-enter-active,.mid-leave-active{transition:opacity var(--dur-mid) ease,transform var(--dur-mid) var(--ease-out)}
.mid-leave-active{transition-duration:var(--dur-fast)}
.mid-leave-to{opacity:0;transform:translateY(-14px) scale(.99)}
.mid-enter-from{opacity:0;transform:translateY(64px) scale(.995)}
/* 展示视图：内部的左右两区域由下方「分区编排」独立驱动 */
.bv-showcase{display:block}

/* ===== 第15轮需求④：滚轮触顶/触底反弹 =====
   内容短暂「撞壁回弹」后回到原位，顶栏↔三栏间距随之恢复（transform 动画终点为 0） */
@keyframes bnc-top{0%{transform:translateY(0)}32%{transform:translateY(9px)}100%{transform:translateY(0)}}
@keyframes bnc-bot{0%{transform:translateY(0)}32%{transform:translateY(-9px)}100%{transform:translateY(0)}}
.bv-content.bounce-top{animation:bnc-top .44s var(--ease-soft)}
.bv-content.bounce-bottom{animation:bnc-bot .44s var(--ease-soft)}

/* ===== 第23轮需求①：首页 ↔ 展示 分区编排「两段式严格顺序」过渡 =====
   保留「同时过渡」结构（离场者留在文档流撑住高度，入场者绝对定位覆盖其上），
   但把动画拆成严格串行的两段——入场所需 transition 一律延迟 --dur-mid(.4s) 启动，
   保证「旧内容完全退出（100%）后，新内容才开始进入」：
     退出段(0~.4s)  ：左栏左出 / 右栏右出 / 中区淡出至 0
     进入段(.4~1.3s)：展示左区自左滑入 / 中区淡入
   左右栏与中区两段同步；中区（首页中栏 ↔ 展示右区）视为一个整体，用「淡出→淡入」
   规避其高度/宽度动态变化时的重排，并杜绝「中间内容提前显示」 */
/* 入场者绝对定位覆盖：top 对齐 .bv-content 的 padding-top（顶栏 + 间距） */
.bv-showcase.bv-in-sc-enter-active,
.bv-cols.bv-in-home-enter-active{position:absolute;left:0;right:0;top:calc(var(--tb-h) + 16px * var(--mgap));bottom:0}
/* 舞台裁剪：侧栏滑入/滑出时位移出盒，若不裁剪会撑大滚动区；留 30px 让卡片投影不被切断 */
.bv-showcase.bv-in-sc-enter-active,
.bv-showcase.bv-in-home-leave-active{overflow:clip;overflow-clip-margin:30px}

/* --- 首页/关于 → 展示：离场（退出段 .4s）---
   左右两栏分别向左右「横向滑出」（纯位移，不去透明度）；中区淡出至完全不可见 */
.bv-cols.bv-in-sc-leave-active .b-left,
.bv-cols.bv-in-sc-leave-active .b-right{transition:transform var(--dur-mid) var(--ease-out)}
.bv-cols.bv-in-sc-leave-to .b-left{transform:translateX(-110%)}
.bv-cols.bv-in-sc-leave-to .b-right{transform:translateX(110%)}
.bv-cols.bv-in-sc-leave-active .b-mid,
.bv-cols.bv-in-sc-leave-active .split{transition:opacity var(--dur-mid) ease}
.bv-cols.bv-in-sc-leave-to .b-mid,
.bv-cols.bv-in-sc-leave-to .split{opacity:0}

/* --- 首页/关于 → 展示：入场（进入段 .9s，延迟 .4s 启动）---
   左区域：自左侧滑入——「左入左出」，与首页左栏 .b-left 统一 */
.bv-showcase.bv-in-sc-enter-active :deep(.sc-side){transition:transform var(--dur-slow) var(--ease-soft) var(--dur-mid)}
.bv-showcase.bv-in-sc-enter-from :deep(.sc-side){transform:translateX(-110%)}
/* 右区域：中区淡出后再淡入（.sc-frame 已包住 iframe，整体淡入即可，无需再单独延后显影） */
.bv-showcase.bv-in-sc-enter-active :deep(.sc-frame){transition:opacity var(--dur-slow) ease var(--dur-mid)}
.bv-showcase.bv-in-sc-enter-from :deep(.sc-frame){opacity:0}

/* --- 展示 → 首页/关于：离场（退出段 .4s）---
   与「首页→展示」严格镜像：左区向左移出（左出）、右区淡出至 0 */
.bv-showcase.bv-in-home-leave-active :deep(.sc-side){transition:transform var(--dur-mid) var(--ease-out)}
.bv-showcase.bv-in-home-leave-to :deep(.sc-side){transform:translateX(-110%)}
.bv-showcase.bv-in-home-leave-active :deep(.sc-frame){transition:opacity var(--dur-mid) ease}
.bv-showcase.bv-in-home-leave-to :deep(.sc-frame){opacity:0}

/* --- 展示 → 首页/关于：入场（进入段 .9s，延迟 .4s 启动）---
   两栏自两侧进入（左栏左入、右栏右入，纯位移，不去透明度）；中区延迟后淡入 */
.bv-cols.bv-in-home-enter-active .b-left,
.bv-cols.bv-in-home-enter-active .b-right{transition:transform var(--dur-slow) var(--ease-soft) var(--dur-mid)}
.bv-cols.bv-in-home-enter-from .b-left{transform:translateX(-110%)}
.bv-cols.bv-in-home-enter-from .b-right{transform:translateX(110%)}
.bv-cols.bv-in-home-enter-active .b-mid,
.bv-cols.bv-in-home-enter-active .split{transition:opacity var(--dur-slow) ease var(--dur-mid)}
.bv-cols.bv-in-home-enter-from .b-mid,
.bv-cols.bv-in-home-enter-from .split{opacity:0}
</style>
