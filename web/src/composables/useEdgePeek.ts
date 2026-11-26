// 左缘歌单浮层触发器（第 41 轮）：鼠标靠近屏幕左缘自动滑出播放队列。
// 为什么独立成 composable：触发器只关心「光标位置 + 播放态」，与浮层 DOM/样式解耦，
// 便于日后复用到其它边缘面板；同时把「进/出双阈值 + 延迟收起」的滞回逻辑集中一处。
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

export interface EdgePeekConfig {
  /** 是否允许触发（通常取 player.playing）；变为 false 时立即收起 */
  enabled: () => boolean
  /** 进入阈值(px)：光标 x ≤ 此值 → 立即展开 */
  enter: () => number
  /** 离开阈值(px)：光标 x ≥ 此值 → 延迟收起（与 enter 形成滞回，防抖动） */
  leave: () => number
  /** 收起延迟(ms) */
  delay: () => number
}

export function useEdgePeek(cfg: EdgePeekConfig) {
  const open = ref(false)
  let closeTimer = 0

  const clearTimer = () => { if (closeTimer) { clearTimeout(closeTimer); closeTimer = 0 } }

  // 触摸/窄屏不做边缘触发：手指没有「悬停」概念，窄屏也没有多余空间容纳浮层
  function disabledByDevice(): boolean {
    if (typeof window === 'undefined') return true
    if (window.innerWidth < 768) return true
    try { return window.matchMedia('(pointer: coarse)').matches } catch { return false }
  }

  function onMove(e: PointerEvent) {
    if (e.pointerType === 'touch') return
    if (!cfg.enabled() || disabledByDevice()) {
      clearTimer()
      open.value = false
      return
    }
    const x = e.clientX
    if (x <= cfg.enter()) {
      clearTimer()
      open.value = true
    } else if (x >= cfg.leave()) {
      // 已在收起倒计时中则不重复排期；期间光标回到中间区会被下面的分支取消
      if (open.value && !closeTimer) {
        closeTimer = window.setTimeout(() => { closeTimer = 0; open.value = false }, cfg.delay())
      }
    } else {
      clearTimer()          // 滞回区（enter~leave 之间）：维持现状
    }
  }

  // 播放态变化立即收起：暂停后不应残留浮层
  watch(cfg.enabled, (on) => { if (!on) { clearTimer(); open.value = false } })

  onMounted(() => window.addEventListener('pointermove', onMove, { passive: true }))
  onBeforeUnmount(() => { window.removeEventListener('pointermove', onMove); clearTimer() })

  return { open }
}