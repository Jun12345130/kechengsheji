import { computed, ref } from 'vue'

import { runApi } from '@/api'

/**
 * 结果页/统计页统一对账门禁：
 * 展示前必须调用 /reconciliation/，passed=false 或请求失败时都不展示结果。
 */
export function useReconciliationGate(runIdRef) {
  const loading = ref(false)
  const error = ref(null)
  const report = ref(null)

  const passed = computed(() => report.value?.passed === true)
  const blocked = computed(() => report.value?.passed === false)

  async function check() {
    const runId = runIdRef.value
    if (!runId) return
    loading.value = true
    error.value = null
    report.value = null
    try {
      report.value = await runApi.reconciliation(runId)
    } catch (err) {
      error.value = err
    } finally {
      loading.value = false
    }
  }

  return { loading, error, report, passed, blocked, check }
}