import { defineStore } from 'pinia'
import { accountApi } from '@/api/account'
import { authApi } from '@/api/auth'
import { ApiError } from '@/api/client'
import { useUiStore } from './ui'
import type { AccountLink, AccountStyle, AccountOut } from '@/api/types'

export const useAccountStore = defineStore('account', {
  state: () => ({
    data: null as AccountOut | null,
    username: '' as string,
    role: 'reader' as 'author' | 'reader',
    loading: false,
    saving: false,
  }),
  getters: {
    ready: (s) => !!s.data,
    avatarUrl: (s) => (s.data?.avatar ? s.data.avatar : ''),
    hasAvatar: (s) => !!s.data?.avatar,
    links: (s) => (s.data?.links || []) as AccountLink[],
  },
  actions: {
    async load() {
      if (this.loading) return
      this.loading = true
      try {
        this.data = await accountApi.get()
        try {
          const me = await authApi.me()
          this.username = me.username
          this.role = me.role
        } catch { /* 匿名访客：仅读账号展示 */ }
      } catch { /* 后端离线时保持现状 */ }
      finally { this.loading = false }
    },
    privatePayload() {
      const d = this.data!
      return {
        name: d.name,
        bio: d.bio,
        avatar: d.avatar,
        avatar_style: (d.avatar_style || 'ring') as AccountStyle,
        links: (d.links || []) as AccountLink[],
      }
    },
    async save(): Promise<boolean> {
      if (!this.data || this.saving) return false
      this.saving = true
      try {
        this.data = await accountApi.save(this.privatePayload())
        return true
      } catch (e) {
        // 401 由全局钩子引导登录；其它错误透出服务端真实原因
        if (!(e instanceof ApiError && e.status === 401)) useUiStore().toast(e instanceof ApiError ? e.message : '保存失败，请重试')
        return false
      } finally { this.saving = false }
    },
    async uploadAvatar(file: File | Blob): Promise<boolean> {
      if (!this.data) return false
      try {
        const { url } = await accountApi.uploadAvatar(file)
        this.data.avatar = url
        this.data = await accountApi.save(this.privatePayload())
        return true
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 401)) useUiStore().toast(e instanceof ApiError ? e.message : '头像上传失败，请重试')
        return false
      }
    },
  },
})