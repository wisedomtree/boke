<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { aboutApi } from '@/api/about'
import TopBar from '@/components/TopBar.vue'
import Icon from '@/components/Ui/Icon'
import { SHOW_ITEMS, type ShowItem } from '@/blog/showcase-data'

const ui = useUiStore()

const items = ref<ShowItem[]>(SHOW_ITEMS)

const selected = ref<ShowItem>(items.value[0])
const aboutText = ref('')
const aboutLoaded = ref(false)

onMounted(async () => {
  try {
    const a = await aboutApi.get()
    aboutText.value = a.content
  } catch { /* 后端离线时用默认描述 */ }
  aboutLoaded.value = true
})

function pick(it: ShowItem) {
  selected.value = it
}
const descLines = computed(() =>
  selected.value.desc.split('\n').map((l) => ({ bullet: l.startsWith('- '), text: l.replace(/^- /, '') })))
</script>

<template>
  <div class="page-showcase" :data-theme="ui.theme">
    <TopBar />

    <div class="sc-stage-w">
      <!-- 左栏：项目导航（尺寸/位置与博客左栏一致） -->
      <aside class="sc-side">
        <div class="sc-side-head"><b>展示</b><span class="sc-count">{{ items.length }}</span></div>
        <div class="sc-cards">
          <button v-for="it in items" :key="it.id" class="sc-card" :class="{ active: selected.id === it.id }"
            @click="pick(it)">
            <span class="sc-emo">{{ it.emoji }}</span>
            <span class="sc-nm">{{ it.name }}</span>
            <span class="sc-tg">{{ it.tagline }}</span>
          </button>
        </div>
        <div class="sc-hint">项目持续更新，欢迎回来看看 👋</div>
      </aside>

      <!-- 中列+右列合并成一个完整区域 -->
      <main class="sc-combined">
        <div class="sc-hero" :style="{ background: selected.grad }">
          <div class="sc-hero-emo">{{ selected.emoji }}</div>
          <div class="sc-hero-in">
            <div class="sc-title">{{ selected.name }}</div>
            <div class="sc-sub">{{ selected.tagline }}</div>
            <div class="sc-tags">
              <span v-for="t in selected.tags" :key="t" class="sc-tag">{{ t }}</span>
            </div>
          </div>
        </div>

        <div class="sc-split">
          <!-- 正文（占主） -->
          <div class="sc-body">
            <div v-for="(l, i) in descLines" :key="i" class="sc-p" :class="l.bullet ? 'bullet' : ''">
              <span v-if="l.bullet" class="sc-dot"></span>{{ l.text }}
            </div>
          </div>

          <!-- 项目信息靠右 -->
          <aside class="sc-aside">
            <div class="sc-meta">
              <div class="sc-meta-e">{{ selected.emoji }}</div>
              <div class="sc-meta-t">项目信息</div>
              <div class="sc-meta-tags">
                <span v-for="t in selected.tags" :key="t" class="sc-mtag">{{ t }}</span>
              </div>
              <div class="sc-meta-note">{{ selected.note }}</div>
              <div class="sc-actions">
                <a v-if="selected.github && ui.showcaseGithub" class="btn sc-btn" :href="selected.github" target="_blank" rel="noopener">
                  <Icon name="github" :size="14" />GitHub
                </a>
                <button v-if="ui.showcaseDownload" class="btn sc-btn" @click="ui.toast('下载功能将在展示页完善后提供')">
                  <Icon name="download" :size="14" />下载
                </button>
              </div>
            </div>
            <template v-if="selected.id === 'boke' && aboutLoaded">
              <div class="sc-about">
                <div class="sc-about-t"><Icon name="doc" :size="13" />关于本项目</div>
                <pre class="sc-about-pre">{{ aboutText }}</pre>
              </div>
            </template>
          </aside>
        </div>
      </main>
    </div>
  </div>
</template>

<style scoped>
.page-showcase{--tb-top:0;--tb-h:58px;--tb-gap:14px;--sw:min(var(--blog-cap,2000px),calc(100% - 2*var(--pad,100px)));--tb-radius:0 0 var(--r-card,14px) var(--r-card,14px);--tb-edge-top:transparent;--tb-shadow:0 1px 2px rgba(31,35,60,.05);min-height:100vh;padding:calc(var(--tb-h, 58px) + var(--tb-gap, 14px)) 0 80px;background:linear-gradient(160deg,#F4F1FF,#EDF1FF);transition:background var(--dur-mid)}
.page-showcase[data-theme=dark]{background:#10131D}
.page-showcase .topbar{background:linear-gradient(180deg,rgba(255,255,255,.09),rgba(255,255,255,0) 40%),color-mix(in srgb,var(--glass-bg) calc(var(--tb-a,1) * 100%),transparent);backdrop-filter:saturate(1.6);-webkit-backdrop-filter:saturate(1.6);border-color:transparent;border-bottom:1px solid var(--line)}
.sc-stage-w{display:grid;grid-template-columns:var(--b-l,300px) minmax(0,1fr);gap:var(--gap,14px);align-items:flex-start;max-width:min(var(--blog-cap,2000px),calc(100% - 2*var(--pad,100px)));margin:0 auto;padding-inline:14px}
/* 左栏：项目导航 */
.sc-side{background:var(--surface-2);border:1px solid var(--line);border-radius:calc(var(--r-card,14px));box-shadow:var(--paper-shadow);padding:16px;display:flex;flex-direction:column;gap:12px}
/* 合并区 */
.sc-combined{display:flex;flex-direction:column;gap:var(--gap,14px);min-width:0}
.sc-split{display:grid;grid-template-columns:minmax(0,1fr) minmax(260px,38%);gap:var(--gap,14px);align-items:flex-start}
.sc-side-head{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:800}
.sc-count{font-size:11px;color:var(--ink-3);background:rgba(30,32,50,.07);border-radius:99px;padding:1px 8px}
.sc-cards{display:flex;flex-direction:column;gap:10px;max-height:52vh;overflow-y:auto;padding-right:2px}
.sc-card{display:flex;flex-direction:column;gap:3px;text-align:left;padding:14px;border-radius:13px;border:1px solid var(--line);background:var(--surface-2);cursor:pointer;transition:all var(--dur-fast)}
.sc-card:hover{transform:translateY(-2px);box-shadow:0 12px 26px -12px rgba(31,35,60,.25)}
.sc-card.active{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 14%,transparent)}
.sc-emo{font-size:24px}
.sc-nm{font-size:13.5px;font-weight:800;color:var(--ink)}
.sc-tg{font-size:11.5px;color:var(--ink-3);line-height:1.5}
.sc-hint{font-size:11px;color:var(--ink-3);text-align:center;padding-top:10px;border-top:1px solid var(--line)}
/* 合并区主展示：hero 通栏 */
.sc-hero{position:relative;border-radius:calc(var(--r-card,14px));padding:34px 30px;color:#fff;overflow:hidden;isolation:isolate;box-shadow:0 30px 60px -20px color-mix(in srgb,var(--brand) 50%,transparent);min-height:240px;display:flex;flex-direction:column;justify-content:flex-end}
.sc-hero::after{content:'';position:absolute;inset:0;background:radial-gradient(420px 260px at 85% -10%,rgba(255,255,255,.25),transparent 60%);pointer-events:none}
.sc-hero-emo{position:absolute;top:24px;right:26px;font-size:64px;opacity:.9;filter:drop-shadow(0 10px 18px rgba(0,0,0,.25))}
.sc-hero-in{position:relative;z-index:1}
.sc-title{font-size:24px;font-weight:800;letter-spacing:-.4px}
.sc-sub{font-size:13px;color:rgba(255,255,255,.85);margin-top:6px}
.sc-tags{display:flex;gap:7px;flex-wrap:wrap;margin-top:14px}
.sc-tag{font-size:10.5px;font-weight:700;background:rgba(255,255,255,.18);padding:3px 11px;border-radius:99px}
.sc-body{background:var(--surface-2);border:1px solid var(--line);border-radius:calc(var(--r-card,14px));box-shadow:var(--paper-shadow);padding:24px 26px}
.sc-p{font-size:13.5px;line-height:1.85;color:var(--ink-2);margin-bottom:9px}
.sc-p.bullet{display:flex;align-items:flex-start;gap:8px;margin-bottom:6px;color:var(--ink)}
.sc-dot{width:5px;height:5px;border-radius:50%;background:var(--brand);margin-top:9px;flex-shrink:0}
/* 右侧：项目信息卡（靠右）——高度与整个窗口等高，内容过多时内部滚动 */
.sc-aside{background:var(--surface-2);border:1px solid var(--line);border-radius:calc(var(--r-card,14px));box-shadow:var(--paper-shadow);padding:16px;display:flex;flex-direction:column;gap:12px;position:sticky;top:calc(var(--tb-h,58px) + var(--tb-gap,14px) + 8px);height:calc(100vh - var(--tb-h,58px) - var(--tb-gap,14px) - 8px - 40px)}
.sc-meta{display:flex;flex-direction:column;align-items:flex-start;gap:8px}
.sc-meta-e{font-size:34px;line-height:1}
.sc-meta-t{font-size:13px;font-weight:800;color:var(--ink)}
.sc-meta-tags{display:flex;gap:6px;flex-wrap:wrap;margin-top:2px}
.sc-mtag{font-size:10.5px;font-weight:700;color:var(--brand);background:color-mix(in srgb,var(--brand) 10%,transparent);padding:3px 10px;border-radius:99px}
.sc-meta-note{font-size:12px;color:var(--ink-3);line-height:1.7}
.sc-actions{display:flex;gap:10px;margin-top:6px;flex-wrap:wrap}
.sc-btn{background:var(--surface-2);color:var(--brand);font-size:12.5px;font-weight:700;padding:9px 18px;border-radius:10px;border:1px solid color-mix(in srgb,var(--brand) 20%,transparent);box-shadow:0 8px 20px -6px color-mix(in srgb,var(--brand) 30%,transparent)}
.sc-btn:hover{transform:translateY(-1px)}
.sc-about{margin-top:14px;border-top:1px dashed var(--line);padding-top:14px;flex:1;display:flex;flex-direction:column;min-height:0}
.sc-about-t{display:flex;align-items:center;gap:6px;font-size:11px;font-weight:800;color:var(--ink-3);text-transform:uppercase;letter-spacing:.5px;margin-bottom:8px}
.sc-about-t svg{width:13px;height:13px;color:var(--brand)}
.sc-about-pre{flex:1;min-height:0;font-size:11.5px;line-height:1.75;color:var(--ink-2);white-space:pre-wrap;font-family:var(--font);overflow:auto}
@media(max-width:1100px){.sc-stage-w{grid-template-columns:var(--b-l,300px) 1fr}.sc-aside{display:none}.sc-split{grid-template-columns:1fr}}
@media(max-width:800px){.sc-stage-w{grid-template-columns:1fr}.sc-side{display:none}}
</style>
