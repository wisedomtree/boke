// 全局文字提示（tooltip）——第30轮：浏览器原生 title 提示框由系统渲染，呈矩形且无法自定义
// 圆角 / 主题色。故以事件委托接管所有带 title 的元素：悬停时把原生 title 暂存进 data-title 并移除，
// 由单一 .tip 元素在光标旁展示自绘圆角提示；离开后回填 title，保证动态文案（如播放/暂停）在下次
// 悬停仍能实时读取。Vue 在悬停期间重挂 title 时（状态切换），mousemove 里回收以持续抑制原生提示。
let tip: HTMLDivElement | null = null
let target: HTMLElement | null = null
let hideTimer = 0

function ensureTip(): HTMLDivElement {
  if (tip) return tip
  tip = document.createElement('div')
  tip.className = 'tip'
  tip.setAttribute('role', 'tooltip')
  tip.setAttribute('aria-hidden', 'true')
  document.body.appendChild(tip)
  return tip
}

// 取走原生 title（存入 data-title 并移除），返回文本；空文本不动原生属性
function stripTitle(el: HTMLElement): string {
  const txt = el.getAttribute('title') || ''
  if (txt) {
    el.setAttribute('data-title', txt)
    el.removeAttribute('title')
  }
  return txt
}

function restoreTitle(el: HTMLElement) {
  const saved = el.getAttribute('data-title')
  if (saved != null) {
    el.setAttribute('title', saved)
    el.removeAttribute('data-title')
  }
}

// 光标附近定位，越界时向左/向上翻转并收敛到视口内
function place(x: number, y: number) {
  const t = ensureTip()
  t.style.visibility = 'hidden'
  const w = t.offsetWidth, h = t.offsetHeight
  let left = x + 12
  let top = y + 16
  if (left + w > window.innerWidth - 8) left = x - w - 12
  if (top + h > window.innerHeight - 8) top = y - h - 10
  left = Math.max(8, left)
  top = Math.max(8, top)
  t.style.left = `${left}px`
  t.style.top = `${top}px`
  t.style.visibility = ''
}

function show(text: string, x: number, y: number) {
  window.clearTimeout(hideTimer)
  const t = ensureTip()
  t.textContent = text
  t.classList.add('show')
  place(x, y)
}

function hide() {
  const el = target
  window.clearTimeout(hideTimer)
  hideTimer = window.setTimeout(() => {
    ensureTip().classList.remove('show')
    // 仅回填发起本次隐藏的原目标，避免误清掉切换到的新目标
    if (el) restoreTitle(el)
    if (target === el) target = null
  }, 60)
}

function onOver(e: MouseEvent) {
  const el = (e.target as Element | null)?.closest?.('[title]') as HTMLElement | null
  if (!el) { hide(); return }
  if (el === target) return               // 已在该元素内（含其子元素），保持当前提示
  if (target) restoreTitle(target)        // 切换到新目标：即刻恢复旧目标原生 title
  target = el
  const txt = stripTitle(el)
  if (!txt) { hide(); return }
  show(txt, e.clientX, e.clientY)
}

function onMove(e: MouseEvent) {
  if (!target) return
  // 悬停期间 state 变化导致 Vue 重挂 title（如播放/暂停切换）：回收以持续抑制原生提示并同步文案
  const live = target.getAttribute('title')
  if (live && live !== target.getAttribute('data-title')) {
    target.setAttribute('data-title', live)
    target.removeAttribute('title')
    if (tip && tip.textContent !== live) tip.textContent = live
  }
  if (tip?.classList.contains('show')) place(e.clientX, e.clientY)
}

function onOut(e: MouseEvent) {
  if (!target) return
  // 只是移入 target 内部的子元素仍视为同一目标
  const to = (e.relatedTarget as Element | null)?.closest?.('[title]')
  if (to === target) return
  hide()
}

function onScrollOrResize() { hide() }

export function initTooltip() {
  document.addEventListener('mouseover', onOver)
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseout', onOut)
  // capture 捕获滚动容器内部的滚动事件（详情页/编辑器等滚动都会触发隐藏，避免提示框残留）
  window.addEventListener('scroll', onScrollOrResize, true)
  window.addEventListener('resize', onScrollOrResize)
}
