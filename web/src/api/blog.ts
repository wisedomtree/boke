import { http } from './client'
import type { BlogListResp, BlogMeta, BlogPost } from './types'

export const blogApi = {
  meta: () => http.get<BlogMeta>('/blog/meta'),
  posts: (p: { content_type?: string; category?: string; tag?: string; q?: string; page?: number; page_size?: number }) =>
    http.get<BlogListResp>(`/blog/posts${http.qs(p as Record<string, unknown>)}`),
  post: (id: string) => http.get<BlogPost>(`/blog/posts/${id}`),
}