<script setup lang="ts">
// 侧栏「音乐」组件（T25 精简版）：只承载播放器本体。
// - 播放器复用 GalaxyPlayer(compact)：圆盘/歌词或 5×5 律动/柱状/控件齐全，播放状态来自 player store 单例。
// - 曲目列表不再铺底展示：由播放器控件行的「播放器面板」按钮以统一弹窗呈现（WidgetStage + MusicStage）。
import Icon from '@/components/Ui/Icon'
import GalaxyPlayer from './GalaxyPlayer.vue'
import { useUiStore } from '@/stores/ui'
import type { WidgetItem } from '@/stores/ui'

// 第29轮 n3：统一组件接口（wid 当前未消费，预留标题栏配置扩展）
defineProps<{ wid: WidgetItem }>()
const ui = useUiStore()
</script>

<template>
  <div class="mw">
    <div class="wt"><span class="ic"><Icon name="music" :size="12" /></span>音乐
      <button class="wt-exp" type="button" title="播放器面板" aria-label="打开播放器面板"
        @click="ui.openWidgetPopup('music')"><Icon name="expand" :size="11" /></button>
    </div>

    <!-- 播放器（compact）：圆盘 + 歌词/5×5 + 柱状 + 控件 -->
    <GalaxyPlayer compact />
  </div>
</template>

<style scoped>
.mw{display:flex;flex-direction:column;gap:10px}
</style>
