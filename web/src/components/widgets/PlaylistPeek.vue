<script setup lang="ts">
// 左侧歌单浮层（第 41 轮 / 第61轮改造）：光标靠近左缘即滑出，不再要求「正在播放」。
// 第61轮用户第6点：顶部可切换歌单（本地 / 账号歌单），底部补一组播放控制，
// 让浮层从「只读队列」变成不离开页面的简易播放面板。
import { computed, onMounted, ref, watch } from 'vue'
import { usePlayerStore } from '@/stores/player'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useEdgePeek } from '@/composables/useEdgePeek'
import { fxLevel } from '@/composables/fx/quality'
import { musicAccountApi } from '@/api/musicAccount'
import type { AccountPlaylist } from '@/api/musicAccount'
import type { MusicSource } from '@/utils/musicSource'
import TrackCover from './TrackCover.vue'
import Icon from '@/components/Ui/Icon'

const player = usePlayerStore()
const ui = useUiStore()
const auth = useAuthStore()

// 组件弹窗打开时，弹窗遮罩（z96 + backdrop-filter）会盖住本浮层并把它虚化。
// 队列是「浏览/点选」用途，应始终清晰可见 → 此时抬到 z100（不参与遮罩的模糊与点击拦截）。
const lifted = computed(() => ui.widgetPopup !== '')

// 阈值/延迟全部走 ui.fx（设置页可调）。第61轮起不再绑定播放态：没在播放也能拉出队列选歌。
const { open } = useEdgePeek({
  enabled: () => true,
  enter: () => ui.fx.peekEnter,
  leave: () => ui.fx.peekLeave,
  delay: () => ui.fx.peekDelay,
})

// low 档退回实底：大面板的 backdrop-filter 代价 ≈ 面积 × 卷积半径，低端机最忌
const glassOn = computed(() => fxLevel.value !== 'low')

// ---- 歌单切换（与播放器面板同一能力，浮层内做紧凑版）----
const playlists = ref<AccountPlaylist[]>([])
const plBusy = ref(false)
const plLoaded = ref(false)
const plProvider = computed(() => (player.source.kind === 'account' ? player.source.provider : 'kugou'))
const srcLocal = computed(() => player.source.kind === 'local')
const srcPlaylistId = computed(() => (player.source.kind === 'account' ? player.source.playlistId : ''))

async function loadPlaylists() {
  if (!auth.isAuthor || plBusy.value || plLoaded.value) return
  plBusy.value = true
  try {
    const r = await musicAccountApi.playlists(plProvider.value)
    playlists.value = r.playlists || []
    plLoaded.value = true
  } catch {
    playlists.value = []
  } finally {
    plBusy.value = false
  }
}
// 打开即尝试拉取一次；未登录 / 未绑定时接口会失败，静默保持只有「本地」一项
watch(open, (v) => { if (v) void loadPlaylists() })
onMounted(() => { if (open.value) void loadPlaylists() })

// 换队列保持「原本是否在播」：切完续播，避免停在静止状态
async function switchSource(next: MusicSource) {
  const same = player.source.kind === next.kind
    && (next.kind === 'local' || (player.source.kind === 'account' && player.source.playlistId === next.playlistId))
  if (same) return
  const wasPlaying = player.playing
  await player.setSource(next)
  if (wasPlaying) player.play()
}
function useLocal() { void switchSource({ kind: 'local' }) }
function usePlaylist(p: AccountPlaylist) {
  void switchSource({ kind: 'account', provider: plProvider.value, playlistId: p.id, playlistName: p.name })
}

function setVol(e: Event) {
  player.vol = Number((e.target as HTMLInputElement).value)
}
// 浮层里只做轻量控制；要封面/进度/歌词时切到完整播放器面板。
// 先收起浮层再开面板：否则 lifted 会把浮层抬到面板之上，挡住刚打开的面板。
function openPlayer() {
  open.value = false
  ui.openWidgetPopup('music')
}
</script>

<template>
  <Transition name="pk">
    <aside v-if="open" class="pk" :class="{ 'pk-solid': !glassOn, 'pk-lift': lifted }">
      <!-- 歌单切换直接放在顶部：不再用标题行占高度，也避免长标题把胶囊挤出行外 -->
      <div class="pk-pls">
        <button class="pk-pl" type="button" :class="{ on: srcLocal }" @click="useLocal">本地</button>
        <button v-for="p in playlists" :key="p.id" class="pk-pl" type="button"
          :class="{ on: p.id === srcPlaylistId }" :title="`${p.name} · ${p.song_count} 首`"
          @click="usePlaylist(p)">{{ p.name }}</button>
        <span v-if="plBusy" class="pk-plhint">加载中…</span>
      </div>

      <div class="pk-list">
        <button v-for="(t, i) in player.tracks" :key="t.id" class="pk-item"
          :class="{ active: i === player.cur }" :title="t.name" @click="player.pick(i)">
          <TrackCover :name="t.name" :artist="t.artist" :cover="t.cover" :size="30" />
          <span class="pk-idx">{{ String(i + 1).padStart(2, '0') }}</span>
          <span class="pk-meta">
            <span class="pk-name">{{ t.name }}</span>
            <span v-if="t.artist" class="pk-artist">{{ t.artist }}</span>
          </span>
          <span v-if="i === player.cur && player.playing" class="pk-wave"><i /><i /><i /></span>
        </button>
        <p v-if="!player.tracks.length" class="pk-empty">暂无曲目</p>
      </div>

      <!-- 底部控制：不离开当前页面即可切曲 / 暂停 / 调音量 -->
      <div class="pk-ctrl">
        <button class="pk-btn" type="button" :title="player.mode === 'single' ? '单曲循环' : '列表循环'"
          :class="{ on: player.mode === 'single' }" @click="player.toggleMode()">
          <Icon :name="player.mode === 'single' ? 'repeat-one' : 'repeat'" :size="13" />
        </button>
        <button class="pk-btn" type="button" title="上一曲" @click="player.step(-1)">
          <Icon name="arrow-back" :size="14" />
        </button>
        <button class="pk-btn pk-play" type="button" :title="player.playing ? '暂停' : '播放'"
          @click="player.togglePlay()">
          <Icon v-if="!player.playing" name="play" :size="15" />
          <span v-else class="pk-pause" aria-hidden="true"><i /><i /></span>
        </button>
        <button class="pk-btn" type="button" title="下一曲" @click="player.step(1)">
          <Icon name="arrow-r" :size="14" />
        </button>
        <button class="pk-btn" type="button" title="打开播放器" @click="openPlayer">
          <Icon name="expand" :size="13" />
        </button>
        <span class="pk-vol">
          <Icon name="volume" :size="12" />
          <input type="range" min="0" max="100" :value="player.vol" title="音量" aria-label="音量" @input="setVol" />
        </span>
      </div>
    </aside>
  </Transition>
</template>

<style scoped>
/* 图层4 浮层：与左缘留出呼吸距离，完整圆角；
   z-index 低于组件弹窗(z96)：队列是浏览层浮层，不得盖住组件弹窗 */
.pk{position:fixed;left:14px;top:50%;z-index:94;width:318px;max-height:min(76vh,680px);
  display:flex;flex-direction:column;padding:10px 8px 9px 12px;border-radius:var(--r);
  border:1px solid var(--glass-edge);background:color-mix(in srgb,var(--glass-bg) calc(var(--l4-a,1) * 100%),transparent);
  backdrop-filter:blur(40px) saturate(1.4);-webkit-backdrop-filter:blur(40px) saturate(1.4);
  box-shadow:var(--sh-card);transform:translateY(-50%)}
/* low 档实底：写死不改动 backdrop-filter，避免低端机每帧大范围卷积 */
.pk-solid{background:var(--paper);backdrop-filter:none;-webkit-backdrop-filter:none}
/* 弹窗打开时抬到遮罩之上：歌单保持清晰、可点，不被弹窗的 backdrop-filter 虚化 */
.pk-lift{z-index:100}

/* 歌单胶囊：顶部第一行，横滑、不换行；选中实心 */
.pk-pls{display:flex;align-items:center;gap:5px;padding:0 8px 8px 0;overflow-x:auto;scrollbar-width:none;flex-shrink:0}
.pk-pls::-webkit-scrollbar{display:none}
.pk-pl{flex-shrink:0;padding:3px 9px;border-radius:999px;border:1px solid var(--line);
  background:var(--surface-3);color:var(--ink-2);font-size:11px;font-weight:600;cursor:pointer;
  max-width:150px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;transition:all var(--dur-fast)}
.pk-pl:hover{color:var(--brand);border-color:color-mix(in srgb,var(--brand) 45%,transparent)}
.pk-pl.on{background:var(--brand);border-color:var(--brand);color:#fff}
.pk-plhint{font-size:10.5px;color:var(--ink-3);flex-shrink:0}

.pk-list{display:flex;flex-direction:column;gap:2px;overflow-y:auto;overscroll-behavior:contain;
  scrollbar-width:thin;padding-right:4px;min-height:0}
.pk-item{display:flex;align-items:center;gap:10px;width:100%;padding:8px;border-radius:var(--r-sm);
  border:none;background:none;text-align:left;cursor:pointer;transition:background var(--dur-fast)}
.pk-item:hover{background:color-mix(in srgb,var(--ink) 6%,transparent)}
.pk-item.active{background:color-mix(in srgb,var(--brand) 12%,transparent)}
.pk-idx{flex-shrink:0;width:18px;font-size:11px;font-weight:700;color:var(--ink-4);font-variant-numeric:tabular-nums}
.pk-item.active .pk-idx{color:var(--brand)}
.pk-meta{display:flex;flex-direction:column;gap:1px;min-width:0;flex:1}
.pk-name{font-size:12.5px;font-weight:600;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pk-item.active .pk-name{color:var(--brand-d)}
.pk-artist{font-size:11px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pk-empty{margin:14px 8px;font-size:12px;color:var(--ink-3)}

/* 播放中指示：三根细条错峰起伏（纯 CSS，不占 rAF） */
.pk-wave{display:flex;align-items:flex-end;gap:2px;height:12px;flex-shrink:0}
.pk-wave i{width:2px;height:100%;border-radius:1px;background:var(--brand);transform-origin:bottom;
  animation:pkwave .9s var(--ease-soft) infinite alternate}
.pk-wave i:nth-child(2){animation-delay:.15s}
.pk-wave i:nth-child(3){animation-delay:.3s}
@keyframes pkwave{from{transform:scaleY(.3)}to{transform:scaleY(1)}}

/* 底部控制条：与列表用细线分隔，按钮压成同一种轻量图标键 */
.pk-ctrl{display:flex;align-items:center;gap:4px;margin:8px 8px 0 2px;padding-top:9px;
  border-top:1px solid color-mix(in srgb,var(--ink) 10%,transparent)}
.pk-btn{display:grid;place-items:center;width:28px;height:28px;border-radius:8px;border:none;
  background:none;color:var(--ink-2);cursor:pointer;transition:background var(--dur-fast),color var(--dur-fast)}
.pk-btn:hover{background:color-mix(in srgb,var(--ink) 8%,transparent);color:var(--ink)}
.pk-btn.on{color:var(--brand)}
.pk-play{width:32px;height:32px;background:var(--brand);color:#fff}
.pk-pause{display:flex;gap:3px;align-items:center;justify-content:center}
.pk-pause i{display:block;width:3px;height:12px;border-radius:2px;background:currentColor}
.pk-play:hover{background:var(--brand-d);color:#fff}
.pk-vol{display:flex;align-items:center;gap:5px;margin-left:auto;color:var(--ink-3)}
.pk-vol input{width:74px;accent-color:var(--brand);cursor:pointer}

/* 进出场：左滑入 + 淡入；收起同为过渡（非硬移除），故用 leave-active */
.pk-enter-active,.pk-leave-active{transition:transform .34s var(--ease-out),opacity .34s var(--ease-out)}
.pk-enter-from,.pk-leave-to{transform:translateY(-50%) translateX(calc(-100% - 22px));opacity:0}
</style>
