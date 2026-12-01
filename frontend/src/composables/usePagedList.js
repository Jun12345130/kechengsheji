import { computed, reactive, ref } from 'vue'

/**
 * 服务端分页列表通用逻辑：
 * - 只发服务端分页参数，不一次性拉全量
 * - 丢弃过期响应，避免乱序覆盖
 * - 处理分页越界
 */
export function usePagedList(fetcher, initialFilters = {}) {
  const rows = ref([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref(null)
  const page = ref(1)
  const pageSize = ref(20)
  const filters = reactive({ ...initialFilters })
  let requestSeq = 0

  const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))
  const isEmpty = computed(() => !loading.value && !error.value && rows.value.length === 0)

  async function load({ resetPage = false } = {}) {
    if (resetPage) page.value = 1
    const seq = ++requestSeq
    loading.value = true
    error.value = null

    const params = { page: page.value, page_size: pageSize.value }
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== '' && value !== null && value !== undefined) params[key] = value
    })

    try {
      const data = await fetcher(params)
      if (seq !== requestSeq) return
      rows.value = data?.results || []
      total.value = data?.count || 0

      // 分页越界（含筛选后 total=0 仍停留在旧页）时回到有效页
      if (rows.value.length === 0 && page.value > 1) {
        const maxPage = Math.max(1, Math.ceil(total.value / pageSize.value))
        if (page.value > maxPage) {
          page.value = maxPage
          loading.value = false
          return load()
        }
      }
    } catch (err) {
      if (seq !== requestSeq) return
      error.value = err
    } finally {
      if (seq === requestSeq) loading.value = false
    }
  }

  function onPageChange(value) {
    page.value = value
    load()
  }

  function onSizeChange(value) {
    pageSize.value = value
    page.value = 1
    load()
  }

  function resetFilters() {
    Object.keys(filters).forEach((key) => {
      filters[key] = ''
    })
    load({ resetPage: true })
  }

  return {
    rows,
    total,
    loading,
    error,
    page,
    pageSize,
    filters,
    totalPages,
    isEmpty,
    load,
    onPageChange,
    onSizeChange,
    resetFilters,
  }
}