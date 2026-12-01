import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { runApi } from '@/api'

const TERMINAL_STATUSES = new Set(['succeeded', 'failed', 'cancelled'])
// ready 表示运行空闲（例如按批执行时某批已完成，等待下一批），继续轮询没有意义
const STOP_STATUSES = new Set([...TERMINAL_STATUSES, 'ready'])
const POLL_INTERVAL = 900

/**
 * 运行进度轮询：
 * - 页面隐藏暂停，恢复可见继续
 * - 终态停止
 * - 切换 run_id / 组件卸载停止
 * - 用序号丢弃乱序旧响应
 */
export function useRunPolling(runIdRef) {
  const progress = ref(null)
  const polling = ref(false)
  const pollError = ref(null)

  let timer = null
  let active = false
  let inFlight = false
  let requestSeq = 0
  let appliedSeq = 0

  function clearTimer() {
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  function schedule(delay = POLL_INTERVAL) {
    if (!active) return
    clearTimer()
    timer = setTimeout(tick, delay)
  }

  async function tick() {
    timer = null
    if (!active) return
    if (inFlight) {
      // 上一次请求尚未结束（例如切换运行后），稍后重试，避免轮询卡死
      schedule(50)
      return
    }
    const runId = runIdRef.value
    if (!runId) return

    const seq = ++requestSeq
    inFlight = true
    try {
      const data = await runApi.progress(runId)
      // 旧响应（乱序或已切换运行）直接丢弃，避免跨 run_id 串数据
      if (!active || seq <= appliedSeq || String(runIdRef.value) !== String(runId)) return
      appliedSeq = seq
      progress.value = data
      pollError.value = null
      if (STOP_STATUSES.has(data?.status)) {
        stop()
      } else {
        schedule()
      }
    } catch (error) {
      if (!active || String(runIdRef.value) !== String(runId)) return
      pollError.value = error
      if (error?.isNotFound) {
        stop()
      } else {
        // 保留错误与重试入口，停止自动轮询直至用户重试
        polling.value = false
        clearTimer()
      }
    } finally {
      inFlight = false
    }
  }

  function start() {
    if (active && polling.value) return
    active = true
    polling.value = true
    pollError.value = null
    appliedSeq = requestSeq
    clearTimer()
    tick()
  }

  function stop() {
    active = false
    polling.value = false
    clearTimer()
  }

  function retry() {
    if (!active) {
      start()
      return
    }
    pollError.value = null
    polling.value = true
    clearTimer()
    schedule(0)
  }

  function handleVisibility() {
    if (!active) return
    if (document.hidden) {
      polling.value = false
      clearTimer()
    } else {
      polling.value = true
      if (!timer && !inFlight) schedule(0)
    }
  }

  onMounted(() => {
    document.addEventListener('visibilitychange', handleVisibility)
  })

  onBeforeUnmount(() => {
    stop()
    document.removeEventListener('visibilitychange', handleVisibility)
  })

  watch(
    runIdRef,
    () => {
      stop()
      progress.value = null
      pollError.value = null
      requestSeq = 0
      appliedSeq = 0
    },
    { flush: 'sync' },
  )

  return { progress, polling, pollError, start, stop, retry }
}