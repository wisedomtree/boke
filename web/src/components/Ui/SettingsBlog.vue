<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useShowcaseStore } from '@/stores/showcase'
import Icon from '@/components/Ui/Icon'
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
// 页签（博客 / 展示 / 关于）已上移到中栏顶栏（SettingsTopBar），定义见 settingsTabs.ts；
// 侧边栏管理第56轮已提级为顶级设置项（SettingsSidebar.vue）。

// ---- 知识库舞台（第56轮从「个性化 → 知识库布局」迁入）----
// 这组参数调的是知识库三栏的几何（留白 + 左右栏宽），与博客三栏同属「布局」语义，
// 放在博客配置里与博客舞台相邻，用户在同一个页签就能对齐两边的栏宽口径。
function applyKbSide(side: 'bl' | 'br', v: number) {
  ui.setCol(side, v)
}

</script>

<template>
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

    <!-- 知识库舞台（第56轮从「个性化 → 知识库布局」迁入）：留白 + 左右栏宽 -->
    <div class="sp-block">
      <div class="spb-t">知识库舞台</div>
      <div class="set-row"><span class="set-t">两侧留白</span><span class="set-v">{{ ui.pad }}px</span></div>
      <input class="set-range" type="range" min="10" max="190" :value="ui.pad" :style="rangeStyle(ui.pad, 190, 10)"
        @input="ui.setPad(Number(($event.target as HTMLInputElement).value))" />
      <div class="set-row"><span class="set-t">左栏宽度</span><span class="set-v">{{ ui.cols.bl }}px</span></div>
      <input class="set-range" type="range" min="200" max="420" step="4" :value="ui.cols.bl" :style="rangeStyle(ui.cols.bl, 420, 200)"
        @input="applyKbSide('bl', Number(($event.target as HTMLInputElement).value))" />
      <div class="set-row"><span class="set-t">右栏宽度</span><span class="set-v">{{ ui.cols.br }}px</span></div>
      <input class="set-range" type="range" min="200" max="420" step="4" :value="ui.cols.br" :style="rangeStyle(ui.cols.br, 420, 200)"
        @input="applyKbSide('br', Number(($event.target as HTMLInputElement).value))" />
      <div class="set-hint">知识库舞台的左右留白（默认 100px）与左右栏宽度（默认对称 300px，也可在界面直接拖拽调整）。</div>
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

      <div v-if="scEditing" class="sp-block" style="border:1px dashed color-mix(in srgb,var(--brand) 35%,transparent);border-radius:12px;background:color-mix(in srgb,var(--brand) 4%,transparent)">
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
.sp-about{border:1px solid rgba(30,32,50,.13);border-radius:12px;padding:12px 14px;font-size:13px;line-height:1.7;outline:none;background:var(--surface-3);color:var(--ink);resize:vertical;font-family:var(--mono);min-height:150px}
.sp-about:focus{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.hp-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.hp-card{display:flex;align-items:center;gap:8px;padding:9px 11px;border:1px solid var(--line);border-radius:10px;background:var(--surface-3);cursor:pointer;transition:all var(--dur-fast);text-align:left}
.hp-card:hover{border-color:color-mix(in srgb,var(--brand) 35%,transparent)}
.hp-card.active{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
.hp-emo{font-size:17px}
.hp-nm{font-size:12.5px;font-weight:700;color:var(--ink)}
.sc-project{border:1px solid var(--line);border-radius:13px;background:var(--surface-3);box-shadow:var(--sh-card);padding:12px 14px;margin-bottom:12px;display:flex;flex-direction:column;gap:12px}
.scp-head{display:flex;align-items:center;gap:10px}
.scp-idx{width:22px;height:22px;border-radius:7px;background:color-mix(in srgb,var(--brand) 12%,transparent);color:var(--brand);display:grid;place-items:center;font-size:11px;font-weight:800;flex-shrink:0}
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
.scp-f-dl{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--ink-2);background:var(--surface-3);border:1px solid var(--line);border-radius:7px;padding:3px 8px;text-decoration:none;max-width:180px}
.scp-f-dl:hover{border-color:var(--brand);color:var(--brand)}
.dl-nm{max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dl-x{font-style:normal;color:#FF375F;font-size:13px;line-height:1;cursor:pointer;margin-left:2px}
</style>
