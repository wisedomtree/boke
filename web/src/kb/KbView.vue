<script setup lang="ts">
import { ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useL2Glass } from '@/composables/useL2Glass'
import KbLeft from './KbLeft.vue'
import KbMid from './KbMid.vue'
import KbRight from './KbRight.vue'
import Split from '@/components/Ui/Split.vue'

const ui = useUiStore()

// 图层2 玻璃（可选，默认关）：知识库三栏本身就是「内容面」，此前只在顶栏/弹窗/博客侧栏卡片上挂玻璃，
// 导致开启后知识库三栏仍是实底一片、与博客侧观感割裂。此处补齐——挂到 .kcol 上（该列自带玻璃底与 --l2-a 通透度）。
const colL = ref<HTMLElement | null>(null)
const colM = ref<HTMLElement | null>(null)
const colR = ref<HTMLElement | null>(null)
useL2Glass(() => [colL.value, colM.value, colR.value])
</script>

<template>
  <!-- 第46轮：隐藏改用 opacity（去掉 visibility:hidden）以稳定玻璃采样；
       用 inert 把不可见图层移出 Tab 焦点/辅助技术，避免键盘仍能进入隐藏的知识库。
       第52轮：整层自身不再透明（opacity 恒 1），显隐由三栏（玻璃所在元素）承担 ——
       祖先若带 opacity 会被 Chromium 当作 backdrop root，模糊只能在层内采样，表现为「模糊晚一拍」。 -->
  <!-- 第53轮：三栏宽度改由根变量 --bl/--br 驱动（appearance 已 watch ui.cols），删掉内联 px，
       顺带修掉「窄屏 @media 里 --bl:0 被内联覆盖」的老问题；中栏挂 .mid-face 成为「统一中区」的一员 -->
  <div class="layer layer-kb" :inert="ui.mode !== 'kb'" :aria-hidden="ui.mode !== 'kb' || undefined">
    <aside ref="colL" class="kcol k-left">
      <KbLeft />
    </aside>
    <Split v-model="ui.cols.bl" :dir="1" :min="179" :max="380" />
    <main ref="colM" class="kcol k-mid mid-face" data-mid-face="kb">
      <KbMid />
    </main>
    <template v-if="!ui.kbRightCollapsed">
      <Split v-model="ui.cols.br" :dir="-1" :min="200" :max="420" />
      <aside ref="colR" class="kcol k-right">
        <KbRight />
      </aside>
    </template>
  </div>
</template>