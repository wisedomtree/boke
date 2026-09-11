// 后端连接状态点（N17）：每 30s 轮询 /api/health，支持手动重试。
// 模块级单例，避免多组件挂载时重复轮询。
import { onBeforeUnmount, onMounted, ref } from 'vue'

export type BackendHealthState = 'checking' | 'ok' | 'down'

const state = ref<BackendHealthState>('checking')
let timer = 0
let started = false

export async function probeHealth(): Promise<BackendHealthState> {
  state.value = 'checking'
  try {
    const ctl = new AbortController()
    const tm = setTimeout(() => ctl.abort(), 4000)
    const res = await fetch('/api/health', { signal: ctl.signal })
    clearTimeout(tm)
    state.value = res.ok ? 'ok' : 'down'
  } catch {
    state.value = 'down'
  }
  return state.value
}

export function useBackendHealth() {
  onMounted(() => {
    if (started) return
    started = true
    void probeHealth()
    timer = window.setInterval(() => void probeHealth(), 30000)
  })
  onBeforeUnmount(() => {
    if (timer) clearInterval(timer)
    timer = 0
    started = false
  })
  return { state, retry: probeHealth }
}
