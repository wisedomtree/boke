<script setup lang="ts">
// 歌词舞台（第41轮）：把当前歌词做成「上一行 / 当前行 / 下一行」居中窗口，当前行高亮放大。
// - 行衰减采用参考项目公式（depthZ/scale），映射为 translateY / scale / opacity / blur；
// - 双语：仅显示 LRC 自带译文（fx.lyricTrans='auto' 且有 trans 时同屏显示），不做翻译请求；
// - 无歌词（纯音乐）→ 5×5 律动网格（复用 player.gridAmp）；
// - 点击行 → seek 到该行时间；窗口比可见行多渲染 2 行并以 0 透明度藏在边缘，避免换行时硬弹出。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { usePlayerStore } from '@/stores/player'
import { useUiStore } from '@/stores/ui'
import { stagePose } from '@/composables/fx/stagePose'

const props = withDefaults(defineProps<{ compact?: boolean; rows?: number }>(), { compact: false })

const ui = useUiStore()
const ps = usePlayerStore()
const { lines, curIdx, t, gridAmp, playing } = storeToRefs(ps)

// 可见行数：显式 rows 优先，否则取个性化配置（3/5/7），钳制到奇数
const rows = computed(() => {
  const r = props.rows ?? ui.fx.lyricRows ?? 3
  return r % 2 === 0 ? r + 1 : Math.max(3, Math.min(9, r))
})
const half = computed(() => (rows.value - 1) / 2)
const showTrans = computed(() => ui.fx.lyricTrans !== 'off')

interface Row { k: number; i: number; time: number; text: string; trans?: string }
// 窗口行：偏移 k ∈ [-span, span]，span = half+1（多出的 1 行藏在边缘作进出缓冲）
const windowRows = computed<Row[]>(() => {
  const ls = lines.value
  if (!ls.length) return []
  const span = half.value + 1
  const c = curIdx.value < 0 ? 0 : curIdx.value
  const out: Row[] = []
  for (let k = -span; k <= span; k++) {
    const i = c + k
    if (i < 0 || i >= ls.length) continue
    const ln = ls[i]
    out.push({ k, i, time: ln.time, text: ln.text, trans: showTrans.value ? ln.trans : undefined })
  }
  return out
})

// 行样式：第48轮按参考项目重新标定层次——
//   · 当前行 scale/opacity 满值并额外放大，远行快速衰减到 0（窗口边缘不留「灰字」）；
//   · 模糊随行距加深（远行像失焦的背景），位移走 CSS 变量 --k × --gap，舞台/组件各自一套行距。
// 用 --k（行偏移）而不是直接算 px：同一套样式只需在 .lys / .lys.compact 改 --gap 就能换舞台/组件尺度。
function rowStyle(k: number): Record<string, string> {
  const a = Math.abs(k)
  const sc = Math.max(0.74, Math.min(1.04, 1 - a * (props.compact ? 0.05 : 0.075)))
  const op = a > half.value ? 0 : Math.max(0, 1 - a * (props.compact ? 0.28 : 0.34))
  const blur = Math.min(props.compact ? 1.1 : 2.8, a * (props.compact ? 0.4 : 0.9))
  return {
    '--k': String(k),
    '--sc': sc.toFixed(3),
    '--op': op.toFixed(3),
    '--blur': `${blur.toFixed(2)}px`,
  }
}

function ringOf(i: number): number {
  return Math.max(Math.abs(((i / 5) | 0) - 2), Math.abs((i % 5) - 2))
}

// 卡拉 OK 进度：当前行从「起点」到「下一行起点」的时间占比 → --lp（0~1）。
// 参考项目的歌词是「逐字/逐行填充」，这里用渐变硬停点模拟；时间来自 player 的 t（timeupdate），
// 再用 CSS @property 过渡抹平 4Hz 的采样台阶，避免填充一格一格跳。
const lineIdx = computed(() => (curIdx.value < 0 ? 0 : curIdx.value))
const lp = computed(() => {
  if (!ui.fx.lyricKaraoke || !playing.value) return 1
  const ls = lines.value
  const a = ls[lineIdx.value]?.time
  if (a == null) return 1
  const b = ls[lineIdx.value + 1]?.time ?? a + 3
  if (b <= a) return 1
  return Math.max(0, Math.min(1, (t.value - a) / (b - a)))
})

// 第48轮用户第7点：舞台（弹窗整块）与组件（侧栏小卡）的歌词字号/上下位移各自独立，
// 否则同一个倍率放在 116px 小卡与 900px 舞台上必然有一边不合适。
const lsz = computed(() => (props.compact ? ui.fx.lyricMiniSize : ui.fx.lyricSize))
const loff = computed(() => (props.compact ? ui.fx.lyricMiniY : ui.fx.lyricY))

// ---- 随视角变化（第49轮用户第3点）----
// 参考项目的歌词是「摆在世界里的一个平面」，相机绕场旋转时它会自然产生透视倾斜与视差；
// 我们的歌词是 2D DOM 层，这里用 stagePose 的累计角度实时写 CSS 变量，得到同样的「跟着视角偏转」。
// 为什么用 rAF 直写 CSS 变量而不是 Vue 响应式：视角每帧都在变，走响应式会让整棵歌词树每帧 diff。
// 组件（侧栏小卡）没有舞台，不接管视角；同时这里也是「歌词不能被框选」的保障（见 CSS user-select）。
const root = ref<HTMLElement | null>(null)
let poseRaf = 0
function tickPose(): void {
  const el = root.value
  if (el) {
    const ry = Math.max(-0.8, Math.min(0.8, stagePose.rotY))
    const rx = Math.max(-0.7, Math.min(0.7, stagePose.rotX))
    el.style.setProperty('--pry', `${(ry * 16).toFixed(2)}deg`)
    el.style.setProperty('--prx', `${(-rx * 12).toFixed(2)}deg`)
    // 位移方向与相机反向：拖右 → 世界向左滑，歌词略微退后，形成「贴在世界里」的视差
    el.style.setProperty('--ptx', `${(ry * -24).toFixed(1)}px`)
    el.style.setProperty('--pty', `${(rx * 12).toFixed(1)}px`)
  }
  poseRaf = requestAnimationFrame(tickPose)
}
onMounted(() => {
  if (props.compact) return
  poseRaf = requestAnimationFrame(tickPose)
})
onBeforeUnmount(() => { if (poseRaf) cancelAnimationFrame(poseRaf); poseRaf = 0 })
</script>

<template>
  <div ref="root" class="lys" :class="{ compact }"
    :style="{ '--rows': rows, '--glow': ui.fx.lyricGlow, '--lp': lp.toFixed(4),
      '--lsz': lsz, '--loff': `${loff}px` }">
    <template v-if="lines.length">
      <div v-for="r in windowRows" :key="r.i" class="lys-row"
        :class="{ on: r.k === 0, hasTrans: !!r.trans }"
        :style="rowStyle(r.k)" @click="ps.seek(r.time)">
        <span class="lys-txt">{{ r.text }}</span>
        <span v-if="r.trans" class="lys-trans">{{ r.trans }}</span>
      </div>
    </template>
    <!-- 纯音乐：5×5 律动网格（低音居中 / 高音在外），复用 player.gridAmp -->
    <div v-else class="lys-grid" aria-hidden="true">
      <i v-for="(a, i) in gridAmp" :key="i" class="lys-cell" :class="`ring${ringOf(i)}`"
        :style="{ '--amp': a.toFixed(3) }"></i>
    </div>
    <span class="lys-time">{{ playing ? '♪' : '暂停' }}</span>
  </div>
</template>

<style scoped>
/* 歌词舞台（第48轮按参考项目重标定）：
   - 舞台与组件通过 --gap / --fs / --fs-on 三组变量区分尺度，样式只写一份；
   - 上下用遮罩淡出，避免窗口边缘出现「被硬切一半」的灰字；
   - 行用 --k × --gap 位移（合成层过渡），当前行再叠加一层品牌柔光。 */
/* @property 让 --lp 可被 CSS 过渡（普通自定义属性是离散值，无法补间） */
@property --lp { syntax: '<number>'; inherits: true; initial-value: 1 }
/* 舞台态字号/行距按弹窗宽度（容器查询 cqi）缩放：固定 px 在 880px 窗口里还算合适，
   一切到全屏（1512px）就显得像脚注，与参考项目「歌词是画面主角」的观感差很远。
   clamp 上限保证超宽屏不会把 7 行窗口撑出舞台；组件态（compact）仍是固定 px，见下。 */
.lys{position:relative;flex:1;min-height:150px;overflow:hidden;
  --gap:clamp(26px, 3.3cqi, 52px);
  --fs:clamp(14px, 1.9cqi, 30px);
  --fs-on:clamp(18px, 2.4cqi, 40px);
  --fs-tr:clamp(11px, 1.45cqi, 22px);
  --fs-tr-on:clamp(12px, 1.6cqi, 24px);
  --glow:1;--lsz:1;--loff:0px;
  /* 第49轮用户第3点：歌词随舞台视角偏转（变量由 rAF 直写，见 script）；
     同时禁止文本选择——拖拽转视角时若能把歌词刷成选区，画面会立刻「花掉」。 */
  transform:perspective(1000px) rotateX(var(--prx,0deg)) rotateY(var(--pry,0deg))
    translate3d(var(--ptx,0px),var(--pty,0px),0);
  transform-origin:50% 46%;
  user-select:none;-webkit-user-select:none;cursor:default;
  transition:--lp .32s linear;
  -webkit-mask-image:linear-gradient(to bottom, transparent 0, #000 13%, #000 87%, transparent 100%);
  mask-image:linear-gradient(to bottom, transparent 0, #000 13%, #000 87%, transparent 100%)}
.lys.compact{min-height:118px;--gap:22px;--fs:11px;--fs-on:13px;--fs-tr:9.5px;--fs-tr-on:10.5px;
  -webkit-mask-image:linear-gradient(to bottom, transparent 0, #000 9%, #000 91%, transparent 100%);
  mask-image:linear-gradient(to bottom, transparent 0, #000 9%, #000 91%, transparent 100%)}
/* --loff 是用户在 DIY 面板里调的整块垂直位移：加在行的基准居中上，所有行一起平移 */
.lys-row{position:absolute;left:0;right:0;top:50%;padding:2px 6px;cursor:pointer;text-align:center;z-index:0;
  transform:translateY(calc(-50% + var(--k,0) * var(--gap) + var(--loff,0px))) scale(var(--sc,1));
  opacity:var(--op,1);filter:blur(var(--blur,0));
  transition:transform 420ms var(--ease-out),opacity 420ms var(--ease-out),filter 420ms var(--ease-out)}
/* 当前行：柔光底（品牌色径向）+ 提升层级，让「正在唱」成为唯一的视觉焦点 */
.lys-row.on{z-index:1;opacity:1;filter:none}
.lys-row.on::before{content:'';position:absolute;left:50%;top:50%;width:min(92%,520px);height:170%;
  transform:translate(-50%,-50%);border-radius:50%;pointer-events:none;
  background:radial-gradient(closest-side, color-mix(in srgb, var(--brand) 30%, transparent), transparent 76%);
  opacity:calc(.16 * var(--glow));filter:blur(10px)}
/* 字号 = 基准(舞台/组件各自一套) × --lsz（用户在 DIY 里调） */
.lys-txt{display:block;font-size:calc(var(--fs) * var(--lsz));line-height:1.45;font-weight:600;
  color:color-mix(in srgb, var(--ink-3) 86%, transparent);letter-spacing:.01em;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* 当前行 = 卡拉 OK 渐变：已唱部分品牌色，未唱部分仍在墨灰色。
   硬停点放在 --lp，结合上方 @property 过渡 → 随时间平滑填充，而不是整行突变。 */
.lys-row.on .lys-txt{font-size:calc(var(--fs-on) * var(--lsz));font-weight:800;
  color:transparent;
  background:linear-gradient(90deg,
    var(--brand) 0%,
    var(--brand-3,var(--brand)) calc(var(--lp,1) * 100%),
    color-mix(in srgb,var(--ink-3) 74%,transparent) calc(var(--lp,1) * 100%));
  -webkit-background-clip:text;background-clip:text;
  text-shadow:0 0 calc(16px * var(--glow)) color-mix(in srgb,var(--brand) 46%,transparent),
    0 0 calc(38px * var(--glow)) color-mix(in srgb,var(--brand) 22%,transparent)}
.lys-trans{display:block;font-size:calc(var(--fs-tr) * var(--lsz));line-height:1.4;margin-top:2px;
  color:color-mix(in srgb, var(--ink-3) 78%, transparent);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lys-row.on .lys-trans{font-size:calc(var(--fs-tr-on) * var(--lsz));opacity:.95;
  color:color-mix(in srgb, var(--brand) 34%, var(--ink-2))}

/* 纯音乐：5×5 律动网格（真实 2D 圆点 + 振幅辉光，轻量版） */
.lys-grid{position:absolute;inset:0;display:grid;place-items:center}
.lys-grid{grid-template-columns:repeat(5,1fr);grid-template-rows:repeat(5,1fr);gap:6px;
  width:min(66%,150px);aspect-ratio:1;margin:auto}
.lys-cell{border-radius:4px;transition:background var(--dur-fast),box-shadow var(--dur-fast);
  background:color-mix(in srgb,var(--brand) calc((22% + var(--amp,0) * 48%) * var(--ring-a,1)),transparent);
  box-shadow:0 0 calc(var(--amp,0) * 10px) color-mix(in srgb,var(--brand) calc(var(--amp,0) * 46% * var(--ring-a,1)),transparent)}
.lys-cell.ring1{--ring-a:.95}
.lys-cell.ring2{--ring-a:.8}

.lys-time{position:absolute;right:6px;bottom:2px;font-size:10px;color:var(--ink-3);opacity:.6;pointer-events:none}
</style>