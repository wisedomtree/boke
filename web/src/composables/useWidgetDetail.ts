// 详情态统一取数（设计 §11.2.7）：同 key 并发只发一次、可取消、60s 模块级缓存、
// 401/403 归一为 forbidden（不冒充空态：访客看到的「没数据」和「没权限」必须能区分）。
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { ApiError } from '@/api/client'

const TTL = 60_000

interface CacheEntry { at: number; data: unknown }
interface Job { p: Promise<unknown>; ctrl: AbortController; refs: number }

const cache = new Map<string, CacheEntry>()
const jobs = new Map<string, Job>()

/** 写入后立即让缓存失效；不传 key 清空全部（发布/保存文章等写操作后调用）。 */
export function invalidateDetail(key?: string): void {
  if (key === undefined) cache.clear()
  else cache.delete(key)
}

export function useWidgetDetail<T>(
  key: string,
  fetcher: (signal: AbortSignal) => Promise<T>,
  opts: { enabled?: Ref<boolean>; ttl?: number } = {},
) {
  const ttl = opts.ttl ?? TTL
  const data = ref<T | null>(null) as Ref<T | null>
  const loading = ref(false)
  const error = ref('')
  const forbidden = ref(false)

  let disposed = false
  let seq = 0
  let joined: Job | null = null

  // 释放当前订阅；同一请求被多个模块共享时，最后一个订阅者离开才真正中断
  function leave(): void {
    if (!joined) return
    joined.refs -= 1
    if (joined.refs <= 0) {
      joined.ctrl.abort()
      if (jobs.get(key) === joined) jobs.delete(key)
    }
    joined = null
  }

  // 命中缓存直接出数，避免重开面板时的骨架屏闪烁
  function readCache(): boolean {
    const hit = cache.get(key)
    if (!hit) return false
    if (Date.now() - hit.at >= ttl) {
      cache.delete(key)
      return false
    }
    data.value = hit.data as T
    return true
  }

  async function load(): Promise<void> {
    if (opts.enabled && !opts.enabled.value) return
    const my = ++seq
    error.value = ''
    forbidden.value = false
    if (readCache()) {
      loading.value = false
      return
    }
    loading.value = true

    leave()
    let job = jobs.get(key)
    if (!job) {
      const ctrl = new AbortController()
      const created: Job = { ctrl, refs: 0, p: fetcher(ctrl.signal) }
      jobs.set(key, created)
      // 成功与失败都清理 inflight 表；用 then 双回调而非 finally，避免派生 Promise 的未处理拒绝
      const done = (): void => { if (jobs.get(key) === created) jobs.delete(key) }
      created.p.then(done, done)
      job = created
    }
    job.refs += 1
    joined = job

    try {
      const d = await job.p
      if (disposed || my !== seq) return
      data.value = d as T
      cache.set(key, { at: Date.now(), data: d })
    } catch (e) {
      if (disposed || my !== seq) return
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) forbidden.value = true
      else if ((e as { name?: string })?.name !== 'AbortError') {
        error.value = (e as Error)?.message || '加载失败'
      }
    } finally {
      if (my === seq) loading.value = false
    }
  }

  function reload(): void {
    cache.delete(key)
    void load()
  }

  // enabled=false（内联态）不请求；true 时立即取
  if (opts.enabled) {
    watch(opts.enabled, (v) => { if (v) void load() }, { immediate: true })
  } else {
    void load()
  }

  onBeforeUnmount(() => {
    disposed = true
    leave()
  })

  return { data, loading, error, forbidden, reload }
}
