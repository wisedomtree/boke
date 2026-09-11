<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useUiStore, type WidgetItem } from '@/stores/ui'
import { useShowcaseStore } from '@/stores/showcase'
import Icon from '@/components/Ui/Icon'
import WidgetBox from '@/components/widgets/WidgetBox.vue'
import WidgetConfig from '@/components/widgets/WidgetConfig.vue'
import { SYSTEM_WIDGETS } from '@/components/widgets/registry'
import { aboutApi } from '@/api/about'

const ui = useUiStore()
const sc = useShowcaseStore()

// ---- 展示页项目管理 ----
onMounted(async () => {
  try { await sc.load() } catch { /* 后端离线时保持空 */ }
  if (!sc.projects.length) scEditing.value = true   // 空清单时自动展开「新增项目」
})
const scForm = reactive({ id: '', name: '', github: '' })
const scEditing = ref(false)
function scEdit(p?: { id: string; name: string; github: string }) {
  if (p) { scForm.id = p.id; scForm.name = p.name; scForm.github = p.github || '' }
  else { scForm.id = ''; scForm.name = ''; scForm.github = '' }
  scEditing.value = true
}
async function scUpsert() {
  if (!scForm.name.trim()) { ui.toast('请填写项目名称'); return }
  try {
    await sc.upsert({ id: scForm.id || undefined, name: scForm.name.trim(), github: scForm.github.trim() })
    ui.toast('项目已保存')
    scEditing.value = false
  } catch { ui.toast('保存失败') }
}
async function scRemove(id: string) {
  if (!window.confirm('删除该项目及其介绍页 / 发布包？')) return
  try { await sc.remove(id); ui.toast('项目已删除') }
  catch { ui.toast('删除失败') }
}
const scHtmlInput = ref<Record<string, HTMLInputElement | null>>({})
const scDlInput = ref<Record<string, HTMLInputElement | null>>({})
async function scUploadHtml(id: string, ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0]
  if (!f) return
  try { await sc.uploadHtml(id, f); ui.toast('介绍页已更新') }
  catch { ui.toast('上传失败') }
  (ev.target as HTMLInputElement).value = ''
}
async function scUploadDl(id: string, ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0]
  if (!f) return
  try { await sc.uploadDownload(id, f); ui.toast('发布包已上传') }
  catch { ui.toast('上传失败') }
  (ev.target as HTMLInputElement).value = ''
}
async function scRemoveDl(id: string, name: string) {
  try { await sc.removeDownload(id, name); ui.toast('已移除发布包') }
  catch { ui.toast('移除失败') }
}

// ---- 关于页编辑 ----
const aboutText = ref('')
const aboutLoaded = ref(false)
const aboutSaving = ref(false)
onMounted(async () => {
  try { const a = await aboutApi.get(); aboutText.value = a.content } catch { /* 保留空 */ }
  aboutLoaded.value = true
})
async function saveAbout() {
  aboutSaving.value = true
  try { await aboutApi.update(aboutText.value); ui.toast('关于页已保存') }
  catch { ui.toast('保存失败') }
  aboutSaving.value = false
}

// ---- 博客侧栏列宽（作者默认）----
function applySideW(side: 'b_l' | 'b_r', v: number) {
  ui.setCol(side, v)
}

// 滑杆填充进度（T25）：--p 供 .set-range 轨道渐变使用
function rangeStyle(v: number, max = 100, min = 0) {
  const p = ((v - min) / (max - min)) * 100
  return { '--p': Math.max(0, Math.min(100, p)).toFixed(1) + '%' } as Record<string, string>
}

// ---- 博客配置子标签 ----
const blogTabs: { k: 'blog' | 'sidebar' | 'showcase' | 'about'; t: string; ic: 'blog' | 'list' | 'eye' | 'doc' }[] = [
  { k: 'blog', t: '博客', ic: 'blog' },
  { k: 'sidebar', t: '侧边栏管理', ic: 'list' },
  { k: 'showcase', t: '展示', ic: 'eye' },
  { k: 'about', t: '关于', ic: 'doc' },
]

// ---- 侧栏组件管理（按页面方案：首页/详情/关于）----
const wpTabs: { k: 'home' | 'detail' | 'about'; t: string }[] = [
  { k: 'home', t: '首页' },
  { k: 'detail', t: '详情' },
  { k: 'about', t: '关于' },
]
const sortedWidgets = () => [...ui.pageWidgets]
function moveWidget(w: WidgetItem, dir: -1 | 1) {
  const list = [...ui.pageWidgets]
  const i = list.findIndex((x) => x.id === w.id)
  const j = i + dir
  if (j < 0 || j >= list.length) return
  const t = list[i].order
  list[i].order = list[j].order
  list[j].order = t
  ui.saveWidgets(list)
}
function changeWidgetSlot(w: WidgetItem, slot: 'left' | 'right') {
  w.slot = slot
  ui.saveWidgets([...ui.pageWidgets])
}
const addingWidget = ref(false)
const customName = ref('')
const customSlot = ref<'left' | 'right'>('right')
const addableRegistry = computed(() =>
  SYSTEM_WIDGETS.filter((d) => !ui.pageWidgets.some((w) => w.id === d.id)))
function addFromRegistry(d: { id: string; type: 'system' | 'plugin'; title: string; slot: 'left' | 'right'; defaultConfig?: Record<string, unknown> }) {
  ui.addWidget(d)
  ui.toast(`已添加组件：${d.title}`)
  addingWidget.value = false
}
function addCustom() {
  const t = customName.value.trim()
  if (!t) { ui.toast('请填写组件名称'); return }
  ui.addWidget({ type: 'plugin', title: t, slot: customSlot.value })
  customName.value = ''
  ui.toast(`已添加自定义组件：${t}`)
  addingWidget.value = false
}
function deleteWidget(w: WidgetItem) {
  ui.removeWidget(w.id)
  ui.toast(`已移除组件：${w.title}`)
}
const wcRefs = ref<Record<string, InstanceType<typeof WidgetConfig> | null>>({})
function saveWidgetConfig(w: WidgetItem) { wcRefs.value[w.id]?.save() }
function revertWidgetConfig(w: WidgetItem) { wcRefs.value[w.id]?.revert() }
</script>

<template>
  <div class="set-subtabs">
    <button v-for="t in blogTabs" :key="t.k" class="set-subtab" :class="{ active: ui.blogTab === t.k }"
      @click="ui.setBlogTab(t.k)">
      <Icon :name="t.ic" :size="13" />{{ t.t }}
    </button>
  </div>

  <!-- 博客：三栏舞台 -->
  <template v-if="ui.blogTab === 'blog'">
    <div class="sp-block">
      <div class="spb-t">三栏舞台</div>
      <div class="set-row"><span class="set-t">三栏总宽上限</span><span class="set-v">{{ ui.blogCap }}px</span></div>
      <input class="set-range" type="range" min="1200" max="2400" step="20" :value="ui.blogCap" :style="rangeStyle(ui.blogCap, 2400, 1200)"
        @input="ui.setBlogCap(Number(($event.target as HTMLInputElement).value))" />
      <div class="set-hint">博客首页整个三栏舞台的最大宽度，默认 2000px；窗口不足时自动收缩。</div>
      <div class="set-row"><span class="set-t">左栏宽度</span><span class="set-v">{{ ui.cols.b_l }}px</span></div>
      <input class="set-range" type="range" min="200" max="420" step="4" :value="ui.cols.b_l" :style="rangeStyle(ui.cols.b_l, 420, 200)"
        @input="applySideW('b_l', Number(($event.target as HTMLInputElement).value))" />
      <div class="set-row"><span class="set-t">右栏宽度</span><span class="set-v">{{ ui.cols.b_r }}px</span></div>
      <input class="set-range" type="range" min="200" max="420" step="4" :value="ui.cols.b_r" :style="rangeStyle(ui.cols.b_r, 420, 200)"
        @input="applySideW('b_r', Number(($event.target as HTMLInputElement).value))" />
    </div>

    <div class="sp-block">
      <div class="spb-t">侧栏筛选显隐</div>
      <div class="set-row"><span class="set-t">分类</span>
        <button class="switch" :class="{ on: ui.showCats }" @click="ui.setShowCats(!ui.showCats)"><i></i></button></div>
      <div class="set-row"><span class="set-t">标签</span>
        <button class="switch" :class="{ on: ui.showTags }" @click="ui.setShowTags(!ui.showTags)"><i></i></button></div>
      <div class="set-hint">控制博客左栏分类/标签展示；具体条目在「侧边栏管理」中增删、排序。</div>
    </div>

    <div class="sp-block">
      <div class="spb-t">首页精选项目</div>
      <div class="set-row"><span class="set-t">显示精选项目</span>
        <button class="switch" :class="{ on: ui.showHomeProject }" @click="ui.showHomeProject = !ui.showHomeProject; ui.persist()"><i></i></button></div>
      <div class="set-hint" style="margin-bottom:4px">首页欢迎语下方展示的项目卡片，内容来自展示页的项目清单（后端文件化，非写死）。</div>
      <div class="hp-grid">
        <button v-for="it in sc.projects" :key="it.id" class="hp-card" :class="{ active: ui.showHomeProject && ui.homeProject === it.id }"
          @click="ui.setHomeProject(it.id, true)">
          <span class="hp-emo">{{ it.has_html ? '✦' : '🌱' }}</span>
          <span class="hp-nm">{{ it.name || '未命名项目' }}</span>
        </button>
        <div v-if="!sc.projects.length" class="set-hint">暂无项目，先在「设置 → 展示」新增项目后即可挑选。</div>
      </div>
    </div>

    <div class="sp-block">
      <div class="spb-t">文章阅读</div>
      <div class="set-row"><span class="set-t">显示行号（IDE 式）</span>
        <button class="switch" :class="{ on: ui.docLineNos }" @click="ui.setDocLines(!ui.docLineNos, ui.docLineStep)"><i></i></button></div>
      <div class="set-row"><span class="set-t">行号间隔</span><span class="set-v">每 {{ ui.docLineStep }} 行</span></div>
      <div class="seg">
        <button v-for="s in [1, 5, 10]" :key="s" class="seg-btn" :class="{ active: ui.docLineStep === s }"
          @click="ui.setDocLines(true, s)">{{ s }}</button>
      </div>
      <div class="set-hint">文章详情与阅读器左侧显示行号（如 IDE），可切换每 1 / 5 / 10 行显示数字。</div>
    </div>
  </template>

  <!-- 侧边栏管理 -->
  <template v-else-if="ui.blogTab === 'sidebar'">
    <div class="set-subtabs" style="margin-bottom:12px">
      <button v-for="p in wpTabs" :key="p.k" class="set-subtab" :class="{ active: ui.widgetPage === p.k }"
        @click="ui.setWidgetPage(p.k)">
        {{ p.t }}
      </button>
    </div>
    <div class="sb-hd">
      <span class="sb-count">{{ wpTabs.find((p) => p.k === ui.widgetPage)?.t }}页 · 侧边栏组件（{{ ui.pageWidgets.length }}）</span>
      <div style="display:flex;align-items:center;gap:8px">
        <span class="sb-hint">右侧按钮调整顺序 / 换栏</span>
        <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" @click="addingWidget = !addingWidget">
          <Icon :name="addingWidget ? 'close' : 'plus'" :size="13" />{{ addingWidget ? '收起' : '添加组件' }}
        </button>
      </div>
    </div>
    <div class="set-hint" style="margin-bottom:2px">三套页面方案各自独立：首页 / 文章详情 / 关于。每个组件卡片为左右两个独立圆角容器——左侧含操作栏与配置，右侧为真实组件样式与状态；设置页右侧展示该方案在博客中的排序与组合效果。</div>

    <div v-if="addingWidget" class="add-w">
      <template v-if="addableRegistry.length">
        <div class="aw-t">从组件库补齐</div>
        <div class="aw-grid">
          <button v-for="d in addableRegistry" :key="d.id" class="aw-card" @click="addFromRegistry(d)">
            <b>{{ d.title }}</b><span>{{ d.desc }}</span>
          </button>
        </div>
      </template>
      <div class="aw-t">新建自定义组件</div>
      <div class="aw-custom">
        <input v-model="customName" style="flex:1;min-width:0" class="ed-mini" placeholder="组件名称，如：友情链接" maxlength="30" />
        <select v-model="customSlot" class="wgt-slot">
          <option value="left">左栏</option>
          <option value="right">右栏</option>
        </select>
        <button class="btn btn-primary" style="padding:6px 12px;font-size:12px" @click="addCustom">
          <Icon name="plus" :size="12" />添加
        </button>
      </div>
      <div class="set-hint">自定义组件以占位卡片呈现，内容与数据可在后续版本接入。</div>
    </div>

    <div v-for="w in sortedWidgets()" :key="w.id" class="wd-card" :class="{ off: !w.enabled }">
      <div class="wd-pair" :class="{ dim: !w.enabled }">
        <div class="wd-pair-config">
          <div class="wd-head">
            <div class="wd-nm">
              <span class="ak-dot" :class="{ on: w.enabled }"></span>{{ w.title }}
              <span class="ak-prov">{{ w.type === 'plugin' ? '增量' : '系统' }}</span>
            </div>
            <div class="wd-ops">
              <span class="miniset">
                <button class="btn mini ok" :disabled="!wcRefs[w.id]?.dirty" @click="saveWidgetConfig(w)">保存</button>
                <button class="btn mini" :disabled="!wcRefs[w.id]?.dirty" @click="revertWidgetConfig(w)">取消</button>
              </span>
              <span class="wd-div"></span>
              <select class="wgt-slot" :value="w.slot"
                @change="changeWidgetSlot(w, ($event.target as HTMLSelectElement).value as 'left' | 'right')">
                <option value="left">左栏</option>
                <option value="right">右栏</option>
              </select>
              <button class="icon-btn" title="上移" @click="moveWidget(w, -1)"><Icon name="arrow-back" :size="12" /></button>
              <button class="icon-btn" title="下移" @click="moveWidget(w, 1)"><Icon name="arrow-r" :size="12" /></button>
              <button class="icon-btn" title="删除" @click="deleteWidget(w)"><Icon name="close" :size="13" /></button>
              <button class="switch sm" :class="{ on: w.enabled }" @click="ui.toggleWidget(w.id)"><i></i></button>
            </div>
          </div>
          <div class="wd-config-body">
            <WidgetConfig :ref="(el: any) => (wcRefs[w.id] = el)" :wid="w" />
          </div>
        </div>
        <div class="wd-pair-show">
          <div class="widget-c" :style="{ width: (w.slot === 'left' ? ui.cols.b_l : ui.cols.b_r) + 'px' }">
            <WidgetBox :wid="w" />
          </div>
        </div>
      </div>
    </div>
    <div v-if="ui.pageWidgets.length === 0" class="set-hint">该方案暂无组件，点「添加组件」补齐。</div>
  </template>

  <!-- 展示 -->
  <template v-else-if="ui.blogTab === 'showcase'">
    <div class="sp-block">
      <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
        <span>项目清单（{{ sc.projects.length }}）</span>
        <button class="btn btn-ghost" style="padding:5px 12px;font-size:12px" @click="scEdit()">
          <Icon name="plus" :size="13" />新增项目
        </button>
      </div>
      <div class="set-hint" style="margin-bottom:4px">展示页卡片呈「项目名 + GitHub/下载」，右侧整页加载每个项目上传的介绍 HTML，更新只做增删。</div>

      <div v-if="scEditing" class="sp-block" style="border:1px dashed rgba(94,92,230,.35);border-radius:12px;background:rgba(94,92,230,.035)">
        <div class="spb-t">{{ scForm.id ? '编辑项目' : '新增项目' }}</div>
        <label class="fld"><span>项目名称</span>
          <input v-model="scForm.name" placeholder="如：Boke · 知识博客" maxlength="80" /></label>
        <label class="fld"><span>GitHub 地址</span>
          <input v-model="scForm.github" placeholder="https://github.com/…" /></label>
        <div style="display:flex;gap:8px">
          <button class="btn btn-primary save-btn" style="flex:1" @click="scUpsert"><Icon name="check" :size="14" />保存</button>
          <button class="btn btn-ghost" style="flex:1" @click="scEditing = false">取消</button>
        </div>
      </div>
    </div>

    <div v-if="sc.projects.length === 0 && !scEditing" class="set-hint">暂无项目，点「新增项目」创建。保存后即可在项目卡内上传「介绍 HTML」与「发布包」。</div>

    <div v-for="p in sc.projects" :key="p.id" class="sc-project">
      <div class="scp-head">
        <div class="scp-idx">{{ sc.projects.indexOf(p) + 1 }}</div>
        <div class="scp-name">
          <div class="scp-t">{{ p.name }}</div>
          <div class="scp-mt">{{ p.github ? p.github : '未设置 GitHub' }} · {{ p.has_html ? '已有介绍页' : '缺介绍页' }}</div>
        </div>
        <div class="scp-ops">
          <button class="icon-btn" title="编辑" @click="scEdit(p)"><Icon name="pencil" :size="13" /></button>
          <button class="icon-btn danger" title="删除" @click="scRemove(p.id)"><Icon name="close" :size="13" /></button>
        </div>
      </div>
      <div class="scp-files">
        <div class="scp-file">
          <span class="scp-f-l">介绍 HTML</span>
          <span class="scp-f-bd">
            <button class="btn btn-ghost" style="padding:5px 11px;font-size:12px" @click="scHtmlInput[p.id]?.click()">
              <Icon :name="p.has_html ? 'undo' : 'plus'" :size="13" />{{ p.has_html ? '更换' : '上传' }}
            </button>
            <a v-if="p.html_url" :href="p.html_url" target="_blank" rel="noopener" class="scp-f-open">预览</a>
          </span>
          <input :ref="(el: any) => (scHtmlInput[p.id] = el)" type="file" accept=".html,.htm" style="display:none"
            @change="scUploadHtml(p.id, $event)" />
        </div>
        <div class="scp-file">
          <span class="scp-f-l">发布包</span>
          <span class="scp-f-bd">
            <button class="btn btn-ghost" style="padding:5px 11px;font-size:12px" @click="scDlInput[p.id]?.click()">
              <Icon name="plus" :size="13" />上传
            </button>
            <a v-for="d in p.downloads" :key="d.name" :href="d.url" class="scp-f-dl" :title="d.name" download>
              <Icon name="download" :size="12" /><span class="dl-nm">{{ d.name }}</span>
              <i class="dl-x" @click.capture.stop.prevent="scRemoveDl(p.id, d.name)">×</i>
            </a>
          </span>
          <input :ref="(el: any) => (scDlInput[p.id] = el)" type="file" style="display:none"
            @change="scUploadDl(p.id, $event)" />
        </div>
      </div>
    </div>
  </template>

  <!-- 关于 -->
  <template v-else-if="ui.blogTab === 'about'">
    <div class="sp-block">
      <div class="spb-t">关于页内容</div>
      <div class="set-hint" style="margin-bottom:2px">展示在博客「关于」页，事实来源为知识库根目录 about.md。</div>
      <textarea v-model="aboutText" :disabled="!aboutLoaded" rows="8" class="sp-about"
        placeholder="用 Markdown 描述本项目…"></textarea>
      <button class="btn btn-primary save-btn" :disabled="aboutSaving" @click="saveAbout">
        <Icon name="check" :size="13" />{{ aboutSaving ? '保存中…' : '保存关于页' }}
      </button>
    </div>
  </template>
</template>

<style scoped>
/* 设置子标签（知识库/博客共用；此处为博客配置） */
.set-subtabs{display:flex;gap:3px;margin-bottom:16px;padding:4px;border-radius:13px;background:rgba(30,32,50,.05);border:1px solid rgba(30,32,50,.06)}
.set-subtab{flex:1;display:inline-flex;align-items:center;justify-content:center;gap:5px;padding:9px 4px;border-radius:10px;font-size:12.5px;font-weight:700;color:var(--ink-2);background:transparent;border:1px solid transparent;cursor:pointer;transition:all var(--dur-fast);white-space:nowrap}
.set-subtab svg{width:13px;height:13px}
.set-subtab:hover{color:var(--ink);background:rgba(30,32,50,.05)}
.set-subtab.active{background:var(--paper);color:var(--brand);border-color:rgba(94,92,230,.16);box-shadow:0 3px 10px -3px rgba(31,35,60,.25)}
.sb-hd{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.sb-count{font-size:14px;font-weight:800}
.sb-hint{font-size:11px;color:var(--ink-3)}
.wd-card{background:transparent;border:none;box-shadow:none;padding-bottom:16px;margin-bottom:16px;border-bottom:1px solid var(--line)}
.wd-card:last-child{border-bottom:none;padding-bottom:0;margin-bottom:0}
.wd-card.off{opacity:.72}
.wd-pair{display:grid;grid-template-columns:1fr 1fr;align-items:center;min-width:680px;transition:opacity var(--dur-fast)}
.wd-pair.dim{opacity:.55}
.wd-pair-config{border:1px solid var(--line);border-radius:14px;background:var(--paper);box-shadow:var(--paper-shadow);overflow:hidden;display:flex;flex-direction:column;min-width:0;margin-right:14px}
.wd-head{display:flex;flex-direction:column;gap:8px;padding:10px 12px;border-bottom:1px solid var(--line);background:rgba(30,32,50,.02)}
.wd-nm{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;color:var(--ink)}
.wd-ops{display:flex;align-items:center;gap:2px;flex-wrap:wrap}
.wd-config-body{padding:12px;overflow-y:auto;max-height:420px;display:flex;flex-direction:column;gap:10px}
.wd-pair-show{display:flex;justify-content:center;padding:4px 0}
.wd-pair-show :deep(.widget-c){max-width:100%}
.miniset{display:inline-flex;align-items:center;gap:4px;margin-right:2px}
.wd-ops .btn.mini{display:inline-flex;align-items:center;gap:3px;padding:3px 9px;font-size:11px;font-weight:700;border-radius:7px;border:1px solid rgba(30,32,50,.14);background:var(--paper);color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast);line-height:1}
.wd-ops .btn.mini:hover:not(:disabled){color:var(--ink);border-color:rgba(31,35,60,.3)}
.wd-ops .btn.mini:disabled{opacity:.38;cursor:default}
.wd-ops .btn.mini.ok{color:#fff;background:var(--brand);border-color:transparent}
.wd-ops .btn.mini.ok:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 4px 10px -4px rgba(94,92,230,.5)}
.wd-div{width:1px;height:16px;background:var(--line);margin:0 4px}
.add-w{border:1px dashed rgba(94,92,230,.35);border-radius:12px;padding:12px 14px;margin-bottom:12px;background:rgba(94,92,230,.035);display:flex;flex-direction:column;gap:10px}
.aw-t{font-size:11px;font-weight:800;color:var(--ink-3);letter-spacing:.3px}
.aw-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.aw-card{display:flex;flex-direction:column;gap:3px;text-align:left;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--paper);cursor:pointer;transition:all var(--dur-fast)}
.aw-card b{font-size:12.5px;color:var(--ink)}
.aw-card span{font-size:10.5px;color:var(--ink-3);line-height:1.45}
.aw-card:hover{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.1)}
.aw-custom{display:flex;gap:8px;align-items:center}
.ed-mini{height:30px;padding:0 10px;border:1px solid rgba(30,32,50,.13);border-radius:8px;font-size:12px;outline:none;background:var(--paper);color:var(--ink)}
.ed-mini:focus{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.12)}
/* 列表项共享（AK 点/标签） */
.ak-nm{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;color:var(--ink)}
.ak-dot{width:8px;height:8px;border-radius:50%;background:rgba(30,32,50,.18);flex-shrink:0}
.ak-dot.on{background:var(--mint);box-shadow:0 0 0 3px rgba(48,209,88,.18)}
.ak-prov{font-size:10.5px;font-weight:600;color:var(--ink-3);background:rgba(30,32,50,.06);padding:2px 8px;border-radius:99px}
.wgt-slot{border:1px solid rgba(30,32,50,.13);border-radius:7px;font-size:11px;padding:4px 6px;outline:none;background:var(--paper);color:var(--ink-2);margin-right:2px}
.wgt-slot:focus{border-color:var(--brand)}
.switch.sm{width:34px;height:19px}
.switch.sm i{width:15px;height:15px}
.switch.sm.on i{left:17px}
.sp-about{border:1px solid rgba(30,32,50,.13);border-radius:12px;padding:12px 14px;font-size:13px;line-height:1.7;outline:none;background:var(--paper);color:var(--ink);resize:vertical;font-family:var(--mono);min-height:150px}
.sp-about:focus{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.12)}
.hp-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.hp-card{display:flex;align-items:center;gap:8px;padding:9px 11px;border:1px solid var(--line);border-radius:10px;background:var(--paper);cursor:pointer;transition:all var(--dur-fast);text-align:left}
.hp-card:hover{border-color:rgba(94,92,230,.35)}
.hp-card.active{border-color:var(--brand);box-shadow:0 0 0 3px rgba(94,92,230,.12)}
.hp-emo{font-size:17px}
.hp-nm{font-size:12.5px;font-weight:700;color:var(--ink)}
.sc-project{border:1px solid var(--line);border-radius:13px;background:var(--paper);box-shadow:var(--sh-card);padding:12px 14px;margin-bottom:12px;display:flex;flex-direction:column;gap:12px}
.scp-head{display:flex;align-items:center;gap:10px}
.scp-idx{width:22px;height:22px;border-radius:7px;background:rgba(94,92,230,.12);color:var(--brand);display:grid;place-items:center;font-size:11px;font-weight:800;flex-shrink:0}
.scp-name{flex:1;min-width:0}
.scp-t{font-size:13px;font-weight:800;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scp-mt{font-size:11px;color:var(--ink-3);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.scp-ops{display:flex;gap:2px;flex-shrink:0}
.icon-btn.danger:hover:not(:disabled){color:#FF375F}
.scp-files{display:flex;flex-direction:column;gap:8px}
.scp-file{display:flex;align-items:center;gap:10px;background:rgba(30,32,50,.03);border-radius:9px;padding:8px 10px}
.scp-f-l{font-size:12px;font-weight:700;color:var(--ink-2);flex-shrink:0;width:74px}
.scp-f-bd{display:flex;align-items:center;gap:6px;flex-wrap:wrap;flex:1}
.scp-f-open{font-size:11.5px;font-weight:700;color:var(--brand);text-decoration:none}
.scp-f-open:hover{text-decoration:underline}
.scp-f-dl{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--ink-2);background:var(--paper);border:1px solid var(--line);border-radius:7px;padding:3px 8px;text-decoration:none;max-width:180px}
.scp-f-dl:hover{border-color:var(--brand);color:var(--brand)}
.dl-nm{max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dl-x{font-style:normal;color:#FF375F;font-size:13px;line-height:1;cursor:pointer;margin-left:2px}
</style>
