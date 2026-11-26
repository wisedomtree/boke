<script setup lang="ts">
// 统一弹窗·播放器面板（第 44 轮重设计 / 第 46 轮复刻参考项目）：
// 舞台（3D 声场地形 / 星河 / 回响 + 歌词）为整块背景，药丸控制栏浮在舞台内部底部——
// 与参考项目 Mineradio 的 #bottom-bar 一致：控制条不是独立的一行，而是压在可视化画面上的玻璃药丸。
// 数据接口：全部来自 player store（与 hero/侧栏 widget 共享同一播放实例，此处不持有音频状态）。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { usePlayerStore } from '@/stores/player'
import { useUiStore, type FxPrefs, type MusicVisualPref } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'
import LyricsStage from './LyricsStage.vue'
import AudioReverb from './AudioReverb.vue'
import TrackCover from './TrackCover.vue'
import { registerFx, unregisterFx } from '@/composables/fx/engine'
import { createStarRiver } from '@/composables/fx/starRiver'
import { createSonicStage } from '@/composables/fx/sonicStage'
import { bindStagePose, resetStagePose } from '@/composables/fx/stagePose'
import { setCoverPalette } from '@/composables/fx/coverPalette'
import { useLayerGlass } from '@/composables/useL2Glass'
import { useAuthStore } from '@/stores/auth'
import { musicAccountApi } from '@/api/musicAccount'
import type { AccountPlaylist } from '@/api/musicAccount'
import type { MusicSource } from '@/utils/musicSource'

const props = withDefaults(defineProps<{ fullscreen?: boolean }>(), { fullscreen: false })

const ps = usePlayerStore()
const ui = useUiStore()
const auth = useAuthStore()
const { tracks, cur, current, loaded, t, duration, playing, needClick, curErr, vol, mode } = storeToRefs(ps)

const queueOpen = ref(false)
const diyOpen = ref(false)
// 两个抽屉互斥：舞台宽度有限，同时开会把歌词挤没
function toggleQueue(): void { diyOpen.value = false; queueOpen.value = !queueOpen.value }
function toggleDiy(): void { queueOpen.value = false; diyOpen.value = !diyOpen.value }

// ---- 歌单切换（第49轮用户第6点）----
// 左侧队列抽屉原先只能看「当前队列」，作者无法就地换歌单；这里把「本地曲目 + 账号歌单」
// 做成一行可横滑的胶囊，点一下即 player.setSource 重载队列。
// 为什么只在作者可见：账号歌单接口整路由 require_author，访客拿不到列表，显示空壳反而像坏了。
// 为什么不在挂载时无条件请求：未登录/未绑定会白跑一次 409，只在作者打开队列时惰性加载。
const playlists = ref<AccountPlaylist[]>([])
const plBusy = ref(false)
const plLoadFailed = ref(false)
const plProvider = computed(() => (ps.source.kind === 'account' ? ps.source.provider : 'kugou'))
const srcLocal = computed(() => ps.source.kind === 'local')
const srcPlaylistId = computed(() => (ps.source.kind === 'account' ? ps.source.playlistId : ''))

async function loadPlaylists(): Promise<void> {
  if (!auth.isAuthor || plBusy.value) return
  plBusy.value = true
  plLoadFailed.value = false
  try {
    const r = await musicAccountApi.playlists(plProvider.value)
    playlists.value = r.playlists || []
  } catch {
    playlists.value = []
    plLoadFailed.value = true
  } finally {
    plBusy.value = false
  }
}

// 换队列：保持「原本正在播」的语义——切完自动续播，而不是停在一个新歌单的静止状态
async function switchSource(next: MusicSource): Promise<void> {
  if (ps.source.kind === next.kind
    && (next.kind === 'local' || (ps.source.kind === 'account' && ps.source.playlistId === next.playlistId))) return
  const wasPlaying = playing.value
  await ps.setSource(next)
  if (wasPlaying) ps.play()
}
function useLocalQueue(): void { void switchSource({ kind: 'local' }) }
function usePlaylistQueue(p: AccountPlaylist): void {
  void switchSource({ kind: 'account', provider: plProvider.value, playlistId: p.id, playlistName: p.name })
}
watch(queueOpen, (v) => { if (v) void loadPlaylists() })

// ---- 视觉舞台（第47轮：星河与地形并存，不再是三选一）----
// 图层顺序：星河（远景）→ 3D 地形（中景）→ 回响（前景）→ 歌词。
// 两个 WebGL 模块各用自己的宿主 div：一个画布无法同时容纳两套完全不同的相机/场景，
// 分画布叠层既省去合并 shader 的成本，也让「星河开关」可以独立于地形开关生效。
const stageRef = ref<HTMLElement | null>(null)
const barRef = ref<HTMLElement | null>(null)
const riverRef = ref<HTMLElement | null>(null)
const sonicRef = ref<HTMLElement | null>(null)
const visual = computed(() => ui.fx.musicVisual)
let riverMod: ReturnType<typeof createStarRiver> | null = null
let sonicMod: ReturnType<typeof createSonicStage> | null = null
let offPose: (() => void) | null = null

// 药丸玻璃（第47轮用户第8点）：复用项目统一的四图层玻璃管线（SVG 折射 / 模糊降级），
// 归属图层4——与全站浮层通透度、玻璃开关保持一致，不另设一套独立参数。
useLayerGlass(barRef, 'l4')

// 星河何时可见：显式开关，或用户选了「仅星河」（此时地形关闭但仍要星河）
function wantRiver(): boolean { return ui.fx.starRiver === 'on' || ui.fx.musicVisual === 'star' }
function wantSonic(): boolean { return ui.fx.musicVisual === 'sonic' }

// 模块实例卸载后 disposed=true 不可复用，切回时必须新建实例
async function syncVisual(): Promise<void> {
  await nextTick()
  if (riverMod && !wantRiver()) { unregisterFx('starRiver'); riverMod = null }
  if (sonicMod && !wantSonic()) { unregisterFx('sonicStage'); sonicMod = null }
  if (wantRiver() && !riverMod && riverRef.value) {
    riverMod = createStarRiver()
    registerFx(riverMod, riverRef.value)
  }
  if (wantSonic() && !sonicMod && sonicRef.value) {
    sonicMod = createSonicStage()
    registerFx(sonicMod, sonicRef.value)
  }
}
onMounted(async () => {
  ps.ensureTracks()
  await nextTick()
  // 视角交互绑在舞台外壳上：一次绑定，地形与星河共用同一份世界姿态
  if (stageRef.value) offPose = bindStagePose(stageRef.value)
  void syncVisual()
})
watch(() => [ui.fx.musicVisual, ui.fx.starRiver], () => { void syncVisual() })
onBeforeUnmount(() => {
  if (riverMod) unregisterFx('starRiver')
  if (sonicMod) unregisterFx('sonicStage')
  riverMod = null; sonicMod = null
  offPose?.(); offPose = null
  resetStagePose()
})

function fmt(s: number) {
  if (!Number.isFinite(s) || s <= 0) return '0:00'
  const m = Math.floor(s / 60)
  const ss = Math.floor(s % 60)
  return `${m}:${String(ss).padStart(2, '0')}`
}
// 进度条已播比例（用于轨道填充；原生 range 无法用 CSS 表达「已播段」）
const progPct = computed(() => (duration.value > 0 ? Math.min(100, Math.max(0, (t.value / duration.value) * 100)) : 0))

// ---- DIY 面板（第46轮）：把参考项目里最影响观感的参数直接放在播放器上 ----
// 与「博客配置 → 音乐组件 → 视觉特效」写同一份 ui.fx，两处永远同步。
const visualOpts: { k: MusicVisualPref; t: string }[] = [
  { k: 'sonic', t: '3D 地形' },
  { k: 'star', t: '仅星河' },
  { k: 'reverb', t: '回响' },
]
function setFxNum(key: keyof FxPrefs, v: string): void {
  const n = Number(v)
  if (Number.isFinite(n)) ui.setFx({ [key]: n } as Partial<FxPrefs>)
}
function setVisual(k: MusicVisualPref): void { ui.setFx({ musicVisual: k }) }

// ---- 舞台环境（第48轮用户第6点）----
// 墨黑环境：舞台底色压成纯黑，歌词/星河切到暗场配色（见 .mpl.is-ink 与 starRiver 的 isLightTheme）。
// 只影响舞台内部，不改变弹窗卡片与抽屉的纸面材质，避免整窗突然变黑。
const ink = computed(() => ui.fx.stageEnv === 'ink')

// 地形取色（第48轮用户第5点）：随当前曲目封面异步采样，写入 coverPalette；
// 采样成功前 sonicStage 继续使用品牌色，不会出现「地形先灰掉再变色」的抽搐。
watch(() => [current.value?.cover, ui.fx.coverColor] as const, ([cover, mode]) => {
  setCoverPalette(mode === 'on' ? cover : null)
}, { immediate: true })

// ---- 歌词调节对象（第48轮用户第7点）----
// 舞台（整块弹窗）与组件（侧栏小卡）尺寸差一个数量级，共用一份字号/位移必然有一边不合适；
// 这里用分段切换编辑目标，两套值各自持久化（lyricSize/lyricY vs lyricMiniSize/lyricMiniY）。
const lyricTarget = ref<'stage' | 'widget'>('stage')
const lyricSizeNow = computed(() => (lyricTarget.value === 'stage' ? ui.fx.lyricSize : ui.fx.lyricMiniSize))
const lyricYNow = computed(() => (lyricTarget.value === 'stage' ? ui.fx.lyricY : ui.fx.lyricMiniY))
const lyricYRange = computed(() => (lyricTarget.value === 'stage' ? 140 : 80))
function setLyricNum(kind: 'size' | 'y', raw: string): void {
  const n = Number(raw)
  if (!Number.isFinite(n)) return
  if (lyricTarget.value === 'stage') {
    ui.setFx(kind === 'size' ? { lyricSize: n } : { lyricY: n })
  } else {
    ui.setFx(kind === 'size' ? { lyricMiniSize: n } : { lyricMiniY: n })
  }
}
</script>

<template>
  <div class="mpl" :class="{ 'is-full': props.fullscreen, 'is-ink': ink }">
    <!-- 视觉舞台：星河铺底，地形叠其上，歌词居中，药丸浮在底部 -->
    <div ref="stageRef" class="mpl-stage">
      <div ref="riverRef" class="mpl-fx river" aria-hidden="true"></div>
      <div ref="sonicRef" class="mpl-fx sonic" aria-hidden="true"></div>
      <!-- 音域回响仅在选择该可视化时挂载：它本身是环形/柱状频谱，与地形叠在一起会糊 -->
      <AudioReverb v-if="visual === 'reverb'" />
      <div class="mpl-lyr"><LyricsStage /></div>

      <!-- 队列抽屉（左侧，参考项目形态）：带专辑封面；全屏/窗口宽度自适应 -->
      <Transition name="mpl-q">
        <div v-if="queueOpen" class="mpl-queue">
          <div class="mpl-qh">
            <span class="mpl-qt">当前队列</span>
            <span class="mpl-qc">{{ tracks.length }} 首</span>
            <button class="mpl-icobtn" type="button" title="收起队列" aria-label="收起队列"
              @click="queueOpen = false"><Icon name="close" :size="12" /></button>
          </div>
          <!-- 歌单切换（第49轮用户第6点）：本地曲目 + 账号歌单，点选即换队列 -->
          <div v-if="auth.isAuthor" class="mpl-pls">
            <button class="mpl-pl" type="button" :class="{ on: srcLocal }" @click="useLocalQueue">本地</button>
            <button v-for="p in playlists" :key="p.id" class="mpl-pl" type="button"
              :class="{ on: p.id === srcPlaylistId }" :title="`${p.name} · ${p.song_count} 首`"
              @click="usePlaylistQueue(p)">{{ p.name }}</button>
            <span v-if="plBusy" class="mpl-plhint">读取中…</span>
            <span v-else-if="plLoadFailed || !playlists.length" class="mpl-plhint">未绑定账号</span>
          </div>
          <div class="mpl-qlist">
            <button v-for="(tr, i) in tracks" :key="tr.id" type="button" class="mpl-row" :class="{ on: i === cur }"
              @click="ps.pick(i)">
              <TrackCover :name="tr.name" :artist="tr.artist" :cover="tr.cover" :size="30" />
              <span class="mpl-rn">
                <span class="mpl-rt">{{ tr.name }}</span>
                <span v-if="tr.artist" class="mpl-ra">{{ tr.artist }}</span>
              </span>
              <span v-if="i === cur && playing" class="mpl-eq" aria-hidden="true"><i></i><i></i><i></i></span>
            </button>
            <div v-if="tracks.length === 0" class="mpl-empty">{{ loaded ? '暂无曲目' : '加载中…' }}</div>
          </div>
        </div>
      </Transition>

      <!-- DIY 抽屉（右侧）：可视化与视角/歌词参数 -->
      <Transition name="mpl-q">
        <div v-if="diyOpen" class="mpl-diy">
          <div class="mpl-qh">
            <span class="mpl-qt">DIY 面板</span>
            <button class="mpl-icobtn" type="button" title="收起" aria-label="收起 DIY 面板"
              @click="diyOpen = false"><Icon name="close" :size="12" /></button>
          </div>
          <div class="mpl-diybody">
            <div class="diy-k">可视化</div>
            <div class="diy-seg">
              <button v-for="o in visualOpts" :key="o.k" type="button" :class="{ on: visual === o.k }"
                @click="setVisual(o.k)">{{ o.t }}</button>
            </div>

            <!-- 舞台环境（第48轮用户第6点 / 第49轮改默认）：默认墨黑——参考项目的舞台是纯黑空间，
                 星河与地形才有边界；想回到纸面观感可切「跟随主题」 -->
            <div class="diy-k">环境</div>
            <div class="diy-row"><span>舞台底色</span>
              <div class="diy-seg diy-seg-fill">
                <button type="button" :class="{ on: ui.fx.stageEnv === 'theme' }"
                  @click="ui.setFx({ stageEnv: 'theme' })">跟随主题</button>
                <button type="button" :class="{ on: ui.fx.stageEnv === 'ink' }"
                  @click="ui.setFx({ stageEnv: 'ink' })">墨黑</button>
              </div>
            </div>
            <div class="diy-row"><span title="开启后地形的冷/暖/点缀色取自当前专辑封面">地形取色</span>
              <button class="diy-sw" :class="{ on: ui.fx.coverColor === 'on' }" type="button"
                @click="ui.setFx({ coverColor: ui.fx.coverColor === 'on' ? 'off' : 'on' })">{{ ui.fx.coverColor === 'on' ? '封面' : '主题' }}</button>
            </div>

            <template v-if="visual === 'sonic'">
              <div class="diy-row"><span>视角倾斜</span><input type="range" min="0" max="100" :value="ui.fx.sonicTilt"
                @input="setFxNum('sonicTilt', ($event.target as HTMLInputElement).value)" /></div>
              <div class="diy-row"><span>视距</span><input type="range" min="60" max="160" step="1" :value="ui.fx.sonicDist"
                @input="setFxNum('sonicDist', ($event.target as HTMLInputElement).value)" /></div>
              <div class="diy-row"><span>地形密度</span><input type="range" min="0" max="2" step="0.05" :value="ui.fx.sonicDensity"
                @input="setFxNum('sonicDensity', ($event.target as HTMLInputElement).value)" /></div>
              <div class="diy-row"><span>振幅</span><input type="range" min="0" max="2" step="0.05" :value="ui.fx.sonicAmplitude"
                @input="setFxNum('sonicAmplitude', ($event.target as HTMLInputElement).value)" /></div>
              <div class="diy-row"><span>自转</span><input type="range" min="0" max="2" step="0.05" :value="ui.fx.sonicRotate"
                @input="setFxNum('sonicRotate', ($event.target as HTMLInputElement).value)" /></div>
              <div class="diy-row"><span>辉光</span><input type="range" min="0" max="2" step="0.05" :value="ui.fx.sonicGlow"
                @input="setFxNum('sonicGlow', ($event.target as HTMLInputElement).value)" /></div>
            </template>

            <!-- 星河与地形并存（第47轮）：开关与密度常驻，不随可视化类型隐藏 -->
            <div class="diy-k">星河</div>
            <div class="diy-row"><span>星河</span>
              <button class="diy-sw" :class="{ on: ui.fx.starRiver === 'on' }" type="button"
                @click="ui.setFx({ starRiver: ui.fx.starRiver === 'on' ? 'off' : 'on' })">{{ ui.fx.starRiver === 'on' ? '开' : '关' }}</button>
            </div>
            <div class="diy-row"><span>星河密度</span><input type="range" min="0.4" max="1.6" step="0.05" :value="ui.fx.starDensity"
              @input="setFxNum('starDensity', ($event.target as HTMLInputElement).value)" /></div>

            <div class="diy-k">歌词</div>
            <div class="diy-row"><span title="已唱部分按进度填充品牌色">卡拉OK</span>
              <button class="diy-sw" :class="{ on: ui.fx.lyricKaraoke }" type="button"
                @click="ui.setFx({ lyricKaraoke: !ui.fx.lyricKaraoke })">{{ ui.fx.lyricKaraoke ? '开' : '关' }}</button>
            </div>
            <div class="diy-row"><span>可见行数</span>
              <div class="diy-seg diy-seg-sm">
                <button v-for="n in [3, 5, 7]" :key="n" type="button" :class="{ on: ui.fx.lyricRows === n }"
                  @click="ui.setFx({ lyricRows: n })">{{ n }}</button>
              </div>
            </div>
            <!-- 字号与位置（第47轮）：歌词随窗口比例差异很大，固定字号在小弹窗里会挤、大弹窗里会显小。
                 第48轮拆分「舞台 / 组件」两套值：侧栏小卡与整块舞台的合适字号差一个数量级。 -->
            <div class="diy-row"><span>调节对象</span>
              <div class="diy-seg diy-seg-fill">
                <button type="button" :class="{ on: lyricTarget === 'stage' }" @click="lyricTarget = 'stage'">舞台</button>
                <button type="button" :class="{ on: lyricTarget === 'widget' }" @click="lyricTarget = 'widget'">组件</button>
              </div>
            </div>
            <div class="diy-row"><span>字号</span><input type="range" min="0.7" max="1.8" step="0.02" :value="lyricSizeNow"
              @input="setLyricNum('size', ($event.target as HTMLInputElement).value)" /></div>
            <div class="diy-row"><span>上下位置</span>
              <input type="range" :min="-lyricYRange" :max="lyricYRange" step="1" :value="lyricYNow"
                @input="setLyricNum('y', ($event.target as HTMLInputElement).value)" /></div>
            <div class="diy-row"><span>发光强度</span><input type="range" min="0" max="2" step="0.05" :value="ui.fx.lyricGlow"
              @input="setFxNum('lyricGlow', ($event.target as HTMLInputElement).value)" /></div>
          </div>
        </div>
      </Transition>

      <!-- 状态提示：舞台底部、药丸上方 -->
      <div v-if="curErr || needClick" class="mpl-err">
        {{ curErr || '浏览器已拦截自动播放，点击播放键即可开始' }}
      </div>

      <!-- 药丸控制栏：浮在舞台内部底部（不是独立一行） -->
      <div ref="barRef" class="mpl-bar">
        <div class="mpl-prog">
          <span class="mpl-time">{{ fmt(t) }}</span>
          <input class="mpl-range" type="range" min="0" :max="duration || 0" step="0.1" :value="t"
            :style="{ '--p': progPct.toFixed(2) + '%' }"
            :disabled="!duration" title="播放进度" aria-label="播放进度"
            @input="ps.seek(Number(($event.target as HTMLInputElement).value))" />
          <span class="mpl-time mpl-time-r">{{ fmt(duration) }}</span>
        </div>

        <div class="mpl-row2">
          <div class="mpl-track">
            <div class="mpl-coverw" :class="{ pulse: playing }">
              <TrackCover :name="current?.name || '♪'" :artist="current?.artist" :cover="current?.cover" :size="40" />
            </div>
            <div class="mpl-meta">
              <div class="mpl-name" :title="current?.name">{{ current?.name || (loaded ? '暂无曲目' : '加载中…') }}</div>
              <div class="mpl-artist" :title="current?.artist || ''">{{ current?.artist || '星系电台 · 自由频率' }}</div>
            </div>
          </div>

          <div class="mpl-transport">
            <button class="mpl-btn" type="button" :title="mode === 'single' ? '单曲循环' : '列表循环'"
              @click="ps.toggleMode()">
              <Icon :name="mode === 'single' ? 'repeat-one' : 'repeat'" :size="15" />
            </button>
            <button class="mpl-btn" type="button" title="上一曲" @click="ps.step(-1)"><Icon name="arrow-back" :size="15" /></button>
            <button class="mpl-btn mpl-play" type="button" :title="playing ? '暂停' : '播放'" @click="ps.togglePlay()">
              <Icon v-if="!playing" name="play" :size="16" />
              <span v-else class="mpl-pause" aria-hidden="true"><i></i><i></i></span>
            </button>
            <button class="mpl-btn" type="button" title="下一曲" @click="ps.step(1)"><Icon name="arrow-r" :size="15" /></button>
            <button class="mpl-btn" type="button" :class="{ on: queueOpen }" :title="queueOpen ? '收起队列' : '当前队列'"
              @click="toggleQueue"><Icon name="list" :size="15" /></button>
          </div>

          <div class="mpl-side">
            <button class="mpl-btn" type="button" :class="{ on: diyOpen }" title="DIY 调节" aria-label="DIY 调节"
              @click="toggleDiy"><Icon name="gear" :size="15" /></button>
            <div class="mpl-vol">
              <input v-model.number="vol" class="mpl-range mpl-vrange" type="range" min="0" max="100"
                :style="{ '--p': vol + '%' }" title="音量" aria-label="音量" />
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 舞台即容器（药丸与抽屉都在它内部）
   无边（用户第5点）：舞台圆角必须与外层弹窗一致（20px），否则四角会露出一圈弹窗底色，
   看起来就像「有一圈边界」；全屏时两者都归零。 */
/* 舞台内禁止框选：拖拽转视角时若把曲名/歌词刷成选区，画面会立刻「花掉」（第49轮用户第3点） */
.mpl{height:100%;--bar-h:92px;user-select:none;-webkit-user-select:none}
.mpl-stage{position:relative;height:100%;min-height:260px;border-radius:20px;overflow:hidden;
  background:radial-gradient(130% 90% at 50% 4%, color-mix(in srgb,var(--brand) 13%,transparent), transparent 72%)}
.mpl.is-full .mpl-stage{border-radius:0}
/* 墨黑环境（第48轮用户第6点）：舞台底色压成近黑，只留一点品牌色顶部微光；
   为什么只改舞台：弹窗外壳与抽屉仍是纸面材质，局部变黑才能把视线收进可视化，而不是整窗失灵。
   同时把 ink 令牌在舞台内部翻转成浅色，歌词/控制条在黑底上才读得清。 */
.mpl.is-ink .mpl-stage{background:
  radial-gradient(130% 86% at 50% 0%, rgba(94,92,230,.10), transparent 66%),
  radial-gradient(86% 70% at 50% 108%, rgba(43,209,184,.06), transparent 72%),
  #04050A}
.mpl.is-ink .mpl-lyr{--ink:#EBEDF5;--ink-2:#A9ACC6;--ink-3:#7A7C98;--ink-4:#53566e}
/* 墨黑时抽屉也转暗玻璃：只把舞台变黑、抽屉仍是白纸的话，开面板的瞬间沉浸感立刻被打破 */
.mpl.is-ink .mpl-queue,.mpl.is-ink .mpl-diy{--ink:#EBEDF5;--ink-2:#C9CCDE;--ink-3:#8E93AC;
  background:rgba(14,16,24,calc(.82 * var(--l4-a,1)));border-color:rgba(255,255,255,.12);
  box-shadow:0 14px 34px -18px rgba(0,0,0,.7)}
/* 药丸可读性（第49轮用户第1点）：黑底上「深玻璃 + 亮文字」才读得清。
   旧值 .55 alpha + --ink-3 灰（#8E93AC）在纯黑舞台上对比度不足，曲名/时间几乎看不见；
   这里加深底色、整体抬亮三级文字令牌，并给按钮换浅色（hover 仍走品牌色）。 */
.mpl.is-ink .mpl-bar{--ink:#F5F7FD;--ink-2:#D9DDEC;--ink-3:#AEB4C9;
  background:rgba(6,8,14,calc(.74 * var(--l4-a,1)));border-radius:50px;
  backdrop-filter:blur(16px) saturate(1.15) brightness(.9);-webkit-backdrop-filter:blur(16px) saturate(1.15) brightness(.9);
  box-shadow:
    inset 0 0 0 1px rgba(255,255,255,calc(.12 * var(--l4-a,1))),
    inset 0 1px 0 rgba(255,255,255,calc(.18 * var(--l4-a,1))),
    0 10px 28px rgba(0,0,0,.5)}
.mpl.is-ink .mpl-bar .mpl-name{color:#FFFFFF}
.mpl.is-ink .mpl-bar .mpl-artist{color:#B9BFD4}
.mpl.is-ink .mpl-bar .mpl-time{color:#C7CDE0}
.mpl.is-ink .mpl-bar .mpl-btn{color:#D9DDEC}
.mpl.is-ink .mpl-bar .mpl-btn:hover{color:#fff;background:color-mix(in srgb,var(--brand) 26%,transparent)}
.mpl.is-ink .mpl-err{--ink:#EBEDF5;--ink-2:#C9CCDE;background:rgba(255,255,255,.08)}
/* 可视化分层（第47轮）：星河为远景、地形为中景、回响为前景，三者可叠加 */
.mpl-fx{position:absolute;inset:0;pointer-events:none}
.mpl-fx.river{z-index:0}
.mpl-fx.sonic{z-index:1}
.mpl-stage :deep(.arv){position:relative;z-index:2}
/* 歌词让出药丸区，避免与控制栏叠字（歌词层在可视化之上，抽屉/药丸之下） */
.mpl-lyr{position:absolute;left:0;right:0;top:0;bottom:calc(var(--bar-h) + 20px);z-index:3;display:flex;padding:16px 14px 0}

/* 抽屉共用外观：图层4 玻璃；左右两侧各一。宽度按弹窗宽度（容器查询 cqi）自适应 */
.mpl-queue,.mpl-diy{position:absolute;z-index:4;bottom:calc(var(--bar-h) + 22px);display:flex;flex-direction:column;
  border-radius:14px;background:color-mix(in srgb,var(--glass-bg) calc(var(--l4-a,1) * 82%),transparent);
  backdrop-filter:blur(14px) saturate(1.6) brightness(1.05);-webkit-backdrop-filter:blur(14px) saturate(1.6) brightness(1.05);
  border:1px solid var(--glass-edge);box-shadow:0 14px 34px -18px rgba(20,20,40,.5)}
.mpl-queue{top:12px;left:12px;width:clamp(190px,42cqi,320px)}
/* DIY 面板参数行较密，宽度给得比队列稍宽；行高/字号都随弹窗宽度（cqi）缩放。
   第48轮用户第4点：窗口右上角有 3 个操作按钮（top 10、高 28、right 10~78），
   抽屉不能再从 top 12 起，否则按钮压在自己头上——下移到 44px 正好让出按钮高度。
   top 只对 DIY 生效：队列在左侧，与右上按钮无冲突。 */
.mpl-diy{top:44px;right:12px;width:clamp(210px,46cqi,340px)}
.mpl-qh{flex:none;display:flex;align-items:center;gap:8px;padding:10px 12px 6px}
/* 歌单切换胶囊（第49轮用户第6点）：一行横滑；选中项用品牌渐变，其余保持低调玻璃 */
.mpl-pls{flex:none;display:flex;align-items:center;gap:5px;padding:0 10px 8px;overflow-x:auto;scrollbar-width:none}
.mpl-pls::-webkit-scrollbar{display:none}
.mpl-pl{flex:none;max-width:124px;border:1px solid var(--line);background:transparent;border-radius:99px;
  padding:3px 9px;font-size:10.5px;font-weight:700;color:var(--ink-3);cursor:pointer;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;transition:all var(--dur-fast)}
.mpl-pl:hover{color:var(--ink);border-color:color-mix(in srgb,var(--brand) 40%,transparent)}
.mpl-pl.on{color:#fff;border-color:transparent;background:linear-gradient(135deg,var(--brand),var(--brand-3,var(--brand)))}
.mpl-plhint{flex:none;font-size:10px;color:var(--ink-3);padding:0 2px;white-space:nowrap}
.mpl.is-ink .mpl-pl{border-color:rgba(255,255,255,.16)}
.mpl.is-ink .mpl-pl.on{border-color:transparent}
.mpl-qt{font-size:12px;font-weight:800;color:var(--ink)}
.mpl-qc{font-size:10px;font-weight:700;padding:1px 7px;border-radius:99px;color:var(--brand);
  background:color-mix(in srgb,var(--brand) 12%,transparent)}
.mpl-icobtn{margin-left:auto;width:22px;height:22px;display:grid;place-items:center;border:none;border-radius:7px;cursor:pointer;
  background:color-mix(in srgb,var(--ink) 8%,transparent);color:var(--ink-3);transition:background var(--dur-fast),color var(--dur-fast)}
.mpl-icobtn:hover{background:color-mix(in srgb,var(--ink) 15%,transparent);color:var(--ink)}
.mpl-qlist{flex:1;min-height:0;overflow-y:auto;padding:2px 8px 10px;scrollbar-width:thin}

.mpl-row{display:flex;align-items:center;gap:9px;width:100%;text-align:left;border:none;background:transparent;
  cursor:pointer;padding:7px 8px;border-radius:9px;transition:background var(--dur-fast)}
.mpl-row:hover{background:color-mix(in srgb,var(--ink) 6%,transparent)}
.mpl-row.on{background:color-mix(in srgb,var(--brand) 10%,transparent)}
.mpl-rn{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.mpl-rt,.mpl-ra{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mpl-rt{font-size:12px;font-weight:600;color:var(--ink-2)}
.mpl-row.on .mpl-rt{color:var(--brand)}
.mpl-ra{font-size:10px;color:var(--ink-3)}
.mpl-eq{display:flex;align-items:flex-end;gap:2px;height:12px;flex:none}
.mpl-eq i{width:3px;border-radius:1px;background:var(--brand);animation:mpl-eq .9s ease-in-out infinite}
.mpl-eq i:nth-child(2){animation-delay:.25s}
.mpl-eq i:nth-child(3){animation-delay:.5s}
@keyframes mpl-eq{0%,100%{height:4px}50%{height:12px}}
.mpl-empty{font-size:11px;color:var(--ink-3);padding:10px 4px}

/* DIY 面板 */
.mpl-diybody{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:2px 12px 14px}
.diy-k{font-size:clamp(9.5px,1.7cqi,10.5px);font-weight:800;letter-spacing:.06em;color:var(--ink-3);margin:9px 0 4px}
.diy-seg{display:flex;gap:4px}
.diy-seg button{flex:1;border:1px solid var(--line);background:transparent;border-radius:8px;padding:5px 0;
  font-size:clamp(10px,1.9cqi,11px);color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.diy-seg button.on{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 38%,transparent);
  background:color-mix(in srgb,var(--brand) 10%,transparent)}
.diy-seg-sm{flex:0 0 clamp(84px,22cqi,110px);margin-left:auto}
/* 需要占满剩余宽度的分段（环境/歌词调节对象）：两三个中文选项在窄窗里也能排在一行 */
.diy-seg-fill{flex:1;min-width:0;margin-left:auto}
/* 行高与字号随弹窗宽度缩放：窄窗不挤成一条线，宽窗也不至于过密 */
.diy-row{display:flex;align-items:center;gap:clamp(6px,1.4cqi,9px);padding:3px 0;
  font-size:clamp(10px,1.9cqi,11.5px);line-height:1.4;color:var(--ink-2)}
.diy-row>span:first-child{flex:none;width:clamp(56px,13.5cqi,68px);color:var(--ink-3);white-space:nowrap}
.diy-row>input[type=range]{flex:1;min-width:0;height:14px;accent-color:var(--brand);cursor:pointer}
.diy-sw{flex:none;margin-left:auto;width:42px;border:1px solid var(--line);background:transparent;border-radius:8px;
  padding:4px 0;font-size:11px;color:var(--ink-3);cursor:pointer}
.diy-sw.on{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 38%,transparent);
  background:color-mix(in srgb,var(--brand) 10%,transparent)}

/* 状态提示：药丸上方居中 */
.mpl-err{position:absolute;z-index:5;left:14px;right:14px;bottom:calc(var(--bar-h) + 16px);text-align:center;
  font-size:11px;line-height:1.5;color:var(--ink-2);padding:5px 12px;border-radius:9px;
  background:color-mix(in srgb,var(--glass-bg) calc(var(--l4-a,1) * 78%),transparent);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}

/* ---- 药丸控制栏（第47轮：逐项对齐参考项目 #bottom-bar）----
   参考实现的面：rgba(0,0,0,.10) —— 极低 alpha 才是「透」的关键，靠背景模糊+内缘高光塑形，
   而不是靠一层不透明底色。这里把 alpha 乘 --l4-a，让「图层4 通透度」滑杆依然有效。
   无边：border:0；高光全部由 inset box-shadow 提供（三层内缘细高光，越近越亮）。
   玻璃开关打开时 useLayerGlass 会接管 backdrop-filter（SVG 折射），并在此基座上叠加内高光。 */
.mpl-bar{position:absolute;left:50%;bottom:12px;transform:translateX(-50%);z-index:6;
  width:min(760px,calc(100% - 24px));display:flex;flex-direction:column;gap:7px;border-radius:50px;
  padding:9px clamp(14px,2.6cqi,20px) 12px;border:0;
  background:rgba(0,0,0,calc(.10 * var(--l4-a,1)));
  backdrop-filter:blur(12px) saturate(1.8) brightness(1.16);-webkit-backdrop-filter:blur(12px) saturate(1.8) brightness(1.16);
  box-shadow:
    inset 0 0 2px 1px rgba(255,255,255,calc(.35 * var(--l4-a,1))),
    inset 0 0 10px 4px rgba(255,255,255,calc(.15 * var(--l4-a,1))),
    0 4px 16px rgba(17,17,26,.05),
    0 8px 24px rgba(17,17,26,.06),
    0 16px 56px rgba(17,17,26,.10)}
.mpl.is-full .mpl-bar{width:min(1040px,calc(100% - 40px))}

.mpl-prog{display:flex;align-items:center;gap:10px;width:calc(100% - clamp(16px,5%,56px));margin:1px auto 0}
.mpl-time{font-size:10px;color:var(--ink-3);font-family:var(--mono);flex:none;min-width:30px}
.mpl-time-r{text-align:right}

/* 原生 range 自绘：细轨 + 已播填充 + 小圆点（参考项目的药丸进度条语言） */
.mpl-range{-webkit-appearance:none;appearance:none;flex:1;min-width:0;height:14px;background:transparent;cursor:pointer}
.mpl-range::-webkit-slider-runnable-track{height:3px;border-radius:2px;
  background:linear-gradient(90deg,var(--brand) 0 var(--p,0%),color-mix(in srgb,var(--ink) 16%,transparent) var(--p,0%))}
.mpl-range::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;width:10px;height:10px;margin-top:-3.5px;border:none;
  border-radius:50%;background:var(--brand);box-shadow:0 0 0 4px color-mix(in srgb,var(--brand) 16%,transparent)}
.mpl-range::-moz-range-track{height:3px;border-radius:2px;background:color-mix(in srgb,var(--ink) 16%,transparent)}
.mpl-range::-moz-range-progress{height:3px;border-radius:2px;background:var(--brand)}
.mpl-range::-moz-range-thumb{width:10px;height:10px;border:none;border-radius:50%;background:var(--brand)}
.mpl-range:disabled{opacity:.4;cursor:default}

.mpl-row2{display:flex;align-items:center;gap:14px}
.mpl-track{flex:1 1 0;min-width:0;display:flex;align-items:center;gap:10px}
/* 封面：外圈呼吸环（播放时），内为真实封面/生成封面 */
.mpl-coverw{flex:none;width:44px;height:44px;display:grid;place-items:center;border-radius:13px;position:relative}
.mpl-coverw.pulse::after{content:'';position:absolute;inset:-3px;border-radius:16px;border:1px solid color-mix(in srgb,var(--brand) 34%,transparent);
  animation:mpl-ring 2.4s var(--ease-soft) infinite}
@keyframes mpl-ring{0%{opacity:.75;transform:scale(.97)}70%{opacity:0;transform:scale(1.06)}100%{opacity:0}}
.mpl-meta{min-width:0;display:flex;flex-direction:column;gap:2px}
.mpl-name{font-size:13px;font-weight:800;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mpl-artist{font-size:11px;color:var(--ink-3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

.mpl-transport{flex:none;display:flex;align-items:center;gap:6px}
.mpl-btn{width:32px;height:32px;flex:none;display:grid;place-items:center;border-radius:10px;border:1px solid transparent;
  background:transparent;color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.mpl-btn:hover{color:var(--brand);background:color-mix(in srgb,var(--brand) 9%,transparent)}
.mpl-btn.on{color:var(--brand);background:color-mix(in srgb,var(--brand) 12%,transparent)}
.mpl-play{width:40px;height:40px;border-radius:50%;color:#fff;
  background:linear-gradient(135deg,var(--brand),var(--brand-3,var(--brand)));
  box-shadow:0 8px 18px -8px color-mix(in srgb,var(--brand) 65%,transparent)}
.mpl-play:hover{color:#fff;background:linear-gradient(135deg,var(--brand),var(--brand-3,var(--brand)));transform:scale(1.05)}
.mpl-pause{display:flex;gap:3px;align-items:center;justify-content:center}
.mpl-pause i{display:block;width:3.5px;height:13px;border-radius:2px;background:currentColor}

.mpl-side{flex:none;display:flex;align-items:center;gap:8px}
.mpl-vol{display:flex;align-items:center;min-width:0}
.mpl-vrange{flex:none;width:clamp(52px,7cqi,92px)}

/* 抽屉进出场 */
.mpl-q-enter-active,.mpl-q-leave-active{transition:transform var(--dur-mid) var(--ease-out),opacity var(--dur-mid) var(--ease-out)}
.mpl-q-enter-from,.mpl-q-leave-to{opacity:0;transform:translateY(10px)}

/* ---- 内容适配窗口大小（用户第4点）：按弹窗宽度（.wstage-card 是容器 wstage）缩放 ---- */
/* 窄窗：音量收起、抽屉变整宽、药丸控件收紧，避免轨道/按钮被挤出 */
@container wstage (max-width: 560px){
  .mpl-vol{display:none}
  /* 窄窗抽屉变成整宽：左右都贴边，右侧已无「左侧空白」，两个抽屉都要让出右上 3 个按钮 */
  .mpl-queue,.mpl-diy{top:44px;left:8px;right:8px;width:auto}
  .mpl-row2{gap:8px}
  .mpl-bar{padding:8px 12px 10px;border-radius:36px}
  .mpl-coverw{width:36px;height:36px}
  .mpl-name{font-size:12px}
  .mpl-btn{width:28px;height:28px}
  .mpl-play{width:36px;height:36px}
  .mpl-transport{gap:3px}
  .mpl-time{min-width:26px}
}
/* 宽窗：药丸变长，歌词区留出更多呼吸 */
@container wstage (min-width: 900px){
  .mpl-bar{width:min(880px,calc(100% - 40px))}
  .mpl-prog{width:calc(100% - clamp(24px,4cqi,72px))}
}
</style>
