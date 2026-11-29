<script setup lang="ts">
// 侧边栏管理（第56轮从「博客配置 → 侧边栏管理」子页签提级为顶级设置项，
// 位置固定在导航的「博客配置」与「账号」之间：它管的是博客呈现，与配置同属入口，
// 但内容量远大于其他子页签，塞在二级页签里会让「博客」页签变得很长）。
// 三套页面方案（首页/详情/关于）各自独立，每套按 order 排序、可切左右栏。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useUiStore, type WidgetItem } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import WidgetBox from '@/components/widgets/WidgetBox.vue'
import WidgetConfig from '@/components/widgets/WidgetConfig.vue'
import { SYSTEM_WIDGETS } from '@/components/widgets/registry'
import { SIDEBAR_TABS } from '@/components/Ui/settingsTabs'

const ui = useUiStore()

// ---- 侧栏组件管理（按页面方案：首页/详情/关于）----
// 页签上移到中栏顶栏（SettingsTopBar），这里保留定义引用用于标题文案展示
const wpTabs = SIDEBAR_TABS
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
// 大窗用独立 ref：避免内联实例卸载时的 ref 置空回调与弹窗实例抢占同一个 key
const wcModalRef = ref<InstanceType<typeof WidgetConfig> | null>(null)
function saveWidgetConfig(w: WidgetItem) { wcRefs.value[w.id]?.save() }
function revertWidgetConfig(w: WidgetItem) { wcRefs.value[w.id]?.revert() }
function saveModalWidget() { wcModalRef.value?.save() }
function revertModalWidget() { wcModalRef.value?.revert() }

// ---- 配置面板「展开」（第45轮）：小屏时左侧配置压到 2/3 宽度，长表单拥挤；
// 展开为图层4 大窗编辑。同一时刻只挂载一个 WidgetConfig 实例（内联消失），
// 避免两套草稿同时存在互相覆盖；展开/收起会丢弃未保存草稿，与「显式保存才落库」口径一致。
const expandId = ref<string | null>(null)
const expandWidget = computed<WidgetItem | null>(
  () => ui.pageWidgets.find((w) => w.id === expandId.value) || null,
)
function openExpand(w: WidgetItem) { expandId.value = w.id }
function closeExpand() { expandId.value = null }
function onExpandKey(e: KeyboardEvent) { if (e.key === 'Escape') closeExpand() }
watch(expandId, (v) => {
  if (v) document.addEventListener('keydown', onExpandKey)
  else document.removeEventListener('keydown', onExpandKey)
})
// 组件被删除时收起弹窗，避免出现空壳
watch(expandWidget, (v) => { if (!v && expandId.value) expandId.value = null })
onBeforeUnmount(() => document.removeEventListener('keydown', onExpandKey))
</script>

<template>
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
            <button class="btn mini" type="button" title="在弹窗中展开配置" @click="openExpand(w)">
              <Icon name="expand" :size="11" />展开
            </button>
            <span class="wd-div"></span>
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
        <div v-if="expandId !== w.id" class="wd-config-body">
          <WidgetConfig :ref="(el: any) => (wcRefs[w.id] = el)" :wid="w" />
        </div>
        <div v-else class="wd-expanded">
          <Icon name="expand" :size="14" />
          <span>已在大窗中编辑，保存后回到这里</span>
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

  <!-- 图层4 大窗编辑（第45轮）：与组件弹窗共用同一层通透度 / 玻璃开关口径 -->
  <Teleport to="body">
    <Transition name="wdm">
      <div v-if="expandWidget" class="wdm" @click.self="closeExpand">
        <div class="wdm-card" role="dialog" aria-modal="true" :aria-label="`${expandWidget.title} 配置`">
          <div class="wdm-h">
            <span class="wdm-t">{{ expandWidget.title }} · 配置</span>
            <span class="wdm-hint">大窗编辑 · 显式保存后生效</span>
            <div class="wd-ops wdm-ops">
              <button class="btn mini ok" :disabled="!wcModalRef?.dirty" @click="saveModalWidget()">保存</button>
              <button class="btn mini" :disabled="!wcModalRef?.dirty" @click="revertModalWidget()">取消</button>
            </div>
            <button class="wdm-x" type="button" title="收起" aria-label="收起" @click="closeExpand">
              <Icon name="close" :size="14" />
            </button>
          </div>
          <div class="wdm-body">
            <WidgetConfig ref="wcModalRef" :wid="expandWidget" />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.sb-hd{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.sb-count{font-size:14px;font-weight:800}
.sb-hint{font-size:11px;color:var(--ink-3)}
/* 组件卡片：分隔线而非独立卡面，长列表更像一份清单 */
.wd-card{background:transparent;border:none;box-shadow:none;padding-bottom:16px;margin-bottom:16px;border-bottom:1px solid var(--line)}
.wd-card:last-child{border-bottom:none;padding-bottom:0;margin-bottom:0}
.wd-card.off{opacity:.72}
.wd-pair{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);align-items:center;column-gap:14px;transition:opacity var(--dur-fast)}
.wd-pair.dim{opacity:.55}
.wd-pair-config{border:1px solid var(--line);border-radius:14px;background:var(--surface-3);box-shadow:var(--paper-shadow);overflow:hidden;display:flex;flex-direction:column;min-width:0}
.wd-head{display:flex;flex-direction:column;gap:8px;padding:10px 12px;border-bottom:1px solid var(--line);background:rgba(30,32,50,.02)}
.wd-nm{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;color:var(--ink)}
.wd-ops{display:flex;align-items:center;gap:2px;flex-wrap:wrap}
.wd-config-body{padding:12px;overflow-y:auto;max-height:420px;display:flex;flex-direction:column;gap:10px}
.wd-pair-show{display:flex;justify-content:center;padding:4px 0}
.wd-pair-show :deep(.widget-c){max-width:100%}
/* 已展开占位：内联实例卸载后不留空表单，避免两套草稿并存 */
.wd-expanded{display:flex;align-items:center;justify-content:center;gap:8px;min-height:88px;padding:16px;
  font-size:12px;color:var(--ink-3);border-top:1px dashed var(--line)}
/* 图层4 大窗：与组件弹窗共用通透度 / 玻璃口径（--l4-a） */
.wdm{position:fixed;inset:0;z-index:98;display:grid;place-items:center;padding:24px;
  background:rgba(18,20,34,.34);backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px)}
.wdm-card{width:min(860px,94vw);max-height:86vh;display:flex;flex-direction:column;overflow:hidden;
  border-radius:16px;border:1px solid var(--line);
  background:color-mix(in srgb,var(--paper) calc(var(--l4-a,1) * 100%),transparent);
  backdrop-filter:blur(14px) saturate(1.5);-webkit-backdrop-filter:blur(14px) saturate(1.5);
  box-shadow:0 30px 70px -30px rgba(20,20,40,.6)}
.wdm-h{display:flex;align-items:center;gap:10px;padding:13px 16px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.wdm-t{font-size:13.5px;font-weight:800;color:var(--ink)}
.wdm-hint{font-size:11px;color:var(--ink-3)}
.wdm-ops{margin-left:auto}
.wdm-x{width:26px;height:26px;display:grid;place-items:center;border:none;border-radius:8px;cursor:pointer;
  background:rgba(30,32,50,.06);color:var(--ink-3);transition:all var(--dur-fast);flex-shrink:0}
.wdm-x:hover{background:rgba(30,32,50,.12);color:var(--ink)}
.wdm-body{padding:16px;overflow-y:auto;display:flex;flex-direction:column;gap:10px}
.wdm-enter-active,.wdm-leave-active{transition:opacity .24s var(--ease-out)}
.wdm-enter-active .wdm-card,.wdm-leave-active .wdm-card{transition:transform .24s var(--ease-out)}
.wdm-enter-from,.wdm-leave-to{opacity:0}
.wdm-enter-from .wdm-card,.wdm-leave-to .wdm-card{transform:translateY(10px) scale(.98)}
.miniset{display:inline-flex;align-items:center;gap:4px;margin-right:2px}
.wd-ops .btn.mini{display:inline-flex;align-items:center;gap:3px;padding:3px 9px;font-size:11px;font-weight:700;border-radius:7px;border:1px solid rgba(30,32,50,.14);background:var(--surface-3);color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast);line-height:1}
.wd-ops .btn.mini:hover:not(:disabled){color:var(--ink);border-color:rgba(31,35,60,.3)}
.wd-ops .btn.mini:disabled{opacity:.38;cursor:default}
.wd-ops .btn.mini.ok{color:#fff;background:var(--brand);border-color:transparent}
.wd-ops .btn.mini.ok:hover:not(:disabled){transform:translateY(-1px);box-shadow:0 4px 10px -4px color-mix(in srgb,var(--brand) 50%,transparent)}
.wd-div{width:1px;height:16px;background:var(--line);margin:0 4px}
.add-w{border:1px dashed color-mix(in srgb,var(--brand) 35%,transparent);border-radius:12px;padding:12px 14px;margin-top:12px;margin-bottom:12px;background:color-mix(in srgb,var(--brand) 4%,transparent);display:flex;flex-direction:column;gap:10px}
.aw-t{font-size:11px;font-weight:800;color:var(--ink-3);letter-spacing:.3px}
.aw-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.aw-card{display:flex;flex-direction:column;gap:3px;text-align:left;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--surface-3);cursor:pointer;transition:all var(--dur-fast)}
.aw-card b{font-size:12.5px;color:var(--ink)}
.aw-card span{font-size:10.5px;color:var(--ink-3);line-height:1.45}
.aw-card:hover{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 10%,transparent)}
.aw-custom{display:flex;gap:8px;align-items:center}
.ed-mini{height:30px;padding:0 10px;border:1px solid rgba(30,32,50,.13);border-radius:8px;font-size:12px;outline:none;background:var(--surface-3);color:var(--ink)}
.ed-mini:focus{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 12%,transparent)}
/* 列表项共享（AK 点/标签） */
.ak-nm{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;color:var(--ink)}
.ak-dot{width:8px;height:8px;border-radius:50%;background:rgba(30,32,50,.18);flex-shrink:0}
.ak-dot.on{background:var(--mint);box-shadow:0 0 0 3px rgba(48,209,88,.18)}
.ak-prov{font-size:10.5px;font-weight:600;color:var(--ink-3);background:rgba(30,32,50,.06);padding:2px 8px;border-radius:99px}
.wgt-slot{border:1px solid rgba(30,32,50,.13);border-radius:7px;font-size:11px;padding:4px 6px;outline:none;background:var(--surface-3);color:var(--ink-2);margin-right:2px}
.wgt-slot:focus{border-color:var(--brand)}
.switch.sm{width:34px;height:19px}
.switch.sm i{width:15px;height:15px}
.switch.sm.on i{left:17px}
</style>
