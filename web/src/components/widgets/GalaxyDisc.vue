<script setup lang="ts">
// 星系圆盘（第29轮 n3 组件隔离 / 第48轮改为旋转专辑封面）：
// 从 GalaxyPlayer 抽出的纯展示视觉件。第48轮用户第7点：把内圈唱片换成「旋转的专辑封面」，
// 保留外圈刻度 / 弧形高光 / 玻璃盖面 / 轨道虚线，让圆盘仍像一台实体唱机而不是一张图片。
// 无封面（本地曲目/上游缺失）时复用 TrackCover 的哈希生成封面 + 首字，视觉不退化成空盘。
import { computed } from 'vue'
import { useUiStore } from '@/stores/ui'
import TrackCover from './TrackCover.vue'
import Icon from '@/components/Ui/Icon'

const props = defineProps<{
  angle: number            // 主环旋转角（度，父级 rAF 引擎驱动）
  angle2: number           // 装饰带反向旋转角（度）
  playing: boolean         // 播放态（决定按钮语义与提示）
  static?: boolean         // 纯展示态：不拦截点击、不渲染提示（供弹窗面板去重，播放控制由下方传输条承担）
  name?: string
  artist?: string | null
  cover?: string | null
}>()
const emit = defineEmits<{ (e: 'toggle'): void }>()

const ui = useUiStore()
const isDark = computed(() => ui.theme === 'dark')

const rotorStyle = computed(() => ({ transform: `rotate(${props.angle}deg)` }))
const beltStyle = computed(() => ({ transform: `rotate(${props.angle2}deg)` }))
const coverName = computed(() => props.name || '♪')
</script>

<template>
  <component :is="static ? 'div' : 'button'" class="gd"
    :class="{ dark: isDark, 'gd-static': static, 'is-playing': playing }"
    :type="static ? undefined : 'button'" :title="static ? undefined : (playing ? '暂停' : '播放')"
    :aria-label="static ? undefined : (playing ? '暂停' : '播放')"
    @click="static ? undefined : emit('toggle')">
    <!-- 刻度环 / 弧形高光 / 玻璃盖面：不参与旋转，保住「唱机表盘」的稳定感 -->
    <span class="gd-ticks" aria-hidden="true"></span>
    <span class="gd-rotor" :style="rotorStyle">
      <!-- 唱片外圈（黑胶纹路 + 旋转反光），封面坐在它中间 -->
      <span class="gd-vinyl" aria-hidden="true"></span>
      <span class="gd-cover">
        <TrackCover :name="coverName" :artist="artist" :cover="cover" fill :size="44" />
        <span class="gd-gloss" aria-hidden="true"></span>
      </span>
      <span class="gd-hole" aria-hidden="true"></span>
    </span>
    <span class="gd-rim" aria-hidden="true"></span>
    <span class="gd-sheen" aria-hidden="true"></span>
    <span class="gd-belt" :style="beltStyle" aria-hidden="true"></span>
    <!-- 悬停提示：只显示播放/暂停语义，不遮挡封面（默认全透明，hover 才浮出） -->
    <span v-if="!static" class="gd-hint" aria-hidden="true">
      <Icon v-if="!playing" name="play" :size="15" />
      <span v-else class="gd-pb"><i></i><i></i></span>
    </span>
  </component>
</template>

<style scoped>
/* 尺寸由父级 --gs 决定（侧栏 widget 116px / 初始页 180px / 弹出播放器可更大），未提供时兜底 180px */
.gd{position:relative;flex:none;width:var(--gs,180px);height:var(--gs,180px);border-radius:50%;padding:0;cursor:pointer;
  border:1px solid color-mix(in srgb, var(--brand) 26%, var(--line));
  background:radial-gradient(circle at 50% 50%, color-mix(in srgb, var(--brand) 10%, transparent), transparent 72%);
  box-shadow:0 12px 30px -14px color-mix(in srgb, var(--brand) 28%, transparent),
    0 0 0 1px color-mix(in srgb, var(--brand) 7%, transparent)}
.gd.dark{border-color:color-mix(in srgb, var(--brand) 26%, transparent);
  background:radial-gradient(circle at 50% 50%, color-mix(in srgb, var(--brand) 16%, transparent), transparent 74%)}
.gd.gd-static{cursor:default}
/* 呼吸内环：播放时才亮起，静止时只留极淡的品牌色，避免侧栏里常驻抢眼 */
.gd::before{content:'';position:absolute;inset:0;border-radius:50%;pointer-events:none;
  background:radial-gradient(circle, transparent 44%, color-mix(in srgb, var(--brand) 24%, transparent) 74%, transparent 84%);
  opacity:.18;transition:opacity .5s var(--ease-out)}
.gd.is-playing::before{animation:gd-breathe 3.8s ease-in-out infinite}
@keyframes gd-breathe{0%,100%{opacity:.3;transform:scale(.985)}50%{opacity:.8;transform:scale(1.015)}}
/* 刻度环：外沿 6° 一格，像仪表盘的精细刻度（不参与旋转，保持「表盘」稳定感） */
.gd-ticks{position:absolute;inset:0;border-radius:50%;pointer-events:none;opacity:.5;
  background:repeating-conic-gradient(from 0deg, color-mix(in srgb, var(--brand) 34%, transparent) 0deg .55deg, transparent .55deg 6deg);
  -webkit-mask:radial-gradient(circle, transparent 57%, #000 58% 60%, transparent 61%);
  mask:radial-gradient(circle, transparent 57%, #000 58% 60%, transparent 61%)}
/* 弧形高光（随圆盘旋转）：给平面圆盘一层「玻璃表盖」的厚度与反光 */
.gd-rim{position:absolute;inset:3px;border-radius:50%;pointer-events:none;opacity:.5;
  background:conic-gradient(from 205deg, transparent 0deg, rgba(255,255,255,.3) 34deg,
    rgba(255,255,255,.06) 96deg, transparent 140deg, transparent 360deg);
  -webkit-mask:radial-gradient(circle, transparent 60%, #000 61%);
  mask:radial-gradient(circle, transparent 60%, #000 61%);
  will-change:transform;animation:gd-rim 11s linear infinite}
.gd.gd-static .gd-rim,.gd:not(.is-playing) .gd-rim{animation-play-state:paused}
@keyframes gd-rim{to{transform:rotate(360deg)}}
/* 盖面高光：左上柔和的斜向反光，深色主题降低占比避免发灰 */
.gd-sheen{position:absolute;inset:1px;border-radius:50%;pointer-events:none;
  background:linear-gradient(142deg, rgba(255,255,255,.2) 0%, rgba(255,255,255,.04) 32%, transparent 50%);
  mix-blend-mode:screen}
.gd.dark .gd-sheen{opacity:.5}
.gd-rotor{position:absolute;inset:0;display:block;will-change:transform}
/* 黑胶外圈：细密同心纹 + 斜向反光；纹路随圆盘一起转，观感上「在走」而不是一张静止图片 */
.gd-vinyl{position:absolute;inset:5%;border-radius:50%;
  background:
    repeating-radial-gradient(circle at 50% 50%, rgba(255,255,255,.055) 0 1px, transparent 1px 5px),
    conic-gradient(from 200deg, rgba(255,255,255,.10), transparent 28%, rgba(255,255,255,.05) 52%, transparent 74%),
    radial-gradient(circle at 50% 50%, #15171f 0%, #0b0c12 72%, #05060a 100%);
  box-shadow:inset 0 0 0 1px rgba(255,255,255,.14), inset 0 0 26px rgba(0,0,0,.65), 0 6px 16px -8px rgba(0,0,0,.55)}
/* 旋转的专辑封面：圆形裁切 + 内缘亮边，像唱片中央贴的那张方形贴纸被压在圆盘下 */
.gd-cover{position:absolute;inset:14%;border-radius:50%;overflow:hidden;
  box-shadow:0 8px 22px -8px rgba(0,0,0,.6), inset 0 0 0 1px rgba(255,255,255,.22)}
.gd-gloss{position:absolute;inset:0;border-radius:50%;pointer-events:none;
  background:linear-gradient(142deg, rgba(255,255,255,.26) 0%, rgba(255,255,255,.06) 36%, transparent 58%);
  mix-blend-mode:screen}
/* 中心轴孔：一个很小的暗点，让「封面 + 唱片」的层次成立 */
.gd-hole{position:absolute;left:50%;top:50%;width:7%;aspect-ratio:1;transform:translate(-50%,-50%);
  border-radius:50%;background:radial-gradient(circle, #06070b 55%, rgba(255,255,255,.18) 100%);
  box-shadow:0 0 0 1.5px rgba(255,255,255,.10), inset 0 0 3px rgba(0,0,0,.9);pointer-events:none}
/* 无真实封面时 TrackCover 会画「首字 + 渐变」，字号跟随圆盘直径而不是固定 34px */
.gd-cover :deep(.tc){border-radius:0}
.gd-cover :deep(.tc b){font-size:calc(var(--gs,180px) * .34);text-shadow:0 2px 8px rgba(0,0,0,.45)}
/* 悬停播放提示：半透明圆形底，避免纯图标看不清 */
.gd-hint{position:absolute;left:50%;top:50%;width:34%;aspect-ratio:1;transform:translate(-50%,-50%) scale(.9);
  display:grid;place-items:center;border-radius:50%;color:#fff;opacity:0;pointer-events:none;
  background:rgba(10,12,20,.42);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);
  transition:opacity var(--dur-fast),transform var(--dur-fast) var(--ease-out)}
.gd:hover .gd-hint,.gd:focus-visible .gd-hint{opacity:.95;transform:translate(-50%,-50%) scale(1)}
.gd-pb{display:flex;gap:3px;align-items:center}
.gd-pb i{display:block;width:3.5px;height:13px;border-radius:2px;background:currentColor}
/* 轨道环（反向慢转）：小行星带虚线，两种主题均带品牌色调 */
.gd-belt{position:absolute;inset:5%;border-radius:50%;border:1px dashed color-mix(in srgb, var(--brand) 35%, transparent);will-change:transform}
.gd:not(.dark) .gd-belt{border-style:solid;border-color:color-mix(in srgb, var(--brand) 20%, var(--line))}
/* 极简降级：low 质量档/静态场景不做旋转与呼吸，只保留静态刻度与高光 */
.gd.gd-static::before{animation:none}
</style>
