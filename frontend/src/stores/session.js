import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { authApi } from '@/api'
import { TOKEN_KEY, clearToken, getToken, setToken } from '@/api/http'

export const useSessionStore = defineStore('session', () => {
  const token = ref(getToken())
  const user = ref(null)
  const loginLoading = ref(false)
  let mePromise = null

  const isAuthenticated = computed(() => Boolean(token.value))
  const role = computed(() => user.value?.role || '')
  const roleLabel = computed(() => user.value?.role_label || '')
  const permissions = computed(() => user.value?.permissions || {})
  const displayName = computed(() => user.value?.username || '')
  const isAdmin = computed(() => role.value === 'admin')
  const isViewer = computed(() => role.value === 'viewer')
  const isDataAdmin = computed(() => role.value === 'data_admin')
  const isRuleManager = computed(() => role.value === 'rule_manager')
  const isRunManager = computed(() => role.value === 'run_manager')
  // 兼容旧命名：新角色体系下“操作”拆成数据/规则/投档三类，不再有单一 operator。
  const isOperator = computed(() => Boolean(permissions.value?.can_manage_runs))

  function can(permission) {
    return Boolean(permissions.value?.[permission])
  }

  function hasAnyRole(roles) {
    return roles.includes(role.value)
  }

  function applyToken(value) {
    token.value = value || ''
    setToken(value || '')
  }

  function clearSession() {
    applyToken('')
    user.value = null
    mePromise = null
  }

  async function login(username, password) {
    loginLoading.value = true
    try {
      const data = await authApi.login({ username, password })
      applyToken(data.token)
      user.value = data.user
      return data.user
    } finally {
      loginLoading.value = false
    }
  }

  async function fetchMe(force = false) {
    if (!token.value) return null
    if (user.value && !force) return user.value
    if (mePromise) return mePromise
    mePromise = authApi
      .me()
      .then((data) => {
        user.value = data
        return data
      })
      .catch((error) => {
        if (error?.isUnauthorized) clearSession()
        throw error
      })
      .finally(() => {
        mePromise = null
      })
    return mePromise
  }

  async function logout() {
    try {
      await authApi.logout()
    } catch {
      // 登出失败也清理本地登录态，避免卡在已登录界面
    } finally {
      clearSession()
    }
  }

  return {
    token,
    user,
    role,
    roleLabel,
    permissions,
    isOperator,
    isAdmin,
    isViewer,
    isDataAdmin,
    isRuleManager,
    isRunManager,
    can,
    hasAnyRole,
    displayName,
    isAuthenticated,
    loginLoading,
    login,
    fetchMe,
    logout,
    clearSession,
  }
})

export { TOKEN_KEY }
