// 互动接口：评论（两层结构）/ 回复 / 点赞 / 互动计数（设计 §7.2）。
import { http } from './client'

export type CommentStatus = 'pending' | 'published' | 'rejected' | 'hidden' | 'deleted'

export interface CommentUser {
  id: string
  name: string
  avatar: string
  by_author: boolean
}

export interface CommentItem {
  id: string
  post_id: string
  parent_id: string | null
  root_id: string
  status: CommentStatus
  deleted: boolean
  content: string | null
  user: CommentUser
  mine: boolean
  edited_at: string | null
  created_at: string
  // 列表附加
  reply_count?: number
  replies?: CommentItem[]
  reply_to?: string | null
  // 仅本人/作者可见
  flagged?: boolean
  flag_words?: string[]
  review_note?: string | null
  // 我的评论附加
  post_title?: string
}

export interface CommentPage {
  items: CommentItem[]
  total: number
  page: number
  page_size: number
}

export interface InteractionCount {
  likes: number
  comments: number
  liked: boolean
}

export const interactionsApi = {
  comments: (postId: string, p: { page?: number; page_size?: number; sort?: 'new' | 'old' } = {}) =>
    http.get<CommentPage>(`/posts/${postId}/comments${http.qs(p as Record<string, unknown>)}`),
  replies: (rootId: string, p: { page?: number; page_size?: number } = {}) =>
    http.get<CommentPage>(`/comments/${rootId}/replies${http.qs(p as Record<string, unknown>)}`),
  create: (postId: string, content: string, parentId?: string | null) =>
    http.post<CommentItem>(`/posts/${postId}/comments`, { content, parent_id: parentId ?? null }),
  edit: (cid: string, content: string) =>
    http.put<CommentItem>(`/comments/${cid}`, { content }),
  remove: (cid: string) => http.del<void>(`/comments/${cid}`),
  mine: (p: { page?: number; page_size?: number } = {}) =>
    http.get<CommentPage>(`/comments/mine${http.qs(p as Record<string, unknown>)}`),
  like: (postId: string) => http.post<{ likes: number; liked: boolean }>(`/posts/${postId}/like`),
  unlike: (postId: string) => http.del<{ likes: number; liked: boolean }>(`/posts/${postId}/like`),
  interactions: (postId: string) => http.get<InteractionCount>(`/posts/${postId}/interactions`),
  // 列表页批量计数：一次取回，防逐篇请求造成 N+1（上限 50）
  interactionsBatch: (ids: string[]) =>
    http.get<{ items: Record<string, InteractionCount> }>(`/posts/interactions?ids=${ids.join(',')}`),
}