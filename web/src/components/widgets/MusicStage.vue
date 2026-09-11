<script setup lang="ts">
// 统一弹窗·播放器面板（第29轮需求②）：真正的播放器效果——大圆盘 / 进度条 / 时间 / 控件 / 曲目列表。
// 数据接口：全部来自 player store（与 hero/侧栏 widget 共享同一播放实例，此处不持有音频状态）。
import { onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { usePlayerStore } from '@/stores/player'
import Icon from '@/components/Ui/Icon'
import GalaxyDisc from './GalaxyDisc.vue'

const ps = usePlayerStore()
const { tracks, cur, current, loaded, t, duration, playing, vol, mode, angle, angle2 } = storeToRefs(ps)

// 弹窗可能在曲目清单未加载时打开（首次点击前未挂载过任何播放器视图）
onMounted(() => { ps.ensureTracks() })

function fmt(s: number) {
  if (!Number.isFinite(s) || s <= 0) return '0:00'
  const m = Math.floor(s / 60)
  const ss = Math.floor(s % 60)
  return `${m}:${String(ss).padStart(2, '0')}`
}
</script>

<template>
  <div class="mpl">
    <!-- 上部：星系圆盘（纯展示）+ 圆盘下方传输条（上一曲/播放/下一曲），右侧曲目信息/进度/模式 -->
    <div class="mpl-top">
      <div class="mpl-disc">
        <GalaxyDisc :angle="angle" :angle2="angle2" :playing="playing" static />
        <div class="mpl-transport">
          <button class="mpl-btn" type="button" title="上一曲" @click="ps.step(-1)"><Icon name="arrow-back" :size="13" /></button>
          <button class="mpl-btn mpl-play" type="button" :title="playing ? '暂停' : '播放'" @click="ps.togglePlay()">
            <Icon v-if="!playing" name="play" :size="15" />
            <span v-else class="mpl-pause" aria-hidden="true"><i></i><i></i></span>
          </button>
          <button class="mpl-btn" type="button" title="下一曲" @click="ps.step(1)"><Icon name="arrow-r" :size="13" /></button>
        </div>
      </div>
      <div class="mpl-side">
        <div class="mpl-name" :title="current?.name">{{ current?.name || (loaded ? '暂无曲目' : '加载中…') }}</div>
        <div class="mpl-artist">{{ current?.artist || '星系电台 · 自由频率' }}</div>
        <div class="mpl-prog">
          <span class="mpl-time">{{ fmt(t) }}</span>
          <input class="mpl-range" type="range" min="0" :max="duration || 0" step="0.1" :value="t"
            :disabled="!duration" title="播放进度" aria-label="播放进度"
            @input="ps.seek(Number(($event.target as HTMLInputElement).value))" />
          <span class="mpl-time">{{ fmt(duration) }}</span>
        </div>
        <div class="mpl-ctrl">
          <button class="mpl-mode" type="button" :title="mode === 'list' ? '切换为单曲循环' : '切换为列表循环'"
            @click="ps.toggleMode()">{{ mode === 'list' ? '列表循环' : '单曲循环' }}</button>
          <input v-model.number="vol" class="mpl-vol" type="range" min="0" max="100" title="音量" aria-label="音量" />
        </div>
      </div>
    </div>
    <!-- 下部：曲目列表（当前曲高亮 + 播放均衡动画） -->
    <div class="mpl-list">
      <div class="mpl-lt">曲目列表<span class="mpl-lc">{{ tracks.length }}</span></div>
      <div class="mpl-rows">
        <button v-for="(tr, i) in tracks" :key="tr.id" type="button" class="mpl-row" :class="{ on: i === cur }"
          @click="ps.pick(i)">
          <span class="mpl-n">{{ String(i + 1).padStart(2, '0') }}</span>
          <span class="mpl-rn">{{ tr.name }}</span>
          <span v-if="i === cur && playing" class="mpl-eq" aria-hidden="true"><i></i><i></i><i></i></span>
        </button>
        <div v-if="tracks.length === 0" class="mpl-empty">{{ loaded ? '暂无曲目' : '加载中…' }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mpl{display:flex;flex-direction:column;gap:14px}
.mpl-top{display:flex;gap:16px;align-items:center;--gs:168px}
/* 左列：圆盘（纯展示）+ 圆盘下方传输条；右列：曲目信息/进度/模式 */
.mpl-disc{display:flex;flex-direction:column;align-items:center;gap:14px}
.mpl-transport{display:flex;align-items:center;gap:8px}
.mpl-side{flex:1;min-width:0;display:flex;flex-direction:column;gap:8px}
.mpl-name{font-size:14px;font-weight:800;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mpl-artist{font-size:11px;color:var(--ink-3);margin-top:-4px}

/* 进度条：细轨 + 当前/总时长 */
.mpl-prog{display:flex;align-items:center;gap:8px}
.mpl-time{font-size:10px;color:var(--ink-3);font-family:var(--mono);flex:none;min-width:28px}
.mpl-time:last-child{text-align:right}
.mpl-range{flex:1;min-width:0;height:14px;accent-color:var(--brand);cursor:pointer}

/* 控件行：播放键放大为主按钮 */
.mpl-ctrl{display:flex;align-items:center;gap:7px}
.mpl-btn{width:28px;height:28px;flex:none;display:grid;place-items:center;border-radius:9px;border:1px solid var(--line);
  background:transparent;color:var(--ink-2);cursor:pointer;transition:all var(--dur-fast)}
.mpl-btn:hover{color:var(--brand);border-color:color-mix(in srgb, var(--brand) 40%, transparent)}
.mpl-play{width:34px;height:34px;border-radius:50%;color:#fff;border:none;
  background:linear-gradient(135deg, var(--brand), var(--brand-3, var(--brand)));
  box-shadow:0 6px 16px -6px color-mix(in srgb, var(--brand) 60%, transparent)}
.mpl-play:hover{color:#fff;transform:scale(1.04)}
.mpl-pause{display:flex;gap:3px;align-items:center;justify-content:center}
.mpl-pause i{display:block;width:3.5px;height:13px;border-radius:2px;background:currentColor}
.mpl-mode{flex:none;border:none;cursor:pointer;font-size:9.5px;line-height:1;padding:5px 9px;border-radius:999px;white-space:nowrap;
  color:var(--brand);background:color-mix(in srgb, var(--brand) 10%, transparent);transition:background var(--dur-fast)}
.mpl-mode:hover{background:color-mix(in srgb, var(--brand) 18%, transparent)}
.mpl-vol{flex:1;min-width:40px;height:14px;accent-color:var(--brand);cursor:pointer}

/* 曲目列表：固定高度滚动，当前曲高亮 */
.mpl-list{border-top:1px dashed var(--line);padding-top:10px}
.mpl-lt{font-size:10px;font-weight:800;color:var(--ink-3);letter-spacing:.5px;margin-bottom:6px;display:flex;align-items:center;gap:6px}
.mpl-lc{font-size:9.5px;font-weight:700;padding:1px 7px;border-radius:99px;background:rgba(94,92,230,.1);color:var(--brand)}
.mpl-rows{max-height:180px;overflow-y:auto;display:flex;flex-direction:column;gap:2px;padding-right:2px}
.mpl-row{display:flex;align-items:center;gap:9px;width:100%;text-align:left;border:none;background:transparent;cursor:pointer;
  padding:7px 8px;border-radius:9px;transition:background var(--dur-fast)}
.mpl-row:hover{background:rgba(30,32,50,.05)}
.mpl-row.on{background:color-mix(in srgb, var(--brand) 9%, transparent)}
.mpl-n{font-size:10px;color:var(--ink-3);font-family:var(--mono);flex:none;width:20px}
.mpl-row.on .mpl-n{color:var(--brand);font-weight:700}
.mpl-rn{flex:1;min-width:0;font-size:12px;font-weight:600;color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mpl-row.on .mpl-rn{color:var(--brand)}
/* 播放中均衡动画（当前曲行尾） */
.mpl-eq{display:flex;align-items:flex-end;gap:2px;height:12px;flex:none}
.mpl-eq i{width:3px;border-radius:1px;background:var(--brand);animation:mpl-eq 0.9s ease-in-out infinite}
.mpl-eq i:nth-child(2){animation-delay:.25s}
.mpl-eq i:nth-child(3){animation-delay:.5s}
@keyframes mpl-eq{0%,100%{height:4px}50%{height:12px}}
.mpl-empty{font-size:11px;color:var(--ink-3);padding:10px 4px}
</style>
