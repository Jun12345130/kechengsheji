import { ref } from 'vue'
import { defineStore } from 'pinia'

import { dataVersionApi } from '@/api'

const STORAGE_KEY = 'gz_data_version_id'

export const useAppStore = defineStore('app', () => {
  const storedId = Number(localStorage.getItem(STORAGE_KEY))
  const currentDataVersionId = ref(Number.isFinite(storedId) && storedId > 0 ? storedId : null)
  const currentDataVersion = ref(null)
  const loading = ref(false)
  const loadError = ref(null)
  // 导入/生成/复制版本后自增，基础数据页据此刷新
  const refreshKey = ref(0)

  function persist(id) {
    currentDataVersionId.value = id || null
    if (id) {
      localStorage.setItem(STORAGE_KEY, String(id))
    } else {
      localStorage.removeItem(STORAGE_KEY)
    }
  }

  async function setCurrentVersion(id, fallback = null) {
    persist(id)
    currentDataVersion.value = fallback || null
    if (id) await loadCurrentVersion(fallback)
  }

  async function loadCurrentVersion(fallback = null) {
    if (!currentDataVersionId.value) {
      currentDataVersion.value = null
      return null
    }
    loading.value = true
    loadError.value = null
    try {
      const data = await dataVersionApi.get(currentDataVersionId.value)
      currentDataVersion.value = data
      return data
    } catch (error) {
      // 规则管理员只能拿到列表里的裁剪字段（没有版本详情权限），回退到列表项。
      if (fallback) {
        currentDataVersion.value = fallback
        loadError.value = null
        return fallback
      }
      if (error?.isNotFound) {
        persist(null)
        currentDataVersion.value = null
      } else {
        loadError.value = error
      }
      throw error
    } finally {
      loading.value = false
    }
  }

  function bumpRefresh() {
    refreshKey.value += 1
  }

  return {
    currentDataVersionId,
    currentDataVersion,
    loading,
    loadError,
    refreshKey,
    setCurrentVersion,
    loadCurrentVersion,
    bumpRefresh,
  }
})
