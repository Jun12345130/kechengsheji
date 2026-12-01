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
  const isOperator = computed(() => role.value === 'operator')
  const displayName = computed(() => user.value?.username || '')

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
    isOperator,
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