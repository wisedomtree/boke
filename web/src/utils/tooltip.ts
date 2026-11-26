// 全局文字提示（tooltip）——把所有 title 统一接管为自绘圆角气泡。
// 第61轮用户第5点：此前只在「悬停瞬间」移除 title，动态渲染 / Vue 重新 patch 的节点会漏网，
// 浏览器于是又画出系统原生方形提示，同一页面里圆角与直角混杂。改为「属性搬运」策略：
// MutationObserver 在节点插入或 title 变化时立刻把 title 搬到 data-tip，原生提示失去来源，
// 从根上保证全站只有一种提示框。
let tip: HTMLDivElement | null = null
let target: HTMLElement | null = null
let hideTimer = 0

const TIP_ATTR = 'data-tip'

function ensureTip(): HTMLDivElement {
  if (tip) return tip
  tip = document.createElement('div')
  tip.className = 'tip'
  tip.setAttribute('role', 'tooltip')
  tip.setAttribute('aria-hidden', 'true')
  document.body.appendChild(tip)
  return tip
}

// 把原生 title 搬到 data-tip：信息不丢，但浏览器不再渲染系统提示框
function convert(el: Element) {
  const txt = el.getAttribute('title')
  if (!txt) return
  el.setAttribute(TIP_ATTR, txt)
  el.removeAttribute('title')
  // 悬停期间文案变化（如播放/暂停）要同步到当前气泡
  if (el === target && tip?.classList.contains('show')) tip.textContent = txt
}

function convertTree(node: Node) {
  if (node.nodeType !== 1) return
  const el = node as Element
  convert(el)
  el.querySelectorAll?.('[title]').forEach(convert)
}

// 光标附近定位，越界时向左/向上翻转并收敛到视口内
function place(x: number, y: number) {
  const t = ensureTip()
  t.style.visibility = 'hidden'
  const w = t.offsetWidth
  const h = t.offsetHeight
  let left = x + 12
  let top = y + 16
  if (left + w > window.innerWidth - 8) left = x - w - 12
  if (top + h > window.innerHeight - 8) top = y - h - 10
  t.style.left = `${Math.max(8, left)}px`
  t.style.top = `${Math.max(8, top)}px`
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
  window.clearTimeout(hideTimer)
  hideTimer = window.setTimeout(() => {
    ensureTip().classList.remove('show')
    target = null
  }, 60)
}

function onOver(e: MouseEvent) {
  const el = (e.target as Element | null)?.closest?.(`[${TIP_ATTR}]`) as HTMLElement | null
  if (!el) { hide(); return }
  if (el === target) return               // 已在该元素内（含其子元素），保持当前提示
  target = el
  show(el.getAttribute(TIP_ATTR) || '', e.clientX, e.clientY)
}

function onMove(e: MouseEvent) {
  if (!target) return
  if (tip?.classList.contains('show')) place(e.clientX, e.clientY)
}

function onOut(e: MouseEvent) {
  if (!target) return
  // 只是移入 target 内部的子元素仍视为同一目标
  const to = (e.relatedTarget as Element | null)?.closest?.(`[${TIP_ATTR}]`)
  if (to === target) return
  hide()
}

function onScrollOrResize() { hide() }

export function initTooltip() {
  // 先清一次存量（首屏静态节点），之后交给 MutationObserver
  convertTree(document.body)
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === 'attributes') convert(r.target as Element)
      else r.addedNodes.forEach(convertTree)
    }
  }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['title'] })

  document.addEventListener('mouseover', onOver)
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseout', onOut)
  // capture 捕获滚动容器内部的滚动事件（详情页/编辑器等滚动都会触发隐藏，避免提示框残留）
  window.addEventListener('scroll', onScrollOrResize, true)
  window.addEventListener('resize', onScrollOrResize)
}
