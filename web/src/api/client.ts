// 统一 fetch 封装：错误归一化、Abort 支持、JSON 序列化。
// 开发经 vite proxy('/api')，生产同源或挂载静态托管；不引入 axios 以控制体积。

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export interface RequestOpts {
  signal?: AbortSignal
  timeout?: number
}

// 写请求默认超时（否则挂起时无感知）；读请求沿用调用方传入
const WRITE_TIMEOUT = 20000
const AUTH_KEY = 'boke-auth-token'
function tokenHeaders(): Record<string, string> {
  const t = localStorage.getItem(AUTH_KEY)
  return t ? { Authorization: `Bearer ${t}` } : {}
}

// ---- 401 全局钩子（N18 会话失效统一处理）：登录/注册等 auth 接口自身不触发；3s 防抖 ----
type UnauthorizedHandler = () => void
let unauthorizedHandler: UnauthorizedHandler | null = null
let lastUnauthorizedAt = 0
export function setUnauthorizedHandler(fn: UnauthorizedHandler | null) {
  unauthorizedHandler = fn
}
function notifyUnauthorized(path: string) {
  if (path.startsWith('/auth/')) return          // 登录/注册/me 自身的 401 由调用方处理
  const now = Date.now()
  if (now - lastUnauthorizedAt < 3000) return    // 3s 内同一 401 风暴只提示一次
  lastUnauthorizedAt = now
  unauthorizedHandler?.()
}

async function request<T>(method: string, path: string, body?: unknown, opts: RequestOpts = {}): Promise<T> {
  const ctrl = new AbortController()
  const timer = opts.timeout
    ? setTimeout(() => ctrl.abort(), opts.timeout)
    : null
  const signal = opts.signal || ctrl.signal
  const headers: Record<string, string> = {
    ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    ...tokenHeaders(),
  }
  try {
    const res = await fetch(`/api${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    })
    if (res.status === 204) return undefined as T
    const data = await res.json().catch(() => null)
    if (!res.ok) {
      if (res.status === 401) notifyUnauthorized(path)
      const msg = (data && (data.detail || data.message)) || `请求失败(${res.status})`
      throw new ApiError(res.status, typeof msg === 'string' ? msg : JSON.stringify(msg))
    }
    return data as T
  } finally {
    if (timer) clearTimeout(timer)
  }
}

export const http = {
  get: <T>(path: string, opts?: RequestOpts) => request<T>('GET', path, undefined, opts),
  post: <T>(path: string, body?: unknown, opts?: RequestOpts) => request<T>('POST', path, body, { timeout: WRITE_TIMEOUT, ...opts }),
  put: <T>(path: string, body?: unknown, opts?: RequestOpts) => request<T>('PUT', path, body, { timeout: WRITE_TIMEOUT, ...opts }),
  del: <T>(path: string, opts?: RequestOpts) => request<T>('DELETE', path, undefined, { timeout: WRITE_TIMEOUT, ...opts }),
  upload: async <T>(path: string, file: File | Blob, field = 'file', opts?: RequestOpts): Promise<T> => {
    const ctrl = new AbortController()
    const timer = opts?.timeout ? setTimeout(() => ctrl.abort(), opts.timeout) : setTimeout(() => ctrl.abort(), WRITE_TIMEOUT)
    const signal = opts?.signal || ctrl.signal
    const fd = new FormData()
    const name = file instanceof File ? file.name : 'file'
    fd.append(field, file, name)
    try {
      const res = await fetch(`/api${path}`, { method: 'POST', body: fd, headers: tokenHeaders(), signal })
      const data = await res.json().catch(() => null)
      if (!res.ok) {
        if (res.status === 401) notifyUnauthorized(path)
        const msg = (data && (data.detail || data.message)) || `请求失败(${res.status})`
        throw new ApiError(res.status, typeof msg === 'string' ? msg : JSON.stringify(msg))
      }
      return data as T
    } finally {
      if (timer) clearTimeout(timer)
    }
  },
  qs: (obj: Record<string, unknown>) => {
    const p = new URLSearchParams()
    for (const [k, v] of Object.entries(obj)) {
      if (v !== undefined && v !== null && v !== '') p.set(k, String(v))
    }
    const s = p.toString()
    return s ? `?${s}` : ''
  },
}

export { http as api }