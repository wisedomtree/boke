<script setup lang="ts">
// 首页桌面：壁纸 + 吸附网格的图标。图标可按住拖动换位，单击即启动面板。
// 数据来自账号同步的 prefs（usePrefs 单例），这里只负责摆放与启动，不持有业务状态。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '@/components/Ui/Icon'
import { iconMeta, type DesktopIcon } from './prefs'
import { usePrefs } from './usePrefs'

const emit = defineEmits<{ (e: 'launch', key: string): void; (e: 'settings'): void }>()

const { prefs } = usePrefs()

// 网格尺寸与 CSS 保持一致；x/y 存在偏好里的是格子坐标，不是像素
const CELL_W = 92
const CELL_H = 96
const PAD = 18

const areaEl = ref<HTMLElement | null>(null)
const cols = ref(5)
const dragKey = ref('')
const lastLaunch = { key: '', at: 0 }

const wallpaperStyle = computed(() => {
  const w = prefs.wallpaper
  return w.kind === 'upload' && w.src ? { backgroundImage: `url("${w.src}")` } : {}
})

const icons = computed(() =>
  prefs.desktop
    .map((icon) => ({ icon, meta: iconMeta(icon.key, prefs) }))
    .filter((x): x is { icon: DesktopIcon; meta: NonNullable<ReturnType<typeof iconMeta>> } => !!x.meta),
)

function cellStyle(icon: DesktopIcon) {
  return { left: `${icon.x * CELL_W}px`, top: `${icon.y * CELL_H}px`, width: `${CELL_W - 8}px` }
}

let drag: { key: string; startX: number; startY: number; originX: number; originY: number; moved: boolean } | null = null

function onPointerDown(key: string, e: PointerEvent) {
  if (e.button !== 0) return
  const icon = prefs.desktop.find((i) => i.key === key)
  if (!icon) return
  drag = { key, startX: e.clientX, startY: e.clientY, originX: icon.x, originY: icon.y, moved: false }
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp)
}

function onPointerMove(e: PointerEvent) {
  if (!drag) return
  const dx = e.clientX - drag.startX
  const dy = e.clientY - drag.startY
  // 4px 阈值：轻微抖动仍然算点击，不至于把「启动」误判成拖动
  if (!drag.moved && Math.hypot(dx, dy) < 4) return
  drag.moved = true
  dragKey.value = drag.key
  const icon = prefs.desktop.find((i) => i.key === drag!.key)
  if (!icon) return
  const maxX = Math.max(0, cols.value - 1)
  const nx = Math.min(maxX, Math.max(0, drag.originX + Math.round(dx / CELL_W)))
  const ny = Math.max(0, drag.originY + Math.round(dy / CELL_H))
  icon.x = nx
  icon.y = ny
}

function onPointerUp() {
  const d = drag
  drag = null
  dragKey.value = ''
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  if (!d) return
  if (!d.moved) {
    // 单击启动；双击时第一次已启动，这里做 350ms 去重，避免多实例面板被连开两份
    const now = Date.now()
    if (lastLaunch.key === d.key && now - lastLaunch.at < 350) return
    lastLaunch.key = d.key
    lastLaunch.at = now
    emit('launch', d.key)
    return
  }
  const icon = prefs.desktop.find((i) => i.key === d.key)
  if (!icon) return
  // 落到别人身上 → 两者互换，桌面永远不会出现两个图标叠在同一格
  const other = prefs.desktop.find((i) => i.key !== d.key && i.x === icon.x && i.y === icon.y)
  if (other) {
    other.x = d.originX
    other.y = d.originY
  }
}

let ro: ResizeObserver | null = null
function syncCols() {
  const w = areaEl.value?.clientWidth ?? 0
  cols.value = Math.max(3, Math.floor((w - PAD * 2) / CELL_W))
}

onMounted(() => {
  syncCols()
  if (typeof ResizeObserver !== 'undefined') {
    ro = new ResizeObserver(syncCols)
    if (areaEl.value) ro.observe(areaEl.value)
  }
})

onBeforeUnmount(() => {
  ro?.disconnect()
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
})
</script>

<template>
  <div ref="areaEl" class="wbd">
    <div class="wbd-wall" :class="[`pat-${prefs.wallpaper.pattern}`, { 'is-upload': prefs.wallpaper.kind === 'upload' }]" :style="wallpaperStyle"></div>
    <div class="wbd-dim" :style="{ opacity: prefs.wallpaper.dim }"></div>

    <div class="wbd-grid">
      <button
        v-for="item in icons"
        :key="item.icon.key"
        class="wbd-item"
        :class="{ 'is-drag': dragKey === item.icon.key }"
        :style="cellStyle(item.icon)"
        :title="item.meta.panelId ? `打开${item.meta.title}` : `打开收藏 ${item.meta.title}`"
        @pointerdown="onPointerDown(item.icon.key, $event)"
      >
        <span class="wbd-ico" aria-hidden="true">
          <Icon :name="item.meta.icon" :size="22" />
        </span>
        <span class="wbd-name">{{ item.meta.title }}</span>
      </button>
    </div>

    <div v-if="!icons.length" class="wbd-empty">
      <p>桌面还是空的</p>
      <button type="button" @click="emit('settings')">去工作台设置添加图标</button>
    </div>

    <button class="wbd-set" type="button" title="工作台设置" aria-label="工作台设置" @click="emit('settings')">
      <Icon name="gear" :size="15" />
    </button>
  </div>
</template>

<style scoped>
.wbd{position:relative;flex:1;min-height:0;overflow:hidden;border-radius:var(--r-wid,10px)}
/* 壁纸层：板面颜色 + 纸样纹理；上传图走 background-image 并铺满 */
.wbd-wall{position:absolute;inset:0;background-color:var(--surface-3);background-size:cover;background-position:center;background-repeat:no-repeat}
.wbd-wall.pat-grain{background-image:repeating-linear-gradient(0deg,color-mix(in srgb,var(--ink) 4%,transparent) 0 1px,transparent 1px 3px),
  repeating-linear-gradient(90deg,color-mix(in srgb,var(--ink) 3%,transparent) 0 1px,transparent 1px 4px)}
.wbd-wall.pat-grid{background-image:repeating-linear-gradient(0deg,color-mix(in srgb,var(--ink) 6%,transparent) 0 1px,transparent 1px 24px),
  repeating-linear-gradient(90deg,color-mix(in srgb,var(--ink) 6%,transparent) 0 1px,transparent 1px 24px)}
.wbd-wall.pat-ruled{background-image:repeating-linear-gradient(0deg,color-mix(in srgb,var(--ink) 6%,transparent) 0 1px,transparent 1px 28px)}
.wbd-wall.is-upload{background-color:var(--surface-2);background-size:cover}
/* 压暗层：只为了让图标/文字在照片上仍可读，不改变壁纸色相 */
.wbd-dim{position:absolute;inset:0;background:#000;pointer-events:none}

.wbd-grid{position:absolute;inset:0;padding:14px}
.wbd-item{position:absolute;display:flex;flex-direction:column;align-items:center;gap:6px;padding:6px 4px 4px;border:1px solid transparent;
  border-radius:10px;background:transparent;cursor:default;user-select:none;touch-action:none;
  transition:background var(--dur-fast),border-color var(--dur-fast),transform var(--dur-fast)}
.wbd-item:hover{background:color-mix(in srgb,var(--surface-2) 62%,transparent);border-color:var(--line)}
.wbd-item.is-drag{z-index:3;background:color-mix(in srgb,var(--surface-2) 82%,transparent);border-color:color-mix(in srgb,var(--brand) 30%,var(--line))}
.wbd-ico{width:46px;height:46px;border-radius:12px;display:grid;place-items:center;color:var(--ink);
  background:color-mix(in srgb,var(--surface-2) 88%,transparent);border:1px solid var(--line);
  box-shadow:0 1px 2px rgba(0,0,0,.06);transition:border-color var(--dur-fast),transform var(--dur-fast)}
.wbd-item:hover .wbd-ico{border-color:color-mix(in srgb,var(--brand) 32%,var(--line))}
.wbd-item:active .wbd-ico{transform:scale(.96)}
.wbd-name{max-width:100%;font-size:11.5px;line-height:1.35;color:var(--ink);text-align:center;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;word-break:break-word;
  padding:0 2px;border-radius:4px;background:color-mix(in srgb,var(--surface-2) 74%,transparent)}

.wbd-empty{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:var(--ink-3);font-size:12.5px}
.wbd-empty p{margin:0}
.wbd-empty button{border:1px solid var(--line);background:var(--surface-2);color:var(--ink);border-radius:8px;padding:5px 12px;font-size:12px;cursor:pointer}
.wbd-empty button:hover{border-color:color-mix(in srgb,var(--brand) 32%,var(--line))}

.wbd-set{position:absolute;right:12px;bottom:12px;width:28px;height:28px;border-radius:8px;border:1px solid var(--line);
  background:color-mix(in srgb,var(--surface-2) 84%,transparent);color:var(--ink-3);display:inline-flex;align-items:center;justify-content:center;cursor:pointer}
.wbd-set:hover{color:var(--ink);border-color:color-mix(in srgb,var(--brand) 30%,var(--line))}
</style>
