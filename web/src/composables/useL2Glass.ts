// 图层玻璃通用挂载（第42轮起，第45轮扩展为四图层，第51轮简化为纯模糊）。
// 为什么需要它：玻璃作用范围含区域面 / 容器面 / 浮层，
// 若各处各写一遍「取参数 + 监听开关与参数 + 卸载清理」会大量重复。
// 收敛为一个组合式函数后，调用方只需给出元素（单元素 ref 或元素数组 getter）与所属图层。
// 默认关：未开启玻璃时不触碰任何 DOM（零回归）。
//
// 第51轮：折射管线移除后，玻璃不再依赖元素尺寸（没有 displacement map 要重算），
// 因此删掉 ResizeObserver 与档位判断——参数变化直接重写一条 backdrop-filter 即可。

import { computed, nextTick, onBeforeUnmount, onMounted, watch, type Ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { applyGlass, clearGlass, type GlassParams } from '@/styles/glass'

export type GlassLayer = 'l2' | 'l3' | 'l4'

// 允许传「单元素 ref」（顶栏 / 弹窗卡片）或「元素数组 getter」（v-for 列表卡片）
type Targets = Ref<HTMLElement | null> | (() => (HTMLElement | null | undefined)[])

export function useLayerGlass(targets: Targets, layer: GlassLayer = 'l2') {
  const ui = useUiStore()
  const applied = new Set<HTMLElement>()      // 当前已应用玻璃的元素（用于差量清理）

  // 三层各开关独立，参数共用一套（ADR-39）
  const enabled = computed(() => {
    if (layer === 'l3') return ui.fx.l3GlassEnabled
    if (layer === 'l4') return ui.fx.l4GlassEnabled
    return ui.fx.l2GlassEnabled
  })

  const els = computed<HTMLElement[]>(() => {
    const raw = typeof targets === 'function' ? targets() : [targets.value]
    return raw.filter((el): el is HTMLElement => !!el)
  })

  // 第51轮不再暴露「折射强度 / 边缘色差」；饱和度固定 1.25 只让背景本色更饱满一点，不产生偏色。
  const params = (): GlassParams => ({
    blur: ui.fx.l2GlassBlur, saturate: 1.25, sheen: ui.fx.l2GlassSheen,
  })

  function detach(el: HTMLElement): void {
    clearGlass(el)
    applied.delete(el)
  }
  function attach(el: HTMLElement): void {
    applyGlass(el, params())
    applied.add(el)
  }

  function sync(): void {
    const list = els.value
    for (const el of [...applied]) if (!list.includes(el)) detach(el)
    if (!enabled.value) return
    for (const el of list) attach(el)
  }

  // 元素集合 / 开关 / 模糊 / 高光任一变化都重同步
  watch(
    [els, enabled, () => ui.fx.l2GlassBlur, () => ui.fx.l2GlassSheen],
    () => sync(), { flush: 'post' },
  )
  onMounted(() => { nextTick(sync) })
  onBeforeUnmount(() => { for (const el of [...applied]) detach(el) })

  return { sync }
}

/** 兼容旧调用：图层2 区域面玻璃。 */
export function useL2Glass(targets: Targets) {
  return useLayerGlass(targets, 'l2')
}
