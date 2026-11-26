// 访问统计接口：埋点上报（公开静默）与看板聚合（作者专属），另有访客可读的概览（设计 §6）。
import { http } from './client'

export interface StatsOverview {
  pv_today: number
  uv_today: number
  pv_7d: number
  uv_7d: number
  pv_30d: number
  uv_30d: number
  pv_total: number
  likes: number
  comments: number
  pending_comments: number
  analytics_enabled: boolean
  // 「运行了多久」拆成两个不混用的口径：进程 uptime（重启归零）与建站天数
  started_at: string
  uptime_seconds: number
  first_published_at: string
  site_days: number
}

// 访客可读的最小概览：仅总量数字 + 建站天数，不含明细与来源（侧栏 VisitWidget 用）
export interface StatsPublic {
  pv_today: number
  uv_today: number
  pv_total: number
  site_days: number
  first_published_at: string
}

export interface TrendPoint { date: string; pv: number; uv: number }
export interface TopPost { post_id: string; title: string; views: number }
export interface SourceRow { host: string; views: number }
export interface DeviceRow { device: string; views: number }
// 作者个人活跃度（第48轮）：按天合并「发文 / 登录」两类记录
export interface ActivityDay { date: string; posts: number; logins: number }
export interface StatsActivity {
  month: string
  items: ActivityDay[]
  total_posts: number
  total_logins: number
}

// 近 N 个月活跃（ADR-65）：items 从 since 到今日逐日连续，缺日补 0
export interface StatsActivityRange {
  months: number
  since: string
  items: ActivityDay[]
  active_days: number
  current_streak: number
  longest_streak: number
  year_posts: number
  total_posts: number
  total_logins: number
}

export const statsApi = {
  track: (body: { page?: string; post_id?: string; referrer?: string }) =>
    http.post<{ ok: boolean }>('/track/view', body),
  public: (opts?: { signal?: AbortSignal }) => http.get<StatsPublic>('/stats/public', opts),
  overview: (opts?: { signal?: AbortSignal }) => http.get<StatsOverview>('/stats/overview', opts),
  trend: (days = 30, opts?: { signal?: AbortSignal }) =>
    http.get<{ days: number; items: TrendPoint[] }>(`/stats/trend?days=${days}`, opts),
  topPosts: (limit = 10, opts?: { signal?: AbortSignal }) =>
    http.get<{ items: TopPost[] }>(`/stats/top-posts?limit=${limit}`, opts),
  // 按文章 ID 精确取阅读数（作者专属）：未上榜文章显式返回 0
  postViews: (ids: string[], opts?: { signal?: AbortSignal }) =>
    http.get<{ items: { post_id: string; views: number }[] }>(
      `/stats/post-views?ids=${encodeURIComponent(ids.join(','))}`, opts),
  sources: (limit = 10, opts?: { signal?: AbortSignal }) =>
    http.get<{ items: SourceRow[] }>(`/stats/sources?limit=${limit}`, opts),
  devices: (opts?: { signal?: AbortSignal }) => http.get<{ items: DeviceRow[] }>('/stats/devices', opts),
  // 作者个人活跃度：month 形如 2026-11（缺省=当月）；非作者会 401/403，调用方需兜底
  activity: (month?: string) =>
    http.get<StatsActivity>(`/stats/activity${month ? `?month=${month}` : ''}`),
  // 近 N 个月逐日活跃（详情态热力图/连续天数），一次返回，避免前端循环 12 次
  activityRange: (months = 12, opts?: { signal?: AbortSignal }) =>
    http.get<StatsActivityRange>(`/stats/activity/range?months=${months}`, opts),
}