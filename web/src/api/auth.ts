import { http } from './client'
import type { AccountLink, AccountStyle } from './types'

export interface UserProfile {
  display_name: string
  bio: string
  avatar: string
  avatar_style: AccountStyle
  links: AccountLink[]
}

export interface AuthUser {
  id: string
  username: string
  role: 'author' | 'reader'
  created_at: string
  display_name?: string
  profile?: UserProfile
  settings?: Record<string, unknown>
}

export interface AuthResp extends AuthUser {
  token: string
}

export interface ManagedUser {
  id: string
  username: string
  role: 'author' | 'reader'
  created_at: string
  display_name: string
}

export const TOKEN_KEY = 'boke-auth-token'

export const authApi = {
  register: (username: string, password: string) =>
    http.post<AuthResp>('/auth/register', { username, password }),
  login: (username: string, password: string) =>
    http.post<AuthResp>('/auth/login', { username, password }),
  logout: () => http.post<{ ok: boolean }>('/auth/logout'),
  me: () => http.get<AuthUser>('/auth/me'),
  changePassword: (oldPassword: string, newPassword: string) =>
    http.post<{ ok: boolean }>('/auth/change-password', { old_password: oldPassword, new_password: newPassword }),
  // 自己资料部分更新（None 字段后端保持不变），返回更新后的完整用户视图
  updateProfile: (patch: Partial<UserProfile>) => http.put<AuthUser>('/auth/me/profile', patch),
  updateSettings: (settings: Record<string, unknown>) =>
    http.put<AuthUser>('/auth/me/settings', { settings }),
  // 作者用户管理（author 专属）
  listUsers: () => http.get<ManagedUser[]>('/auth/users'),
  resetUserPassword: (userId: string, newPassword: string) =>
    http.post<{ ok: boolean }>(`/auth/users/${userId}/reset-password`, { new_password: newPassword }),
  deleteUser: (userId: string) => http.del<{ ok: boolean }>(`/auth/users/${userId}`),
}

export function getToken(): string | null {
  try { return localStorage.getItem(TOKEN_KEY) } catch { return null }
}
export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch { /* ignore */ }
}