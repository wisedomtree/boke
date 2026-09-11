<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useShowcaseStore } from '@/stores/showcase'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'

const sc = useShowcaseStore()
const ui = useUiStore()
const pick = ref('')
const frameLoaded = ref(false)
const sel = computed(() => sc.byId(pick.value))

function initPick() {
  if (!pick.value && sc.projects.length) {
    pick.value = sc.byId(ui.showcasePick) ? ui.showcasePick : sc.projects[0].id
  }
}
onMounted(async () => {
  await sc.load()
  initPick()
})
watch(() => sc.projects.length, initPick)
// 首页精选项目卡 → 就地定位：切到展示页并选中该项目，消费后清空防重复定位
watch(() => ui.showcasePick, (id) => {
  if (id && sc.byId(id)) pick.value = id
  if (id) ui.showcasePick = ''
})
</script>

<template>
  <div class="bv-sc">
    <aside class="sc-side">
      <div class="sc-side-head"><b>项目展示</b><span class="sc-count">{{ sc.projects.length }}</span></div>
      <p class="sc-side-hint">点选左侧项目，右侧以整页方式展示上传的介绍页。</p>

      <div class="sc-cards">
        <button v-for="it in sc.projects" :key="it.id" class="sc-card"
          :class="{ active: pick === it.id, hollow: !it.has_html }" @click="pick = it.id">
          <span class="sc-nm">{{ it.name || '未命名项目' }}</span>
          <span class="sc-side-ops">
            <a v-if="it.github" class="sc-mini" :href="it.github" target="_blank" rel="noopener" title="GitHub"
              @click.stop><Icon name="github" :size="14" /></a>
            <a v-if="it.downloads.length" class="sc-mini" :href="it.downloads[0].url" title="下载发布包" @click.stop>
              <Icon name="download" :size="14" /></a>
          </span>
        </button>
      </div>
      <div v-if="!sc.loading && sc.projects.length === 0" class="sc-empty">尚未添加项目，可在「设置 → 展示」中新增。</div>
    </aside>

    <main class="sc-frame">
      <iframe v-if="sel && sel.has_html" class="sc-iframe" :src="sel.html_url" @load="frameLoaded = true"
        referrerpolicy="no-referrer"></iframe>
      <div v-else class="sc-frame-empty">
        <div class="big">🌱</div>
        <div class="t">{{ sel ? sel.name : '选择左侧项目' }}</div>
        <div class="s" v-if="sel">该项目还没有介绍页。去「设置 → 展示」上传 HTML 后，这里会以整页方式展示。</div>
        <div class="s" v-else>从左侧选择一个项目，右侧会以整页 HTML 展示它的介绍。</div>
      </div>
    </main>
  </div>
</template>

<style scoped>
/* 需求④：左右边界与博客首页严格对齐——左栏宽度取同一 --b-l，栏间缝隙取同一 --split-w，
   容器宽度与首页同为 --sw，于是左区域右边界＝首页左栏右边界、右区域左边界＝首页中栏左边界、
   右区域右边界＝首页右边栏右边界 */
.bv-sc{display:grid;grid-template-columns:var(--b-l,300px) minmax(0,1fr);gap:var(--split-w,11px);width:100%}
/* 图层2：展示页两个区域与首页左栏(.lcard)/中栏(.blog-main)同材质——
   左区域对应 --l2-a，右区域对应 --surf-a，随「内容面通透度」滑杆联动 */
.sc-side{background:var(--glass-sheen),color-mix(in srgb,var(--glass-bg) calc(var(--l2-a,1) * 100%),transparent);backdrop-filter:var(--glass-filter,none);-webkit-backdrop-filter:var(--glass-filter,none);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);padding:16px;display:flex;flex-direction:column;gap:12px}
.sc-side-head{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:800}
.sc-count{font-size:11px;color:var(--ink-3);background:rgba(30,32,50,.07);border-radius:99px;padding:1px 8px}
.sc-side-hint{font-size:11px;color:var(--ink-3);line-height:1.55;margin-top:-4px}
.sc-cards{display:flex;flex-direction:column;gap:8px;max-height:60vh;overflow-y:auto;padding-right:2px}
.sc-card{position:relative;display:flex;align-items:center;gap:8px;text-align:left;padding:12px 13px;border-radius:12px;border:1px solid var(--line);background:var(--paper);cursor:pointer;transition:all var(--dur-fast)}
.sc-card:hover{transform:translateY(-1px);box-shadow:0 12px 24px -14px rgba(31,35,60,.28)}
.sc-card.active{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 14%,transparent)}
.sc-card.hollow{opacity:.72}
.sc-nm{flex:1;min-width:0;font-size:13.5px;font-weight:800;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sc-side-ops{display:flex;gap:4px;flex-shrink:0}
.sc-mini{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;color:var(--ink-2);background:rgba(30,32,50,.05);border:1px solid var(--line);transition:all var(--dur-fast)}
.sc-mini:hover{color:var(--brand);border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.sc-empty{font-size:12px;color:var(--ink-3);padding:10px 2px}
/* 右侧：单个大容器，iframe 整页展示上传的 HTML；高度与整窗一致（扣除顶栏）
   图层2 材质 + 8px 内衬：iframe 页面本身不透明，留出玻璃包边让「内容面通透度」在此区域可见 */
.sc-frame{position:relative;background:var(--glass-sheen),color-mix(in srgb,var(--glass-bg) calc(var(--surf-a,1) * 100%),transparent);backdrop-filter:var(--glass-filter,none);-webkit-backdrop-filter:var(--glass-filter,none);border:1px solid var(--line);border-radius:var(--r-wid);box-shadow:var(--sh-card);overflow:hidden;padding:8px;height:calc(100vh - var(--tb-h,58px) - 26px);min-height:520px;display:flex}
.sc-iframe{width:100%;height:100%;border:0;display:block;background:#fff;border-radius:calc(var(--r-wid) - 8px)}
.sc-frame-empty{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;padding:48px 24px;text-align:center}
.sc-frame-empty .big{font-size:42px}
.sc-frame-empty .t{font-size:16px;font-weight:800;color:var(--ink)}
.sc-frame-empty .s{font-size:12.5px;color:var(--ink-3);line-height:1.7;max-width:420px}
@media(max-width:900px){.bv-sc{grid-template-columns:1fr}.sc-side{display:none}}
</style>