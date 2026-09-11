<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { useUiStore, type Accent, type Fs, type WidgetPage } from '@/stores/ui'
import { useBlogStore } from '@/stores/blog'
import Icon from './Icon'

const ui = useUiStore()
const blog = useBlogStore()

// Esc 关闭面板（mask 不再遮挡顶栏，但 Esc 仍是键盘用户的快捷出口）
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && ui.blogPanel) ui.openBlogPanel(false)
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

// 滑块填充比例：track 用 linear-gradient(90deg, var(--trk-fill) var(--p), var(--trk) var(--p))，
// 不绑定 --p 时填充恒为 50%，与 thumb 实际位置错位
function rangeStyle(v: number, min: number, max: number) {
  return { '--p': `${Math.round(((v - min) / (max - min)) * 100)}%` }
}

const accents: { k: Accent; c: string }[] = [
  { k: 'violet', c: '#5E5CE6' },
  { k: 'sky', c: '#0A84FF' },
  { k: 'emerald', c: '#30D158' },
  { k: 'rose', c: '#FF375F' },
  { k: 'amber', c: '#FF9F0A' },
]
const fonts: { k: Fs; t: string }[] = [
  { k: 'xs', t: '紧凑 12' }, { k: 'sm', t: '偏小 13' }, { k: 'md', t: '标准 14' },
  { k: 'lg', t: '偏大 16' }, { k: 'xl', t: '放大 18' },
]
// 当前渲染页（文章详情/关于/首页），组件开关作用于该方案
const renderPage = computed<WidgetPage>(() =>
  blog.currentPost ? 'detail' : ui.blogView === 'about' ? 'about' : 'home')
const pageWidgets = computed(() => ui.widgetsOf(renderPage.value))
</script>

<template>
  <div class="bp-mask" :class="{ show: ui.blogPanel }" @click="ui.openBlogPanel(false)"></div>
  <div class="blog-panel" :class="{ open: ui.blogPanel }">
    <div class="bp-head">
      <b>个性化</b>
      <button class="bp-reset" title="恢复作者默认" @click="ui.resetSession(); ui.toast('已恢复默认设置')">
        <Icon name="undo" :size="13" />重置
      </button>
    </div>
    <div class="bp-body">
      <div class="set-hint" style="margin-bottom:4px">访客：仅本次访问生效，退出后自动还原；登录作者：核心偏好（主题/字号/强调色等）将保存为默认。</div>

      <div class="set-row"><span class="set-t">主题</span>
        <button class="switch" :class="{ on: ui.theme === 'dark' }" @click="ui.toggleTheme()"><i></i></button>
      </div>

      <div class="set-t" style="margin-top:6px">强调色</div>
      <div class="swatches">
        <button v-for="a in accents" :key="a.k" class="sw" :class="{ active: ui.accent === a.k }"
          :style="{ background: a.c }" :title="a.k" @click="ui.setAccent(a.k)">
          <Icon v-if="ui.accent === a.k" name="check" :size="10" stroke="2.6" />
        </button>
      </div>

      <div class="set-row"><span class="set-t">字号</span><span class="set-v">{{ fonts.find(f => f.k === ui.fs)?.t }}</span></div>
      <div class="seg">
        <button v-for="f in fonts" :key="f.k" class="seg-btn" :class="{ active: ui.fs === f.k }" @click="ui.setFs(f.k)">{{ f.t }}</button>
      </div>

      <div class="set-row"><span class="set-t">三栏宽上限</span><span class="set-v">{{ ui.blogCap }}px</span></div>
      <input class="set-range" type="range" min="1200" max="2400" step="20" :value="ui.blogCap"
        :style="rangeStyle(ui.blogCap, 1200, 2400)"
        @input="ui.setBlogCap(Number(($event.target as HTMLInputElement).value))" />

      <template v-if="pageWidgets.length > 0">
        <div class="set-t" style="margin-top:6px">侧栏组件（{{ renderPage }}）</div>
        <div class="bp-widgets">
          <div v-for="w in pageWidgets" :key="w.id" class="bp-w">
            <span class="bp-wt">{{ w.title }}</span>
            <button class="switch sm" :class="{ on: w.enabled }"
              @click="ui.toggleWidgetSession(w.id, !w.enabled, renderPage)"><i></i></button>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* mask 压在顶栏(z6)之下：面板打开时顶栏按钮（主题/字号/后端状态）仍可点，不锁交互 */
.bp-mask{position:fixed;inset:0;z-index:5;display:none}
.bp-mask.show{display:block;cursor:pointer}
.blog-panel{position:fixed;top:66px;right:14px;width:282px;background:var(--glass-sheen),color-mix(in srgb,var(--glass-bg) calc(var(--l2-a,1) * 100%),transparent);backdrop-filter:var(--glass-filter,none);-webkit-backdrop-filter:var(--glass-filter,none);border:1px solid var(--line);border-radius:var(--r);box-shadow:0 18px 48px -14px rgba(20,22,40,.4);z-index:43;padding:16px 18px 18px;opacity:0;transform:translateY(-8px) scale(.98);pointer-events:none;transition:all var(--dur-mid) var(--ease-soft)}
.blog-panel.open{opacity:1;transform:translateY(0) scale(1);pointer-events:auto}
.bp-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}
.bp-head b{font-size:14px}
.bp-reset{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;font-weight:600;color:var(--ink-3);padding:4px 9px;border-radius:7px;transition:all var(--dur-fast)}
.bp-reset:hover{background:rgba(30,32,50,.06);color:var(--ink)}
.bp-reset svg{width:12px;height:12px}
.bp-body{display:flex;flex-direction:column;gap:9px}
.bp-widgets{display:flex;flex-direction:column;gap:6px}
.bp-w{display:flex;align-items:center;justify-content:space-between;padding:6px 8px;border-radius:8px;background:rgba(30,32,50,.04)}
.bp-wt{font-size:12.5px;font-weight:600;color:var(--ink-2)}
.switch{width:38px;height:21px;border-radius:99px;background:rgba(30,32,50,.16);position:relative;transition:background var(--dur-fast);flex-shrink:0;cursor:pointer}
.switch i{position:absolute;top:2px;left:2px;width:17px;height:17px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.25);transition:left var(--dur-fast)}
.switch.on{background:var(--brand)}
.switch.on i{left:19px}
.switch.sm{width:34px;height:19px}
.switch.sm i{width:15px;height:15px}
.switch.sm.on i{left:17px}
</style>
