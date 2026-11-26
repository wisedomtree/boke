<script setup lang="ts">
// 轻量二次确认弹层（N11）：替代 window.confirm，视觉与全局一致。
defineProps<{
  title: string
  message: string
  confirmText?: string
  danger?: boolean
  busy?: boolean
}>()
const emit = defineEmits<{ confirm: []; cancel: [] }>()
</script>

<template>
  <!-- 必须 Teleport 到 body：知识库三栏/左栏滚动容器带 backdrop-filter 与 overflow，
       它们会成为 fixed 定位的包含块并裁剪溢出，弹窗留在原地就会「只露一角 / 被压在下层」。 -->
  <Teleport to="body">
    <div class="cd-mask" @click.self="emit('cancel')">
      <div class="cd-card" role="alertdialog" aria-modal="true">
        <div class="cd-head">
          <b>{{ title }}</b>
          <button class="icon-btn" title="取消" :disabled="busy" @click="emit('cancel')">✕</button>
        </div>
        <p class="cd-msg">{{ message }}</p>
        <div class="cd-ops">
          <button class="btn btn-ghost" :disabled="busy" @click="emit('cancel')">取消</button>
          <button class="btn btn-primary" :class="{ danger }" :disabled="busy" @click="emit('confirm')">
            {{ busy ? '处理中…' : confirmText || '确认' }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.cd-mask{position:fixed;inset:0;z-index:520;display:grid;place-items:center;background:rgba(10,12,22,.4);backdrop-filter:blur(5px);animation:cdFade var(--dur-mid) var(--ease-out) both}
@keyframes cdFade{from{opacity:0}to{opacity:1}}
.cd-card{width:min(360px,90vw);background:var(--surface-4);border:1px solid var(--line);border-radius:14px;box-shadow:0 22px 56px -16px rgba(0,0,0,.45);padding:4px}
.cd-head{display:flex;align-items:center;justify-content:space-between;padding:13px 16px 6px;font-size:13.5px;font-weight:800;color:var(--ink)}
.cd-msg{font-size:12.5px;color:var(--ink-2);line-height:1.7;padding:8px 16px 14px;margin:0}
.cd-ops{display:flex;justify-content:flex-end;gap:8px;padding:10px 16px 14px}
.btn.danger{background:linear-gradient(135deg,#FF375F,#ff6b8a)}
.btn.danger:hover:not(:disabled){box-shadow:0 4px 14px -4px rgba(255,55,95,.6)}
</style>
