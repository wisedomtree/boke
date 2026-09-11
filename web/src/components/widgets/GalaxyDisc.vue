<script setup lang="ts">
// 星系圆盘（第29轮 n3 组件隔离）：从 GalaxyPlayer 抽出的纯展示视觉件。
// 深色主题=转动太阳系、浅色主题=转动 01 星系；旋转角度/播放态由父级经 player store 传入，
// 本组件不持有音频与动画状态，点击仅 emit('toggle')，供 widget、初始页与弹出播放器复用。
import { computed } from 'vue'
import { useUiStore } from '@/stores/ui'

const props = defineProps<{
  angle: number            // 主环旋转角（度，父级 rAF 引擎驱动）
  angle2: number           // 装饰带反向旋转角（度）
  playing: boolean         // 播放态（决定按钮语义与提示）
  static?: boolean         // 纯展示态：不拦截点击、不渲染提示（供弹窗面板去重，播放控制由下方传输条承担）
}>()
const emit = defineEmits<{ (e: 'toggle'): void }>()

const ui = useUiStore()
const isDark = computed(() => ui.theme === 'dark')

const rotorStyle = computed(() => ({ transform: `rotate(${props.angle}deg)` }))
const beltStyle = computed(() => ({ transform: `rotate(${props.angle2}deg)` }))

// 浅色主题 01 星系的环上字符（均匀分布在圆环上）
const BITS = Array.from({ length: 28 }, (_, i) => ({
  a: Math.round((i * 360) / 28),
  ch: i % 3 === 0 ? '1' : '0',
  big: i % 7 === 0,
}))
</script>

<template>
  <component :is="static ? 'div' : 'button'" class="gd" :class="{ dark: isDark, 'gd-static': static }"
    :type="static ? undefined : 'button'" :title="static ? undefined : (playing ? '暂停' : '播放')"
    :aria-label="static ? undefined : (playing ? '暂停' : '播放')"
    @click="static ? undefined : emit('toggle')">
    <span class="gd-rotor" :style="rotorStyle">
      <!-- 深色：太阳系（无 id 渐变，纯分层圆避免多实例 SVG id 冲突） -->
      <svg v-if="isDark" class="gd-sys" viewBox="-100 -100 200 200" aria-hidden="true">
        <circle class="halo" r="46" />
        <circle class="halo h2" r="33" />
        <circle class="sun" r="16" />
        <circle class="suncore" r="9" />
        <circle class="orb" r="52" />
        <circle class="orb" r="72" />
        <circle class="orb" r="92" />
        <circle class="pl p1" cx="52" cy="0" r="4.5" />
        <circle class="pl p2" cx="-72" cy="0" r="6" />
        <circle class="pl p3" cx="92" cy="0" r="3.5" />
      </svg>
      <!-- 浅色：01 星系 -->
      <span v-else class="gd-bits" aria-hidden="true">
        <span v-for="(b, i) in BITS" :key="i" :class="{ big: b.big }"
          :style="{ transform: `translate(-50%, -50%) rotate(${b.a}deg) translateY(calc(var(--gs, 180px) * -0.4))` }">{{ b.ch }}</span>
      </span>
    </span>
    <span v-if="!isDark" class="gd-moon" aria-hidden="true"></span>
    <span class="gd-belt" :style="beltStyle" aria-hidden="true"></span>
  </component>
</template>

<style scoped>
/* 尺寸由父级 --gs 决定（侧栏 widget 116px / 初始页 180px / 弹出播放器可更大），未提供时兜底 180px */
.gd{position:relative;flex:none;width:var(--gs,180px);height:var(--gs,180px);border-radius:50%;padding:0;cursor:pointer;
  border:1px solid var(--line);background:radial-gradient(circle at 50% 50%, color-mix(in srgb, var(--brand) 8%, transparent), transparent 72%)}
/* 浅色主题：品牌色调边框 + 外沿柔光，让「01 星系 + 轨道环 + 月球」呈现行星氛围 */
.gd:not(.dark){border-color:color-mix(in srgb, var(--brand) 26%, var(--line));
  box-shadow:0 12px 30px -14px color-mix(in srgb, var(--brand) 28%, transparent),
    0 0 0 1px color-mix(in srgb, var(--brand) 7%, transparent)}
.gd.dark{border-color:color-mix(in srgb, var(--brand) 26%, transparent);
  background:radial-gradient(circle at 50% 50%, color-mix(in srgb, var(--brand) 16%, transparent), transparent 74%)}
.gd.gd-static{cursor:default}
.gd-rotor{position:absolute;inset:0;display:block;will-change:transform}
.gd-sys{position:absolute;inset:0;width:100%;height:100%}
.gd-sys .orb{fill:none;stroke:color-mix(in srgb, var(--brand) 30%, transparent);stroke-width:.7}
.gd-sys .halo{fill:#FF9F0A;opacity:.09}
.gd-sys .halo.h2{opacity:.15}
.gd-sys .sun{fill:#FFC46B}
.gd-sys .suncore{fill:#FFE7BD}
.gd-sys .pl.p1{fill:var(--brand-2)}
.gd-sys .pl.p2{fill:var(--brand-3)}
.gd-sys .pl.p3{fill:#64D2FF}
/* 浅色 01 星系环：字符采用品牌色系（小 0/1 偏蓝、大亮字为品牌紫），带微光 */
.gd-bits{position:absolute;inset:0;display:block}
.gd-bits span{position:absolute;left:50%;top:50%;font-family:var(--mono);font-size:9.5px;line-height:1;
  color:var(--brand-2);opacity:.5;will-change:transform}
.gd-bits span.big{font-size:12.5px;font-weight:700;color:var(--brand);opacity:.95;
  text-shadow:0 0 8px color-mix(in srgb, var(--brand) 40%, transparent)}
/* 浅色中心「月球」：柔和径向渐变呈现球面受光，边框/光晕取品牌色 */
.gd-moon{position:absolute;left:50%;top:50%;width:22%;aspect-ratio:1;transform:translate(-50%,-50%);border-radius:50%;
  background:radial-gradient(circle at 32% 30%, color-mix(in srgb, var(--paper) 88%, #fff) 0%,
    color-mix(in srgb, var(--paper) 72%, var(--brand-3)) 76%);
  border:1px solid color-mix(in srgb, var(--brand) 34%, var(--line));
  box-shadow:0 0 16px color-mix(in srgb, var(--brand) 28%, transparent)}
/* 轨道环（反向慢转）：深色为小行星带虚线、浅色为细轨道线，两种主题均带品牌色调 */
.gd-belt{position:absolute;inset:5%;border-radius:50%;border:1px dashed color-mix(in srgb, var(--brand) 35%, transparent);will-change:transform}
.gd:not(.dark) .gd-belt{border-style:solid;border-color:color-mix(in srgb, var(--brand) 20%, var(--line))}
</style>
