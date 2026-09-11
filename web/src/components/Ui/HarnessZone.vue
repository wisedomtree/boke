<script setup lang="ts">
// 设置中心 G4：DeepSeek Harness —— 连通检测 + 调用记录
import { onMounted, ref } from 'vue'
import { settingsApi, type AiCallLog, type ConnectivityResp } from '@/api/settings'
import { useUiStore } from '@/stores/ui'
import Icon from '@/components/Ui/Icon'

const ui = useUiStore()
const conn = ref<ConnectivityResp | null>(null)
const connBusy = ref(false)
const logs = ref<AiCallLog[]>([])
const logBusy = ref(false)

async function check() {
  connBusy.value = true
  try { conn.value = await settingsApi.connectivity('harness') }
  catch { conn.value = { target: 'harness', reachable: false, status: 'unreachable', reason: '后端离线' } }
  finally { connBusy.value = false }
}
async function loadLogs() {
  logBusy.value = true
  try { logs.value = (await settingsApi.getAiLogs('harness', 50)).logs }
  catch { logs.value = [] }
  finally { logBusy.value = false }
}
async function clearLogs() {
  if (!confirm('清空 DeepSeek Harness 的全部调用记录？')) return
  try { await settingsApi.clearAiLogs('harness'); logs.value = [] }
  catch { ui.toast('清空失败') }
}
const fmtTs = (ts: string) => {
  const d = new Date(ts)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}-${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`
}
onMounted(() => { loadLogs() })
</script>

<template>
  <div class="hz">
    <div class="sp-block">
      <div class="spb-t">连通状态</div>
      <div class="hz-conn">
        <template v-if="connBusy">
          <span class="capsule warn">检测中…</span>
        </template>
        <template v-else-if="conn">
          <span class="capsule" :class="conn.reachable ? 'ok' : 'warn'">{{ conn.reachable ? '已连通' : conn.status }}</span>
          <span v-if="conn.reason || conn.status !== 'ok'" class="hz-reason">{{ conn.reason || '尚未配置 harness 地址' }}</span>
        </template>
        <template v-else>
          <span class="capsule">未检测</span>
          <span class="hz-reason">在「知识编译 → DeepSeek Harness」填写本机服务地址后检测</span>
        </template>
      </div>
      <button class="btn btn-ghost" :disabled="connBusy" @click="check"><Icon name="link" :size="13" />检测连通性</button>
      <div class="set-hint">SSRF 防护：harness 地址必须解析到 localhost/私有网段，公网地址会被拒绝。</div>
    </div>

    <div class="sp-block">
      <div class="spb-t" style="display:flex;align-items:center;justify-content:space-between">
        <span>调用记录（{{ logs.length }}）</span>
        <button class="btn btn-ghost btn-sm" :disabled="!logs.length" @click="clearLogs"><Icon name="close" :size="12" />清空</button>
      </div>
      <div v-if="logBusy" class="set-hint">加载中…</div>
      <div v-else-if="logs.length === 0" class="hz-empty">尚无调用记录。Boke 每次对 Harness 的真实调用会记录到这里。</div>
      <div v-else class="hz-list">
        <div v-for="l in logs" :key="l.id" class="hz-item">
          <span class="hz-ico" :class="l.status">{{ l.status === 'ok' ? '✓' : l.status === 'error' ? '✕' : '◌' }}</span>
          <div class="hz-bd">
            <b>{{ l.action }} <span class="hz-status" :class="l.status">{{ l.status }}</span></b>
            <small>{{ l.query || '（空）' }}{{ l.error ? ' · ' + l.error : '' }}</small>
          </div>
          <span class="hz-side">{{ fmtTs(l.ts) }}<i>{{ l.latency_ms != null ? l.latency_ms + 'ms' : '' }}</i></span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.capsule{display:inline-flex;align-items:center;padding:3px 9px;border-radius:99px;font-size:10px;font-weight:700;background:rgba(30,32,50,.07);color:var(--ink-2)}
.capsule.ok{background:color-mix(in srgb,var(--mint) 12%,transparent);color:color-mix(in srgb,var(--mint) 58%,#0B1020)}
.capsule.warn{background:rgba(255,159,10,.14);color:#B2500A}
.hz-conn{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px}
.hz-reason{font-size:11px;color:var(--ink-3)}
.hz-list{display:flex;flex-direction:column;gap:6px;margin-top:8px}
.hz-item{display:flex;gap:9px;align-items:flex-start;padding:8px 10px;border:1px solid var(--line);border-radius:10px}
.hz-ico{width:20px;height:20px;border-radius:6px;display:grid;place-items:center;font-size:11px;color:color-mix(in srgb,var(--mint) 58%,#0B1020);background:color-mix(in srgb,var(--mint) 12%,transparent);flex-shrink:0}
.hz-ico.error{color:#D70040;background:rgba(255,55,95,.12)}
.hz-ico.demo{color:#B2500A;background:rgba(255,159,10,.14)}
.hz-bd{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
.hz-bd b{font-size:11.5px;color:var(--ink)}
.hz-status{font-size:9px;font-weight:700;padding:1px 6px;border-radius:99px;background:rgba(30,32,50,.07);color:var(--ink-3)}
.hz-status.ok{background:color-mix(in srgb,var(--mint) 14%,transparent);color:color-mix(in srgb,var(--mint) 58%,#0B1020)}
.hz-status.error{background:rgba(255,55,95,.12);color:#D70040}
.hz-bd small{font-size:10px;color:var(--ink-3);line-height:1.4;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hz-side{font-size:10px;color:var(--ink-3);text-align:right;flex-shrink:0;display:flex;flex-direction:column;gap:2px}
.hz-side i{font-style:normal;color:var(--ink-2)}
.hz-empty{font-size:11.5px;color:var(--ink-3);margin-top:8px}
.btn-sm{padding:5px 10px;font-size:11px;border-radius:7px}
</style>