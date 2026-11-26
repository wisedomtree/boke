<script setup lang="ts">
// 星系音乐播放器（第29轮 n3 重构）：纯 UI 消费者——音频状态与控制全部来自 player store，
// 本组件不持有 <audio> 也不做实例互斥；hero / 侧栏 widget / 弹出播放器共享同一播放实例。
// 布局：左侧星系圆盘（GalaxyDisc）+ 其正下方控件行 + 右侧曲目名 / 歌词或 5×5 律动网格 / 响度柱状。
import { computed, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useUiStore } from '@/stores/ui'
import { usePlayerStore } from '@/stores/player'
import Icon from '@/components/Ui/Icon'
import GalaxyDisc from './GalaxyDisc.vue'
import LyricsStage from './LyricsStage.vue'

const props = defineProps<{ compact?: boolean; hero?: boolean }>()
const emit = defineEmits<{ (e: 'change', id: string | number): void }>()

const ui = useUiStore()
const ps = usePlayerStore()
const { tracks, cur, loaded, current, playing, vol, mode, lines, gridAmp, barAmp, angle, angle2 } = storeToRefs(ps)

// 个性化配置（T5.5）：仅初始页（非 compact）受 ui.heroMusic.enabled 门控；侧栏 widget 恒显示
const musicOn = computed(() => !!props.compact || ui.heroMusic.enabled)

// 5×5 网格环距（模板着色用）：0=中心(低音) 1=中环 2=外环(高音)——第29轮需求①频谱已反转
function ringOf(i: number): number {
  return Math.max(Math.abs(((i / 5) | 0) - 2), Math.abs((i % 5) - 2))
}

// 音量键展开滑杆（第45轮）：圆盘下方只有两行六键，音量不做常驻滑杆——窄栏里 34px 滑杆几乎不可用；
// 点「音量」键在下方临时展开一整行滑杆，用完可再点收起。弹窗播放器里仍保留常驻音量条。
const volOpen = ref(false)

// 通知外部当前曲目（列表高亮）
watch(cur, (i) => { const tr = tracks.value[i]; if (tr) emit('change', tr.id) })

// 初始页音乐开关实时生效：关闭即停止（仅初始页语义，不影响侧栏手动播放）
watch(() => ui.heroMusic.enabled, (on) => { if (!props.compact && !on) ps.pause() })

onMounted(async () => {
  await ps.ensureTracks()                     // 幂等：hero 与侧栏并发挂载只发一次请求
  if (props.hero) ps.applyHeroMusic()         // 仅初始页：按个人偏好定位音量/循环/曲目
  // 仅初始页(hero)默认开播；侧栏/弹窗等其余位置默认关闭，交由用户手动控制
  if (props.hero && musicOn.value) ps.tryAutoplay()
})

// 播放器控制接口直接透出（BlogHero 滚动离场淡出等既有调用方零改动）
defineExpose({ pause: ps.pause, fadeOutAndPause: ps.fadeOutAndPause, select: ps.select, step: ps.step })
</script>

<template>
  <!-- 个性化开关（T5.5）：侧栏(compact)恒显示；初始页受 ui.heroMusic.enabled 门控 -->
  <template v-if="musicOn">
    <div v-if="tracks.length" class="gp" :class="{ compact, hero }">
    <!-- 左列：星系视觉主体（点击切换播放/暂停）+ 其正下方两行六键（hero 精简模式隐藏整列） -->
    <div v-if="!hero" class="gp-disc">
      <GalaxyDisc :angle="angle" :angle2="angle2" :playing="playing"
        :name="current?.name || '♪'" :artist="current?.artist" :cover="current?.cover"
        @toggle="ps.togglePlay()" />
      <!-- 上层：上一曲 / 播放暂停 / 下一曲；下层：循环 / 曲目列表 / 音量（第45轮） -->
      <div class="gp-six">
        <div class="gp-row">
          <button class="gp-btn" type="button" title="上一曲" aria-label="上一曲" @click="ps.step(-1)">
            <Icon name="arrow-back" :size="13" />
          </button>
          <button class="gp-btn gp-play" type="button" :title="playing ? '暂停' : '播放'"
            :aria-label="playing ? '暂停' : '播放'" @click="ps.togglePlay()">
            <Icon v-if="!playing" name="play" :size="14" />
            <span v-else class="gp-pausebars" aria-hidden="true"><i></i><i></i></span>
          </button>
          <button class="gp-btn" type="button" title="下一曲" aria-label="下一曲" @click="ps.step(1)">
            <Icon name="arrow-r" :size="13" />
          </button>
        </div>
        <div class="gp-row">
          <button class="gp-btn" type="button" :class="{ on: mode === 'single' }"
            :title="mode === 'single' ? '单曲循环（点击切换列表循环）' : '列表循环（点击切换单曲循环）'"
            @click="ps.toggleMode()">
            <Icon :name="mode === 'single' ? 'repeat-one' : 'repeat'" :size="13" />
          </button>
          <button class="gp-btn" type="button" title="曲目列表 / 播放器面板" aria-label="打开播放器面板"
            @click="ui.openWidgetPopup('music')"><Icon name="list" :size="13" /></button>
          <button class="gp-btn" type="button" :class="{ on: volOpen }" title="音量" aria-label="音量"
            :aria-expanded="volOpen" @click="volOpen = !volOpen"><Icon name="volume" :size="13" /></button>
        </div>
        <!-- 音量滑杆：仅在点开音量键时展开（窄栏常驻滑杆不可用） -->
        <div v-if="volOpen" class="gp-vol-row">
          <input v-model.number="vol" class="gp-vol" type="range" min="0" max="100" title="音量" aria-label="音量" />
          <span class="gp-vol-v">{{ vol }}%</span>
        </div>
      </div>
    </div>

    <!-- 右列：曲目名 + 歌词/律动网格 + 响度柱状（控制键全部在圆盘下方，不再占右列） -->
    <div class="gp-side">
      <div class="gp-meta">
        <span class="gp-name" :title="current?.name">{{ current?.name }}</span>
        <span class="gp-idx">{{ cur + 1 }}/{{ tracks.length }}</span>
      </div>
      <!-- 有歌词：复用 LyricsStage（可与弹窗一致的 3·5·7 行窗口 + 自带双语 + 点击定位）；纯音乐：5×5 律动网格 -->
      <LyricsStage v-if="lines.length" compact class="gp-l3" />
      <div v-else class="gp-grid gp-l3" aria-hidden="true">
        <div class="gp-grid-rotor">
          <!-- T28 需求①：格子内竖起真 3D 柱体（4 侧面 + 顶面盒体，随响度升降） -->
          <i v-for="(a, i) in gridAmp" :key="i" class="gp-cell" :class="`ring${ringOf(i)}`"
            :style="{ '--amp': a.toFixed(3) }">
            <b class="gp-bar"><i class="gp-f f1"></i><i class="gp-f f2"></i><i class="gp-f f3"></i><i class="gp-f f4"></i><i class="gp-f ft"></i></b>
          </i>
        </div>
      </div>
      <!-- 音频响应柱状：高度∝响度，即时上升、指数缓落 -->
      <div class="gp-bars gp-l3" aria-hidden="true">
        <i v-for="(a, i) in barAmp" :key="i" :style="{ transform: `scaleY(${Math.max(0.03, a).toFixed(3)})` }"></i>
      </div>
    </div>
  </div>

  <!-- 曲目清单为空或请求失败 -->
  <div v-else class="gp-empty">
    <Icon name="music" :size="16" />
    <span>{{ loaded ? '暂无曲目' : '加载中…' }}</span>
  </div>
  </template>
</template>

<style scoped>
.gp{display:flex;gap:12px;align-items:stretch;--gs:180px}
.gp.compact{--gs:116px;gap:10px}
/* 初始页 hero 精简模式：仅右侧面板（曲目名 + 歌词/5×5 + 柱状），无星系圆盘与控件行 */
.gp.hero{gap:0;--gs:0;width:100%}
.gp.hero .gp-side{flex:1;min-width:0}
/* 左列：星系圆盘 + 正下方两行六键（固定为圆盘直径宽，按钮均匀分布） */
.gp-disc{display:flex;flex-direction:column;align-items:center;gap:9px;width:var(--gs);flex:none;min-width:0}
.gp-six{display:flex;flex-direction:column;gap:5px;width:100%}
.gp-row{display:flex;align-items:center;justify-content:center;gap:6px}
.gp-row .gp-btn{width:30px;height:30px;border-radius:10px}
/* 播放/暂停主按钮：同尺寸但品牌填充，作为两行六键的视觉中心 */
.gp-six .gp-play{border-color:color-mix(in srgb,var(--brand) 34%,transparent);
  background:color-mix(in srgb,var(--brand) 12%,transparent);color:var(--brand)}
.gp-six .gp-play:hover{background:color-mix(in srgb,var(--brand) 22%,transparent)}
/* 激活态（单曲循环 / 音量展开）：仅换色，不改尺寸，避免行内跳动 */
.gp-btn.on{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 42%,transparent);
  background:color-mix(in srgb,var(--brand) 10%,transparent)}
/* 音量滑杆行：占用整列宽，点音量键才出现 */
.gp-vol-row{display:flex;align-items:center;gap:6px;padding:1px 1px 0}
.gp-vol{flex:1;min-width:0;height:14px;accent-color:var(--brand);cursor:pointer}
.gp-vol-v{flex:none;width:28px;text-align:right;font-size:10px;color:var(--ink-3);font-family:var(--mono)}

/* ---- 右侧面板 ---- */
.gp-side{flex:1;min-width:0;display:flex;flex-direction:column}
.gp-meta{display:flex;align-items:baseline;gap:6px}
.gp-name{flex:1;min-width:0;font-weight:700;font-size:12.5px;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.gp-idx{font-size:10px;color:var(--ink-3);font-family:var(--mono);flex:none}
/* 图层3：歌词 / 律动网格 / 响度柱状统一渲染在组件顶层（z-index:3，与顶栏玻璃层同语义） */
.gp-l3{position:relative;z-index:3}

/* ---- 歌词：改为复用 LyricsStage（见模板），此处保留 gp-l3 层级语义 ---- */

/* ---- 纯音乐 5×5 律动网格：伪 3D 地面 + 真 3D 立体柱（T28 需求①）----
   rotor preserve-3d；cell 保持平面底座并开放 preserve-3d，柱体盒在 rotor 3D 空间中竖起；
   注意：opacity<1 会强制 flatten 子级 3D，ring 明暗改用 --ring-a 颜色 alpha 表达 */
/* 第29轮需求①：显示面积扩展（72%→78%、92px→104px）+ 顶部余量加厚（padding-top 与
   rotor 下沉 4px→8px 双处同步），满振幅柱体不再顶出容器被裁 */
.gp-grid{flex:1;min-height:0;display:grid;place-items:center;perspective:380px;overflow:hidden;padding:5px 0 2px}
.gp-grid-rotor{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;width:min(78%,104px);aspect-ratio:1;
  --hd:5px; /* 柱体半厚：≈柱宽一半（正方形截面） */
  transform:translateY(8px) rotateX(56deg);transform-style:preserve-3d;animation:gp-spin 26s linear infinite}
/* 旋转带 8px 下沉（与静态 transform 同步），为竖起柱顶留投影余量（防 overflow 裁顶） */
@keyframes gp-spin{from{transform:translateY(8px) rotateX(56deg) rotateZ(0deg)}to{transform:translateY(8px) rotateX(56deg) rotateZ(360deg)}}
.gp-cell{position:relative;display:block;border-radius:3px;transform-style:preserve-3d;
  background:color-mix(in srgb, var(--brand) calc((30% + var(--amp, 0) * 32%) * var(--ring-a, 1)), transparent);
  box-shadow:0 0 calc(var(--amp, 0) * 8px) color-mix(in srgb, var(--brand) calc(var(--amp, 0) * 45% * var(--ring-a, 1)), transparent)}
.gp-cell.ring1{--ring-a:.95}
.gp-cell.ring2{--ring-a:.82}
/* 柱体容器：基准高 36px、scaleY(0.12~1) 随响度伸缩（GPU 合成）；rotateX(-90deg) 朝观察者竖起；
   preserve-3d 供内部 4 侧面 + 顶面拼合盒体 */
.gp-bar{position:absolute;left:15%;right:15%;bottom:100%;height:36px;
  transform:rotateX(-90deg) scaleY(calc(0.12 + var(--amp, 0) * 0.88));
  transform-origin:center bottom;transform-style:preserve-3d;will-change:transform;pointer-events:none}
/* 盒体面片：--face 模拟四面光照（正亮/侧中/背暗），顶面最亮；backface 隐藏省一半绘制 */
.gp-f{position:absolute;inset:0;border-radius:2px;--face:1;backface-visibility:hidden;
  background:linear-gradient(to top,
    color-mix(in srgb, var(--brand) calc((24% + var(--amp, 0) * 52%) * var(--face)), transparent),
    color-mix(in srgb, var(--brand-3, var(--brand)) calc((46% + var(--amp, 0) * 38%) * var(--face)), transparent))}
.gp-f.f1{transform:translateZ(var(--hd))}
.gp-f.f2{--face:.72;transform:rotateY(90deg) translateZ(var(--hd))}
.gp-f.f3{--face:.45;transform:rotateY(180deg) translateZ(var(--hd))}
.gp-f.f4{--face:.72;transform:rotateY(270deg) translateZ(var(--hd))}
/* 顶盖：水平盖片随柱高伸缩，高亮形成「顶面受光」 */
.gp-f.ft{--face:1.15;inset:auto 0 auto 0;top:0;height:calc(10px * (0.12 + var(--amp, 0) * 0.88));
  transform-origin:center top;transform:rotateX(90deg);border-radius:2px}

/* ---- 音频响应柱状：高度∝响度（scaleY 不触发重排），即时上升/缓落 ---- */
.gp-bars{display:flex;align-items:flex-end;gap:2px;height:16px;margin-top:2px;flex:none}
.gp-bars i{flex:1;min-width:2px;height:100%;border-radius:1px;transform-origin:bottom;will-change:transform;
  background:linear-gradient(to top, color-mix(in srgb, var(--brand) 26%, transparent), var(--brand))}

/* ---- 通用功能键：两行六键与音量滑杆共用 ---- */
.gp-btn{width:24px;height:24px;flex:none;display:grid;place-items:center;border-radius:8px;border:1px solid var(--line);
  background:transparent;color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.gp-btn:hover{color:var(--brand);border-color:color-mix(in srgb, var(--brand) 40%, transparent)}
.gp-pausebars{display:flex;gap:3px;align-items:center;justify-content:center}
.gp-pausebars i{display:block;width:3px;height:11px;border-radius:1.5px;background:currentColor}

/* ---- 空 / 加载态 ---- */
.gp-empty{flex:1;min-height:112px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;
  color:var(--ink-3);font-size:11px;border:1px dashed var(--line);border-radius:12px}

/* 紧凑模式（侧栏 widget）：缩小字号与留白 */
.gp.compact .gp-name{font-size:11.5px}
.gp.compact .gp-grid-rotor{width:min(78%,84px);gap:3px;--hd:4px}
.gp.compact .gp-bars{height:12px}
.gp.compact .gp-row .gp-btn{width:28px;height:28px;border-radius:9px}
</style>
