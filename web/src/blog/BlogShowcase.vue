<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useShowcaseStore } from '@/stores/showcase'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import Split from '@/components/Ui/Split.vue'

const sc = useShowcaseStore()
const ui = useUiStore()
const pick = ref('')
const sel = computed(() => sc.byId(pick.value))

// 选中项初始化/定位：优先消费首页精选卡传入的 showcasePick（消费后清空，防重复定位），
// 否则回退到清单首项。清单异步加载，故挂载后与 projects 变化时都要尝试消费。
function initPick() {
  const wanted = ui.showcasePick
  if (wanted && sc.byId(wanted)) { pick.value = wanted; ui.showcasePick = ''; return }
  if (!pick.value && sc.projects.length) pick.value = sc.projects[0].id
}
onMounted(async () => {
  await sc.load()
  initPick()
})
watch(() => sc.projects.length, initPick)
// immediate：openShowcase 可能先于本组件挂载写入 showcasePick，需在挂载时即消费
watch(() => ui.showcasePick, initPick, { immediate: true })
</script>

<template>
  <div class="bv-sc">
    <aside class="sc-side" :style="{ width: ui.cols.sc_l + 'px' }">
      <div class="sc-side-head"><b>项目展示</b><span class="sc-count">{{ sc.projects.length }}</span></div>
      <p class="sc-side-hint">点选左侧项目，右侧以整页方式展示上传的介绍页。</p>

      <div class="sc-cards">
        <!-- 卡片用 div[role=button] 而非 <button>：内部含 GitHub/下载两个 <a>，
             HTML 规范禁止 <button> 内嵌交互内容，否则各浏览器行为不一致 -->
        <div v-for="it in sc.projects" :key="it.id" class="sc-card" role="button" tabindex="0"
          :class="{ active: pick === it.id, hollow: !it.has_html }"
          @click="pick = it.id" @keydown.enter.prevent="pick = it.id" @keydown.space.prevent="pick = it.id">
          <span class="sc-nm">{{ it.name || '未命名项目' }}</span>
          <span class="sc-side-ops">
            <a v-if="it.github" class="sc-mini" :href="it.github" target="_blank" rel="noopener" title="GitHub"
              @click.stop><Icon name="github" :size="14" /></a>
            <a v-if="it.downloads.length" class="sc-mini" :href="it.downloads[0].url" title="下载发布包" @click.stop>
              <Icon name="download" :size="14" /></a>
          </span>
        </div>
      </div>
      <div v-if="!sc.loading && sc.projects.length === 0" class="sc-empty">尚未添加项目，可在「设置 → 展示」中新增。</div>
    </aside>

    <!-- 左右可拖拽：一条分隔条控制左列表宽度，右侧 frame 自动吃剩余；宽度独立于博客左栏并持久化。
         用 setCol 而非 v-model：后者会绕过 store 的持久化写入（列宽刷新后丢失） -->
    <Split :model-value="ui.cols.sc_l" :dir="1" :min="180" :max="420" @update:model-value="ui.setCol('sc_l', $event)" />

    <!-- 右区域就是「中间区域」：切到展示时它从博客中栏的矩形补间到整块展示区（宽 + 高同时变） -->
    <main class="sc-frame mid-face" data-mid-face="showcase">
      <div class="mid-body">
        <!-- sandbox：隔离作者上传的介绍页——不授予 allow-top-navigation，
             杜绝页面内 <a target="_top"> 之类把外层博客整页导航走（外层顶栏消失的隐患之一） -->
        <iframe v-if="sel && sel.has_html" class="sc-iframe" :src="sel.html_url" title="项目介绍页"
          referrerpolicy="no-referrer"
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox allow-downloads"></iframe>
        <div v-else class="sc-frame-empty">
          <div class="big">🌱</div>
          <div class="t">{{ sel ? sel.name : '选择左侧项目' }}</div>
          <div class="s" v-if="sel">该项目还没有介绍页。去「设置 → 展示」上传 HTML 后，这里会以整页方式展示。</div>
          <div class="s" v-else>从左侧选择一个项目，右侧会以整页 HTML 展示它的介绍。</div>
        </div>
      </div>
    </main>
  </div>
</template>

<style scoped>
/* 需求④：左右边界与博客首页严格对齐——左栏宽度取同一 --b-l，栏间缝隙取同一 --split-w，
   容器宽度与首页同为 --sw，于是左区域右边界＝首页左栏右边界、右区域左边界＝首页中栏左边界、
   右区域右边界＝首页右边栏右边界 */
/* 第53轮：改为 flex 布局——左列表定宽（可拖拽）＋一条分隔条＋右侧 frame 吃剩余宽度。
   不再有整页入场动画：进出方向由 BlogView 的 bv-swap 方向类驱动（见文件末尾的 sc-side 规则），
   右 frame 作为「统一中区」只做矩形补间（useMidMorph），避免「整页滑入 + 中区变形」叠加成双重位移。
   栏间不留 gap：缝隙的唯一来源是 Split（与首页三栏同口径，否则会叠加成双倍间距）。 */
.bv-sc{display:flex;align-items:stretch;width:100%;min-width:0}
/* 图层2：展示页两个区域与首页左栏(.lcard)/中栏(.blog-main)同材质——
   左区域对应 --l2-a，右区域对应 --surf-a，随「内容面通透度」滑杆联动 */
/* flex-shrink:0：宽度是用户拖拽结果（内联 px），不得被 frame 挤瘦；
   transform/opacity 过渡供「左列表整块从左侧滑入/滑出」使用（时长与全站统一） */
.sc-side{flex-shrink:0;background:color-mix(in srgb,var(--glass-bg) calc(var(--l2-a,1) * 100%),transparent);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);padding:16px;display:flex;flex-direction:column;gap:12px;
  transition:transform var(--dur-page) var(--ease-soft),opacity var(--dur-page) ease}
.sc-side-head{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:800}
.sc-count{font-size:11px;color:var(--ink-3);background:rgba(30,32,50,.07);border-radius:99px;padding:1px 8px}
.sc-side-hint{font-size:11px;color:var(--ink-3);line-height:1.55;margin-top:-4px}
.sc-cards{display:flex;flex-direction:column;gap:8px;max-height:60vh;overflow-y:auto;padding-right:2px}
/* 第45轮：项目卡是「区域内的卡片」→ 图层3，底色随容器面通透度，文字不受影响 */
.sc-card{position:relative;display:flex;align-items:center;gap:8px;text-align:left;padding:12px 13px;border-radius:12px;border:1px solid var(--line);background:color-mix(in srgb,var(--paper) calc(var(--l3-a,1) * 100%),transparent);cursor:pointer;transition:all var(--dur-fast)}
.sc-card:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
.sc-card:hover{transform:translateY(-1px);box-shadow:0 12px 24px -14px rgba(31,35,60,.28)}
.sc-card.active{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 14%,transparent)}
.sc-card.hollow{opacity:.72}
.sc-nm{flex:1;min-width:0;font-size:13.5px;font-weight:800;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sc-side-ops{display:flex;gap:4px;flex-shrink:0}
.sc-mini{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;color:var(--ink-2);background:rgba(30,32,50,.05);border:1px solid var(--line);transition:all var(--dur-fast)}
.sc-mini:hover{color:var(--brand);border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.sc-empty{font-size:12px;color:var(--ink-3);padding:10px 2px}
/* 右侧：单个大容器，iframe 整页展示上传的 HTML。
   高度精确吃满「顶栏 + 主区间距 + 底部内衬」后的剩余视口——让 .layer-blog 不产生溢出、
   不成为可滚动容器，从而 iframe 内锚点跳转不会连累外层滚动（顶栏/内容不位移）。
   图层2 材质 + 8px 内衬：iframe 页面本身不透明，留出玻璃包边让「内容面通透度」在此区域可见 */
.sc-frame{flex:1;min-width:0;position:relative;background:color-mix(in srgb,var(--glass-bg) calc(var(--surf-a,1) * 100%),transparent);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);overflow:hidden;padding:8px;height:calc(100vh - var(--tb-h,58px) - 16px * var(--mgap,1) - 16px);min-height:420px;display:flex}
/* 内容层：只负责显隐（.mid-face 负责矩形补间，见 app.css 的统一中区段） */
.sc-frame .mid-body{flex:1;min-width:0;display:flex}
.sc-iframe{width:100%;height:100%;border:0;display:block;background:#fff;border-radius:calc(var(--r-wid) - 8px)}
.sc-frame-empty{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;padding:48px 24px;text-align:center}
.sc-frame-empty .big{font-size:42px}
.sc-frame-empty .t{font-size:16px;font-weight:800;color:var(--ink)}
.sc-frame-empty .s{font-size:12.5px;color:var(--ink-3);line-height:1.7;max-width:420px}
/* ===== 第53轮：左列表的进出（方向类挂在 BlogView 的 .bv-content 上，严格镜像）=====
   fwd（三栏 → 展示）：左列表从左侧滑入，错半拍起（等右侧 frame 先扩开，避免两处位移同时抢注意力）；
   back（展示 → 三栏）：左列表整块向左滑出，同时右 frame 收窄回中栏（矩形由 useMidMorph 补间）。 */
/* 左列表同样要推到「屏幕外」而不是「舞台外」（见 app.css 的 --edge-x 注释）。
   第55轮：进入方向不再淡入（淡入过程中列表是半透明的，会把身下正在滑出的博客左栏透出来 → 残影）；
   它改为整块不透明地从屏外滑入、像帘子一样盖住离场者。离开方向把淡出压到行程末端，
   让列表看得见地滑到屏幕边缘再消失。 */
.bv-dir-fwd .bv-swap-enter-from .sc-side{transform:translateX(calc(-100% - var(--split-w,11px) - var(--edge-x,0px)))}
.bv-dir-fwd .bv-swap-enter-active .sc-side{transition-delay:calc(var(--dur-page) * .18)}
.bv-dir-fwd .bv-swap-leave-to .sc-side,
.bv-dir-back .bv-swap-leave-to .sc-side{opacity:0;transform:translateX(calc(-100% - var(--split-w,11px) - var(--edge-x,0px)));
  transition:transform var(--dur-page) var(--ease-soft),opacity var(--dur-fast) ease calc(var(--dur-page) * .62)}
/* 展示 ↔ 工作台共用 fwd：右侧是同一块中区面（矩形由 useMidMorph 补间），
   离场 frame 必须瞬间隐去，否则旧 iframe/面板会与新面重叠 */
.bv-dir-fwd .bv-swap-leave-to .sc-frame,
.bv-dir-back .bv-swap-leave-to .sc-frame{opacity:0;
  transition:width var(--dur-page) var(--ease-soft),height var(--dur-page) var(--ease-soft),opacity 0s linear}
.bv-dir-fwd .bv-swap-leave-to .split,
.bv-dir-back .bv-swap-leave-to .split{opacity:0;transition:opacity 0s linear}
/* 窄屏：只剩右 frame（它仍是中区，照常补间） */
@media(max-width:900px){.sc-side{display:none}}
</style>