// 访问埋点：把「当前视图」上报到 /api/track/view（设计 §6.1）。
// 埋点「尽力而为」——失败静默，绝不阻塞浏览；前端再叠一层 30s 同页去重，减少无效请求
// （后端还会按 session+page 做 30 分钟窗口去重，两层互不冲突）。
import { statsApi } from '@/api/stats'

let lastKey = ''
let lastAt = 0

export function trackPage(page: string, postId?: string) {
  const key = postId ? `post:${postId}` : page
  const now = Date.now()
  if (key === lastKey && now - lastAt < 30000) return
  lastKey = key
  lastAt = now
  void statsApi
    .track({ page, post_id: postId, referrer: document.referrer })
    .catch(() => { /* 离线 / 统计关闭：静默 */ })
}