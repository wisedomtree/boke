// 初始页「进入首页」时间线（单位：秒）。单一源：BlogHero（文字移出 / 银河成形渐隐）与
// BlogView（三栏分时进入）共用，避免两处各写一套数字导致时间线漂移。
//
// 第36轮：进入交互由「一次性触发、关键帧播完」改为「进度驱动、变量映射」——
// 滚轮/点击/键盘推进一个统一的进度 p(0~1)，各元素按下面的时间线换算为「归一化区间」，
// 再由 CSS 变量 --hp-*（见 HERO_RANGE 与 BlogHero 的逐帧下发）映射位移/透明度。
// 这样滚轮可以 1:1 拖动动画、松手吸附到两端，而点击仍可一键快速播完。
//
//   前段（并行）  ：左右文字移出、顶栏落入、银河成形（图形自身持续自转）
//   后段（交叉）  ：银河渐隐 ∥ 三栏分时进入（左 → 右 → 中）

export const HERO_SEQ = {
  // —— 前段：文字退场 + 银河成形（并行）——
  textOut: 0.32,      // 左右文字 / 播放器移出时长
  gfxMorph: 0.40,     // 浅色 01 地球→银河 的成形时长（与文字移出并行；深色太阳系无此段）

  // —— 后段：银河渐隐（start=渐隐起点，dur=渐隐时长）——
  gfxOutStart: 0.44, gfxOutDur: 0.52,

  // —— 后段：相机前推/回正（T39）。进入首页时相机从「用户自由视角」收敛回基准并向前推进，
  //     形成 dolly-in 收束；起点与三栏进入同期，让「视角归位」与「内容进入」同节奏。
  camPushStart: 0.36,

  // —— 后段：三栏进入（start=该栏开始进入时刻，dur=进入时长）——
  // 第57轮：左右栏改为同一起点（此前 rightInStart 比 leftInStart 晚 0.12s，视觉上像「左快右慢、
  // 两边动画不同步」）。左右同时滑入、中栏稍后补齐，形成「两翼 → 中心」的整体节奏。
  leftInStart: 0.44, leftInDur: 0.32,
  rightInStart: 0.44, rightInDur: 0.32,
  midInStart: 0.68, midInDur: 0.38,

  // 名义总时长：点击一键进入时进度 p 大致在此时刻收敛到 1（吸附时间常数由它反推，见 BlogHero）。
  total: 1.10,
} as const

// 归一化区间（0~1）：把「秒」除以总时长，得到每个元素在进度轴上的起止点。
// BlogHero 用它把统一进度 p 拆成各元素的子进度（--hp-text / --hp-gfx / --hp-left / --hp-right / --hp-mid）。
export const HERO_RANGE = (() => {
  const T = HERO_SEQ.total
  const n = (s: number) => s / T
  return {
    textOut: n(HERO_SEQ.textOut),                                              // 文字移出：0 → textOut
    gfxStart: n(HERO_SEQ.gfxOutStart), gfxEnd: n(HERO_SEQ.gfxOutStart + HERO_SEQ.gfxOutDur),
    leftStart: n(HERO_SEQ.leftInStart), leftEnd: n(HERO_SEQ.leftInStart + HERO_SEQ.leftInDur),
    rightStart: n(HERO_SEQ.rightInStart), rightEnd: n(HERO_SEQ.rightInStart + HERO_SEQ.rightInDur),
    midStart: n(HERO_SEQ.midInStart), midEnd: n(HERO_SEQ.midInStart + HERO_SEQ.midInDur),
    morph: n(HERO_SEQ.gfxMorph),                                               // 地球→银河 成形：0 → morph
    camPush: n(HERO_SEQ.camPushStart),                                         // 相机前推/回正：camPush → 1
  } as const
})()