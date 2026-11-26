// 评论管理接口（作者专属）：审核队列 / 批量操作 / 屏蔽词（设计 §4.8、§7.2）。
import { http } from './client'
import type { CommentItem, CommentPage } from './interactions'

export type ModerateAction = 'approve' | 'reject' | 'hide' | 'restore' | 'delete'

export interface CommentStats {
  pending: number
  published: number
  rejected: number
  hidden: number
  deleted: number
  flagged_pending: number
  total: number
}

export interface BannedWord {
  id: string
  word: string
  action: 'flag' | 'block'
  note?: string
  created_at?: string
}

export const commentsAdminApi = {
  list: (p: { status?: string; flagged?: boolean; post_id?: string; q?: string; page?: number; page_size?: number } = {}) =>
    http.get<CommentPage>(`/admin/comments${http.qs(p as Record<string, unknown>)}`),
  stats: () => http.get<CommentStats>('/admin/comments/stats'),
  moderate: (cid: string, action: ModerateAction, note = '') =>
    http.post<CommentItem>(`/admin/comments/${cid}/moderate`, { action, note }),
  bulkModerate: (ids: string[], action: ModerateAction, note = '') =>
    http.post<{ ok: number; failed: string[] }>('/admin/comments/bulk-moderate', { ids, action, note }),
  bannedWords: () => http.get<BannedWord[]>('/admin/banned-words'),
  addWord: (body: { word: string; action: 'flag' | 'block'; note?: string }) =>
    http.post<BannedWord>('/admin/banned-words', body),
  updateWord: (id: string, body: { word: string; action: 'flag' | 'block'; note?: string }) =>
    http.put<BannedWord>(`/admin/banned-words/${id}`, body),
  deleteWord: (id: string) => http.del<void>(`/admin/banned-words/${id}`),
}