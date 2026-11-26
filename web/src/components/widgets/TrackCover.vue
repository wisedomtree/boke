<script setup lang="ts">
// 曲目封面（第46轮，第47轮补真实封面）：
// 账号曲目由后端从上游（酷狗）回传 cover 地址，优先显示真实专辑封面；
// 本地曲目/上游缺失/加载失败时，用「曲名哈希 → 两个相邻品牌色相」生成稳定的渐变封面 + 首字标记，
// 保证离线可用、每首歌视觉可辨识（同一首歌颜色恒定）。
import { computed, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  name: string
  artist?: string | null
  size?: number
  cover?: string | null
  // 第48轮：填满父容器（GalaxyDisc 的旋转圆盘封面用），size 只影响无封面时的首字字号
  fill?: boolean
}>(), { size: 34 })

// 加载失败（防盗链/上游 404）时回落到生成封面，不能让歌单出现破图
const broken = ref(false)
watch(() => props.cover, () => { broken.value = false })
const showReal = computed(() => !!props.cover && !broken.value)

// 名称哈希 → 0..359 色相；用曲名+歌手，避免同名不同歌撞色
function hashHue(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) % 360
  return h
}
const key = computed(() => `${props.name}|${props.artist || ''}`)
const hue = computed(() => hashHue(key.value))
const initial = computed(() => (props.name || '♪').trim().charAt(0).toUpperCase())

const style = computed<Record<string, string>>(() => ({
  ...(props.fill
    ? { width: '100%', height: '100%' }
    : { width: `${props.size}px`, height: `${props.size}px` }),
  // 同族双色 + 左上高光：小尺寸下也像一张有层次的唱片封面
  background: `radial-gradient(120% 120% at 22% 12%, hsl(${hue.value} 78% 68% / .95), transparent 62%),` +
    `linear-gradient(145deg, hsl(${hue.value} 64% 46%), hsl(${(hue.value + 46) % 360} 58% 32%))`,
}))
</script>

<template>
  <span class="tc" :style="style" aria-hidden="true">
    <img v-if="showReal" :src="cover!" alt="" loading="lazy" referrerpolicy="no-referrer"
      @error="broken = true" />
    <b v-else>{{ initial }}</b>
  </span>
</template>

<style scoped>
.tc{flex:none;display:grid;place-items:center;border-radius:7px;overflow:hidden;
  box-shadow:0 1px 0 rgba(255,255,255,.35) inset,0 2px 7px -3px rgba(0,0,0,.4)}
.tc img{width:100%;height:100%;object-fit:cover;display:block}
.tc b{font-size:calc(v-bind(size) * .42px);font-weight:800;color:#fff;
  text-shadow:0 1px 2px rgba(0,0,0,.35);letter-spacing:.2px}
</style>
