<script setup lang="ts">
// 音乐账号扫码绑定弹窗（第 42 轮）：请求二维码 → 每 2s 轮询状态 → 确认后落库并回调。
// 二维码图片由后端（上游）直接给出 base64，无需前端 QR 生成库。
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { musicAccountApi } from '@/api/musicAccount'
import type { AccountInfo, QrState } from '@/api/musicAccount'

const props = defineProps<{ provider: string; providerName: string }>()
const emit = defineEmits<{ close: []; bound: [account: AccountInfo] }>()

const POLL_MS = 2000
const image = ref('')                 // 二维码 base64 图
const key = ref('')                   // 上游二维码 key（前端持有并轮询）
const state = ref<QrState | 'loading' | 'error'>('loading')
const errorMsg = ref('')
let timer: number | null = null
let closed = false

function stopPolling() {
  if (timer !== null) { clearInterval(timer); timer = null }
}

async function fetchQr() {
  closed = false
  stopPolling()
  state.value = 'loading'
  errorMsg.value = ''
  try {
    const qr = await musicAccountApi.createQr(props.provider)
    if (closed) return
    image.value = qr.image
    key.value = qr.key
    state.value = 'waiting'
    timer = window.setInterval(poll, POLL_MS)
  } catch (e) {
    if (closed) return
    state.value = 'error'
    errorMsg.value = e instanceof Error ? e.message : '二维码获取失败'
  }
}

async function poll() {
  if (closed || !key.value) return
  try {
    const r = await musicAccountApi.checkQr(props.provider, key.value)
    if (closed) return
    if (r.state === 'confirmed') {
      stopPolling()
      state.value = 'confirmed'
      emit('bound', r.account || { userid: '', nickname: '', avatar: '' })
      window.setTimeout(() => { if (!closed) emit('close') }, 700)   // 短暂展示成功态再关闭
      return
    }
    if (r.state === 'expired') { stopPolling(); state.value = 'expired'; return }
    state.value = r.state                   // waiting | scanned
  } catch {
    // 单次轮询失败不中断：多为瞬时网络抖动，下个周期重试；连续失败由用户手动取消
  }
}

function close() {
  closed = true
  stopPolling()
  emit('close')
}

onMounted(fetchQr)
onBeforeUnmount(() => { closed = true; stopPolling() })
</script>

<template>
  <div class="am-mask" @click.self="close">
    <div class="am-card" role="dialog" aria-modal="true">
      <div class="am-head">
        <b>绑定{{ props.providerName }}</b>
        <button class="icon-btn" title="关闭" @click="close">✕</button>
      </div>

      <div class="am-body">
        <div class="am-qr">
          <img v-if="image" :src="image" alt="登录二维码" />
          <div v-else class="am-qr-ph">
            <span v-if="state === 'error'">!</span>
            <span v-else class="am-spin" />
          </div>
        </div>

        <p class="am-tip" :class="{ warn: state === 'expired' || state === 'error' }">
          <template v-if="state === 'loading'">正在获取二维码…</template>
          <template v-else-if="state === 'waiting'">请使用「{{ props.providerName }}」App 扫描二维码</template>
          <template v-else-if="state === 'scanned'">已扫码，请在手机上确认登录</template>
          <template v-else-if="state === 'confirmed'">绑定成功</template>
          <template v-else-if="state === 'expired'">二维码已过期，请刷新后重试</template>
          <template v-else>{{ errorMsg || '二维码获取失败' }}</template>
        </p>

        <p class="am-note">登录态仅保存在本机并加密存储，仅作者可见；不会用于上传或分享。</p>
      </div>

      <div class="am-ops">
        <button class="btn btn-ghost" @click="close">取消</button>
        <button v-if="state === 'expired' || state === 'error'" class="btn btn-primary" @click="fetchQr">
          刷新二维码
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.am-mask{position:fixed;inset:0;z-index:540;display:grid;place-items:center;background:rgba(10,12,22,.42);backdrop-filter:blur(5px);animation:amFade var(--dur-mid) var(--ease-out) both}
@keyframes amFade{from{opacity:0}to{opacity:1}}
.am-card{width:min(340px,90vw);background:var(--surface-4);border:1px solid var(--line);border-radius:14px;box-shadow:0 22px 56px -16px rgba(0,0,0,.45);padding:4px;animation:amUp var(--dur-mid) var(--ease-out) both}
@keyframes amUp{from{opacity:0;transform:translateY(8px) scale(.98)}to{opacity:1;transform:none}}
.am-head{display:flex;align-items:center;justify-content:space-between;padding:13px 16px 4px;font-size:13.5px;font-weight:800;color:var(--ink)}
.am-body{display:flex;flex-direction:column;align-items:center;gap:10px;padding:10px 16px 4px}
.am-qr{width:180px;height:180px;border-radius:12px;border:1px solid var(--line);background:#fff;display:grid;place-items:center;overflow:hidden}
.am-qr img{width:100%;height:100%;object-fit:contain;display:block}
.am-qr-ph{display:grid;place-items:center;font-size:26px;font-weight:800;color:var(--ink-3,#9aa)}
.am-spin{width:26px;height:26px;border:2px solid var(--line);border-top-color:var(--brand,#4F7CFF);border-radius:50%;animation:amSpin .9s linear infinite}
@keyframes amSpin{to{transform:rotate(360deg)}}
.am-tip{margin:0;font-size:12.5px;color:var(--ink-2);text-align:center;line-height:1.6}
.am-tip.warn{color:#E5533D}
.am-note{margin:0;font-size:11px;color:var(--ink-3,#9aa);text-align:center;line-height:1.6}
.am-ops{display:flex;justify-content:flex-end;gap:8px;padding:10px 16px 14px}
</style>
