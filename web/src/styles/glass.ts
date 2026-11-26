// 图层玻璃 = 纯 backdrop-filter 模糊（第41轮引入，第51轮按用户反馈简化）。
//
// 为什么删掉 SVG 折射管线：旧实现用 feDisplacementMap 把背景按红/绿/蓝三通道各自位移，
// 再用 feColorMatrix 分离单通道、feOffset 水平错开、screen 合成——这是「色散玻璃」的物理模拟，
// 但副作用是任何彩色背景都会被拆成红蓝分离的彩虹条纹（用户在多张截图里都能看到）。
// 结论：只要三通道位移不同就必然出色边，不存在「把色差调小就没有」的中间态，故整条管线移除。
//
// 收益：不再创建隐藏 <svg> 与每元素 <filter>，大面板（全屏弹窗、知识库三栏）也不会触发 SVG 重绘；
// 视觉回到「模糊 + 轻微提亮」的 macOS 半透明材质，背景本色不被拆分。

export interface GlassParams {
  blur: number      // 模糊半径（px）
  saturate: number  // 饱和度：保持背景本色，避免暗色壁纸被糊成灰
  sheen: number     // 边缘高光强度 0~1（语义透传：实际由根变量 --glass-glow 消费）
}

// 应用玻璃：写 backdrop-filter 并标记 dataset，便于排查「哪层没生效」。
export function applyGlass(el: HTMLElement, p: GlassParams): void {
  // saturate / brightness 只作用于元素背后的画面，不会让文字变淡；
  // brightness 略微提亮：低 alpha 玻璃面压在暗色壁纸或深色光斑上会「压灰」，抬亮后才是透亮观感。
  const f = `blur(${Math.max(0, p.blur)}px) saturate(${p.saturate}) brightness(1.07)`
  el.style.backdropFilter = f
  el.style.setProperty('-webkit-backdrop-filter', f)
  el.dataset.l2Glass = 'blur'
  // 边缘内高光不在这里写内联 box-shadow（第50轮）：
  // 内联阴影优先级最高，会压掉 .widget-c:hover / .lcard:hover 等类阴影；改由根变量 --glass-glow
  // 提供，元素自己的 box-shadow 末尾拼接该变量，两者可叠加、谁都不覆盖谁。
  if (!el.dataset.l2GlassOn) el.dataset.l2GlassOn = '1'
}

// 清除玻璃：还原内联样式，视觉回到实底状态（默认关时不做任何注入，零回归）
export function clearGlass(el: HTMLElement): void {
  el.style.backdropFilter = ''
  el.style.removeProperty('-webkit-backdrop-filter')
  delete el.dataset.l2GlassOn
  // 兼容热更新/旧版本：旧实现可能给元素留下内联 alpha，这里一并清掉，回落到 root 变量
  for (const v of ['--l2-a', '--surf-a', '--tb-a', '--l3-a', '--l4-a', '--l2-sat'] as const) el.style.removeProperty(v)
  delete el.dataset.l2Glass
}
