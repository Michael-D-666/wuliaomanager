import { defineStore } from 'pinia'
import { authApi } from '@/api'
import { clearToken, getToken, setToken } from '@/api/http'

export const ROLE_LABELS = {
  employee: '普通员工',
  pm: '项目 PM',
  admin: '系统管理员'
}

// PM 登录后直接落在成员看板：先看人手里押了什么，再看项目汇总
export const HOME_BY_ROLE = {
  admin: '/dashboard/global',
  pm: '/dashboard/members',
  employee: '/dashboard/personal'
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: getToken() || '',
    user: null,
    loaded: false,
    loginAt: 0
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.token),
    role: (state) => (state.user && state.user.role) || 'employee',
    roles(state) {
      if (!state.user) return []
      const list = state.user.roles || [state.user.role]
      return (Array.isArray(list) ? list : [list]).filter(Boolean)
    },
    isAdmin() {
      return this.roles.includes('admin')
    },
    isPm() {
      return this.roles.includes('pm') || this.roles.includes('admin')
    },
    displayName: (state) =>
      (state.user && (state.user.name || state.user.username)) || '未登录',
    roleLabel(state) {
      const role = (state.user && state.user.role) || 'employee'
      return (state.user && state.user.role_label) || ROLE_LABELS[role] || role
    },
    deptName: (state) => (state.user && (state.user.dept_name || state.user.department)) || '',
    homePath() {
      const role = this.roles.includes('admin') ? 'admin' : this.roles.includes('pm') ? 'pm' : 'employee'
      return HOME_BY_ROLE[role]
    }
  },
  actions: {
    setSession(token) {
      this.token = token || ''
      setToken(this.token)
      this.loginAt = Date.now()
    },
    async login(payload) {
      const data = await authApi.login(payload)
      const token = data && (data.token || data.access_token || data.accessToken)
      if (!token) throw new Error('登录响应缺少 token')
      this.setSession(token)
      const user = data && (data.user || data.profile)
      if (user) {
        this.user = user
        this.loaded = true
      } else {
        await this.fetchUser(true)
      }
      return this.user
    },
    async fetchUser(force = false) {
      if (!this.token) return null
      if (this.loaded && this.user && !force) return this.user
      const data = await authApi.me()
      this.user = data && data.user ? data.user : data
      this.loaded = Boolean(this.user)
      return this.user
    },
    async ensure() {
      if (!this.token) return false
      if (this.loaded && this.user) return true
      try {
        await this.fetchUser(true)
        return Boolean(this.user)
      } catch (err) {
        this.clear()
        throw err
      }
    },
    async logout() {
      try {
        await authApi.logout()
      } catch (err) {
        /* 忽略退出接口异常，本地状态照常清理 */
      }
      this.clear()
    },
    clear() {
      clearToken()
      this.token = ''
      this.user = null
      this.loaded = false
    },
    hasRole(roles) {
      if (!roles || !roles.length) return true
      return this.roles.some((r) => roles.includes(r))
    }
  }
})
