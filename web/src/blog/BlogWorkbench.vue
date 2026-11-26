<script setup lang="ts">
// 工作台薄入口（作者专属第 4 视图）：挂载点保持不变，布局与交互全部交给 WorkbenchShell。
// 视图守卫仍在 BlogView；本组件不引入任何业务状态。
import WorkbenchShell from './workbench/WorkbenchShell.vue'
</script>

<template>
  <WorkbenchShell />
</template>
