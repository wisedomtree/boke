import { http } from './client'
import type { BlogListResp, BlogMeta, BlogPost, BlogStats } from './types'

export const blogApi = {
  meta: () => http.get<BlogMeta>('/blog/meta'),
  stats: (opts?: { signal?: AbortSignal }) => http.get<BlogStats>('/blog/stats', opts),
  posts: (p: { content_type?: string; category?: string; tag?: string; q?: string; page?: number; page_size?: number }, opts?: { signal?: AbortSignal }) =>
    http.get<BlogListResp>(`/blog/posts${http.qs(p as Record<string, unknown>)}`, opts),
  post: (id: string, opts?: { signal?: AbortSignal }) => http.get<BlogPost>(`/blog/posts/${id}`, opts),
}