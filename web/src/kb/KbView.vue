<script setup lang="ts">
import { useUiStore } from '@/stores/ui'
import KbLeft from './KbLeft.vue'
import KbMid from './KbMid.vue'
import KbRight from './KbRight.vue'
import Split from '@/components/Ui/Split.vue'

const ui = useUiStore()
</script>

<template>
  <div class="layer layer-kb">
    <aside class="kcol k-left" :style="{ width: ui.cols.bl + 'px' }">
      <KbLeft />
    </aside>
    <Split v-model="ui.cols.bl" :dir="1" :min="179" :max="380" />
    <main class="kcol k-mid">
      <KbMid />
    </main>
    <Split v-model="ui.cols.br" :dir="-1" :min="200" :max="420" />
    <aside class="kcol k-right" :style="{ width: ui.cols.br + 'px' }">
      <KbRight />
    </aside>
  </div>
</template>