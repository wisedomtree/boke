import { defineStore } from 'pinia'
import { authApi, getToken, setToken, type AuthUser, type UserProfile } from '@/api/auth'
import { ApiError } from '@/api/client'
import { useUiStore } from './ui'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null as AuthUser | null,
    token: getToken(),          // 从 localStorage 恢复（client.ts 依此注入 Bearer）
    checking: false,
    gateOpen: false,            // 登录/注册浮层是否可见（未登录点击「知识库」时打开）
  }),
  getters: {
    loggedIn: (s) => !!s.user,
    isAuthor: (s) => s.user?.role === 'author',
  },
  actions: {
    async init() {
      if (!this.token || this.user) return
      this.checking = true
      try {
        this.user = await authApi.me()
        // me 完成后才确定身份 → 切到该用户的偏好桶（boke-ui.<username>）
        useUiStore().reloadForUser()
        this.applyServerHeroMusic()
      } catch {
        // 令牌失效/后端离线 → 清空，回到未登录态
        setToken(null)
        this.token = null
        this.user = null
      } finally {
        this.checking = false
      }
    },
    async login(username: string, password: string) {
      const r = await authApi.login(username, password)
      this.apply(r.token, r)
      await this.afterLogin()
    },
    async register(username: string, password: string) {
      const r = await authApi.register(username, password)
      this.apply(r.token, r)
      await this.afterLogin()
    },
    apply(token: string, user: AuthUser) {
      setToken(token)
      this.token = token
      this.user = user
    },
    // 更新自己资料（display_name/bio/avatar/avatar_style/links 部分更新；读者编辑自己资料用）：
    // 后端返回更新后的完整用户视图，整体替换本地 state 保持一致
    async updateProfile(patch: Partial<UserProfile>) {
      this.user = await authApi.updateProfile(patch)
    },
    // 登录/注册成功后：补拉完整资料（login/register 返回的是精简视图，无 profile/settings）、
    // 切到个人偏好桶、关闭浮层并进入知识库；复位初始页「已看过」标记，让刚登录时再次呈现欢迎页
    async afterLogin() {
      this.gateOpen = false
      try { this.user = await authApi.me() } catch { /* 离线时保持精简视图 */ }
      useUiStore().reloadForUser()
      this.applyServerHeroMusic()
      useUiStore().setHeroOnce(false)
      await this.enterKbIfPending()
    },
    // 服务端用户 settings 中的初始页音乐恢复：服务端为权威，覆盖本地偏好桶；
    // 走 applyServerHeroMusic（只写本地，不反向触发服务端写）
    applyServerHeroMusic() {
      const s = this.user?.settings as Record<string, unknown> | undefined
      if (s && s.heroMusic !== undefined) useUiStore().applyServerHeroMusic(s.heroMusic)
    },
    // 门禁意图：记录「用户想去知识库」，登录成功后自动进入（reader 登录则拒绝并停留博客）
    async enterKbIfPending() {
      const ui = useUiStore()
      if (!ui._pendingKb) return
      ui._pendingKb = false
      if (!this.isAuthor) {
        ui.toast('知识库仅作者可访问')
        return
      }
      ui.mode = 'kb'
      ui.layer = 'author'
    },
    // 打开登录浮层；返回 true 表示门禁已拦截（供调用方判断）。
    // 权限模型：知识库仅作者可进——访客弹登录浮层；reader 已登录则明确拒绝。
    requestKb() {
      const ui = useUiStore()
      if (this.isAuthor) return false
      if (!this.loggedIn) {
        ui._pendingKb = true
        this.gateOpen = true
      } else {
        ui.toast('知识库仅作者可访问')
      }
      return true
    },
    async logout() {
      const ui = useUiStore()
      if (this.token) {
        try { await authApi.logout() } catch { /* 后端离线也允许本地退出 */ }
      }
      ui.mode = 'blog'
      ui.layer = 'session'
      this.gateOpen = false
      setToken(null)
      this.token = null
      this.user = null
      // 身份已切回访客 → 重载访客偏好桶（boke-ui），个人偏好不再生效
      ui.reloadForUser()
    },
    // 将后端返回的鉴权错误消息归一化为可读文案
    fmtError(e: unknown): string {
      if (e instanceof ApiError) {
        if (e.status === 401) return '用户名或密码错误'
        if (e.status === 409) return '用户名已存在'
        return e.message || '请求失败'
      }
      return '网络异常，请稍后再试'
    },
  },
})