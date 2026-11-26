// 匿名访客/会话标识：纯本地随机生成，不采集任何设备指纹（canvas/WebGL 等一概不用）。
// - visitor_id 存 localStorage：跨会话稳定，用于点赞去重与 UV 统计；
// - session_id 存 sessionStorage：单次标签会话内稳定，用于 PV 去重（刷新不虚增）。
// 两者都满足后端 X-Visitor-Id / X-Session-Id 的 [A-Za-z0-9_-]{6,64} 校验。

const VISITOR_KEY = 'boke-visitor-id'
const SESSION_KEY = 'boke-session-id'
const VALID = /^[A-Za-z0-9_-]{6,64}$/

function rand(n: number): string {
  const bytes = new Uint8Array(n)
  if (typeof crypto !== 'undefined' && crypto.getRandomValues) crypto.getRandomValues(bytes)
  else for (let i = 0; i < n; i++) bytes[i] = Math.floor(Math.random() * 256)
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

function read(store: Storage, key: string, prefix: string): string {
  try {
    const v = store.getItem(key)
    if (v && VALID.test(v)) return v
    const nv = prefix + rand(10)          // 前缀 1 + 20 位十六进制 = 21 字符
    store.setItem(key, nv)
    return nv
  } catch {
    return prefix + rand(10)              // 隐私模式等存储不可用时，退化为进程内临时 id
  }
}

export function getVisitorId(): string { return read(localStorage, VISITOR_KEY, 'v') }
export function getSessionId(): string { return read(sessionStorage, SESSION_KEY, 's') }

// 注入到所有请求头的匿名标识（后端仅在互动/埋点端点读取，其余端点忽略）
export function actorHeaders(): Record<string, string> {
  return { 'X-Visitor-Id': getVisitorId(), 'X-Session-Id': getSessionId() }
}