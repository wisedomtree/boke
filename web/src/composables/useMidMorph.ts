/* 统一中间区域变形（第53轮）
 *
 * 语义：博客中区（首页/关于/详情）、展示页右侧 frame、知识库中栏在逻辑上是「同一块面」，
 * 只是矩形不同。面只负责矩形（宽 + 高），内容放进 .mid-body 里只负责显隐：
 * 切换时内容先隐（--dur-fast）→ 面补间到新矩形，**内容在补间过程中就淡回**（--dur-mid 与之重叠），
 * 不等到补间结束才显形 —— 否则观感是「区域变完，内容啪地出现」。
 *
 * 为什么不上「共享一块常驻的面」：三个面分属不同容器（三栏 flex / 展示 flex / 知识库 layer），
 * 抽成一块全局面就要重写三套布局；而「旧矩形 → 新矩形」的补间在视觉上已经等价于
 * 「同一块区域在变形」，且改动面最小。
 *
 * ⚠ 玻璃约束（ADR-46）：补间只改 width/height，绝不给祖先加 opacity；
 * 内容的淡入淡出挂在 .mid-body 上，玻璃所在的 .mid-face 自身保持不透明。
 */

export type MidRect = { w: number; h: number }

// 模块级单例：同一时刻只会有一次页面切换，故「上一块面的矩形」放在模块里跨组件传递
let prevRect: MidRect | null = null

/** 切换前记录当前中区的矩形（必须在 DOM 更新前调用，否则量到的是新布局） */
export function rememberMid(el: Element | null | undefined): MidRect | null {
  if (!el) return null
  const r = el.getBoundingClientRect()
  if (r.width <= 0 || r.height <= 0) return null
  prevRect = { w: Math.round(r.width), h: Math.round(r.height) }
  return prevRect
}

/** 取走记录的矩形（一次性消费，避免后续无关挂载复用到过期尺寸） */
export function takeMidRect(): MidRect | null {
  const r = prevRect
  prevRect = null
  return r
}

export function clearMidRect() { prevRect = null }

/** 会把中区几何「拖走」的属性：切换时祖先在补间它们，同步量到的是起步值而不是终值 */
const SETTLE_PROPS = ['width', 'padding-top'] as const

type Pin = {
  el: HTMLElement
  /** 量之前屏幕上的值（补间起点），量完把祖先钉回这里再恢复过渡 */
  screen: Partial<Record<(typeof SETTLE_PROPS)[number], string>>
  /** 祖先原本的内联值，用于精确还原（多数是空串，宽度由 CSS 变量驱动） */
  inline: Partial<Record<(typeof SETTLE_PROPS)[number], string>>
  inlineTransition: string
}

/**
 * 让「会补间几何的祖先」瞬间落到终值，量完再回到屏幕值继续补间。
 *
 * 为什么需要：blog ↔ kb 切换时 .stage-wrap / .bv-content 的宽度与 .layer-kb 的 padding-top
 * 都在 0.72s 补间；若直接 offsetWidth，量到的是切换起步时的旧几何 → 中区会「补到一半就停」，
 * 过渡结束再啪地跳到终值。这里在同一个任务里（还没有绘制过任何一帧）临时关掉这些过渡，
 * 让布局先跳到终值，量准后再钉回起点、恢复过渡——祖先的动画从原位置继续，观感不变。
 */
function withSettledGeometry<T>(el: HTMLElement, fn: () => T): T {
  const pins: Pin[] = []
  let p = el.parentElement
  while (p && p !== document.body) {
    const cs = getComputedStyle(p)
    const props = cs.transitionProperty.split(',').map((s) => s.trim())
    const animated = (k: string) => props.includes(k) || props.includes('all')
    if (SETTLE_PROPS.some(animated)) {
      pins.push({
        el: p,
        screen: { width: cs.width, 'padding-top': cs.paddingTop },
        inline: { width: p.style.width, 'padding-top': p.style.paddingTop },
        inlineTransition: p.style.transition,
      })
    }
    p = p.parentElement
  }
  if (!pins.length) return fn()

  for (const pin of pins) pin.el.style.transition = 'none'
  void el.offsetWidth                    // 强制重排 → 祖先立即落到终值
  const out = fn()

  // 钉回起点（= 屏幕当前值），让祖先的过渡仍从原位置开始
  for (const pin of pins) {
    pin.el.style.width = pin.screen.width || pin.inline.width || ''
    pin.el.style.paddingTop = pin.screen['padding-top'] || pin.inline['padding-top'] || ''
  }
  void el.offsetWidth
  for (const pin of pins) {
    pin.el.style.transition = pin.inlineTransition
    pin.el.style.width = pin.inline.width || ''
    pin.el.style.paddingTop = pin.inline['padding-top'] || ''
  }
  return out
}

/** 每块面的「当前补间代次」：连续切换时，旧的定时器不得提前把新补间的内容显形 */
const morphToken = new WeakMap<HTMLElement, number>()

/** 同矩形切换专用的「只隐内容」类名：与 .mid-morphing 区分——后者还要补间几何（两者都不改面的透明度） */
const BODY_FADE = 'mid-body-fade'

/**
 * 把一块「面」从上一块面的矩形补间到自己的自然矩形，结束后释放为布局驱动（auto / 100%）。
 * 自然尺寸在上一次补间被打断时也能量准：先清内联约束再测量。
 */
export function morphMid(el: HTMLElement | null | undefined, from: MidRect | null = takeMidRect()) {
  if (!el || !from) return

  // 1) 清掉残留约束 → 量自然矩形（宽高都含 border/padding，正是要补间的盒子）
  el.style.transition = 'none'
  el.style.flex = ''
  el.style.width = ''
  el.style.height = ''
  el.style.overflow = ''
  void el.offsetWidth
  const target = withSettledGeometry(el, () => ({ w: el.offsetWidth, h: el.offsetHeight }))
  // 提前返回时必须把「为量测而关掉的过渡」还原，否则这块面会永久失去宽/高/透明度过渡
  // （后续切换全部变成瞬间跳变，且没有任何提示）
  if (!target.w || !target.h) { el.style.transition = ''; return }

  const dur = (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--dur-page')) || 0.72) * 1000
  // 内容「先消失」的时长：只隐这么一下就开始淡回，让内容在矩形补间过程中重新出现，
  // 而不是等补间全部结束才「啪」地显形（--dur-fast 之后由 .mid-body 自己的 --dur-mid 淡入接管）
  const hideDur = (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--dur-fast')) || 0.18) * 1000

  // 变化不足 2px 视为同一矩形：不做几何补间，但「内容整块先隐 → 再显」仍要执行。
  // 第56轮：此前这里直接 return，同尺寸切换就退化为硬切；而组件内若自带局部 Transition（交叉淡入），
  // 观感就是「内容东一块西一块地渐隐渐显，不是整块区域」。现在所有中区切换只留这一个透明度入口，
  // 整块内容（.mid-body）同隐同显。
  if (Math.abs(from.w - target.w) < 2 && Math.abs(from.h - target.h) < 2) {
    el.style.transition = ''
    const t = (morphToken.get(el) || 0) + 1
    morphToken.set(el, t)
    // 只隐内容、不动面（第59轮：面在任何切换中都保持不透明，避免白底透出变灰）
    el.classList.add(BODY_FADE)
    window.setTimeout(() => {
      if (morphToken.get(el) === t) { el.classList.remove(BODY_FADE); morphToken.delete(el) }
    }, hideDur)
    return
  }

  // 2) 以旧矩形入场（flex:none 覆盖 flex:1，否则宽度由 flex-basis 决定、写 width 无效）
  const token = (morphToken.get(el) || 0) + 1
  morphToken.set(el, token)
  el.classList.remove(BODY_FADE)   // 同矩形切换遗留的「只隐内容」不得叠加到几何补间上
  el.classList.add('mid-morphing')
  el.style.flex = '0 0 auto'
  el.style.overflow = 'hidden'
  el.style.width = from.w + 'px'
  el.style.height = from.h + 'px'
  void el.offsetWidth

  // 3) 下一帧交回 CSS 过渡（过渡声明在 .mid-face 上，时长统一由 --dur-page 派生）
  requestAnimationFrame(() => {
    el.style.transition = ''
    el.style.width = target.w + 'px'
    el.style.height = target.h + 'px'
  })

  // 4) 矩形还在补间的中途就让内容淡回（内容透明度与几何是同一条时间轴上的两段，不是串行）
  let revealTimer = window.setTimeout(() => {
    if (morphToken.get(el) === token) el.classList.remove('mid-morphing')
  }, hideDur)

  let done = false
  const finish = () => {
    if (done) return
    done = true
    el.removeEventListener('transitionend', onEnd)
    window.clearTimeout(timer)
    window.clearTimeout(revealTimer)
    el.style.transition = ''
    el.style.flex = ''
    el.style.width = ''
    el.style.height = ''
    el.style.overflow = ''
    el.classList.remove('mid-morphing', BODY_FADE)
    morphToken.delete(el)
  }
  const onEnd = (e: TransitionEvent) => {
    // 只认高度收尾：宽高同时补间，取其一即可（高度一定在动画集合里）
    if (e.target === el && e.propertyName === 'height') finish()
  }
  el.addEventListener('transitionend', onEnd)
  const timer = window.setTimeout(finish, dur + 80)
}
