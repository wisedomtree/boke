<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps<{ dir: 1 | -1; min: number; max: number; modelValue: number }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: number): void }>()
const refEl = ref<HTMLElement | null>(null)

let dragging = false
let startX = 0
let startW = 0

function down(e: MouseEvent) {
  e.preventDefault()
  dragging = true
  startX = e.clientX
  startW = props.modelValue
  refEl.value?.classList.add('drag')
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
}
function move(e: MouseEvent) {
  if (!dragging) return
  const v = Math.round(Math.max(props.min, Math.min(props.max, startW + props.dir * (e.clientX - startX))))
  emit('update:modelValue', v)
}
function up() {
  if (!dragging) return
  dragging = false
  refEl.value?.classList.remove('drag')
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
}
onMounted(() => {
  window.addEventListener('mousemove', move)
  window.addEventListener('mouseup', up)
})
onBeforeUnmount(() => {
  window.removeEventListener('mousemove', move)
  window.removeEventListener('mouseup', up)
})
</script>

<template>
  <div ref="refEl" class="split" @mousedown="down"></div>
</template>