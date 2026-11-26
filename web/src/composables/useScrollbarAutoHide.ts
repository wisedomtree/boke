// 滚动条自动隐藏（第47轮，用户第3点）：
// 全站统一「只有位置条、无轨道底色」，并且 3 秒没有滚动事件就淡出，避免常驻灰条破坏玻璃通透感。
// 为什么用捕获阶段监听：滚动发生在 .layer-blog / 弹窗内容 / 歌单等任意子树，冒泡不会跨容器到 window；
// 捕获阶段能在 window 上收到所有滚动，无需逐个容器绑定。
import { onBeforeUnmount } from 'vue'

const IDLE_MS = 3000

export function useScrollbarAutoHide(idleMs = IDLE_MS): void {
  const root = document.documentElement
  let timer: number | undefined

  const show = () => {
    root.setAttribute('data-scroll', '1')
    window.clearTimeout(timer)
    timer = window.setTimeout(() => root.removeAttribute('data-scroll'), idleMs)
  }

  window.addEventListener('scroll', show, { capture: true, passive: true })
  onBeforeUnmount(() => {
    // 捕获监听必须用同一个 capture 值才能移除
    window.removeEventListener('scroll', show, true)
    window.clearTimeout(timer)
    root.removeAttribute('data-scroll')
  })
}
