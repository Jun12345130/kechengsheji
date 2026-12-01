import { ElMessage } from 'element-plus'

/**
 * 统一错误提示：取消的请求不提示，其余必须提示用户，禁止静默失败。
 */
export function showError(error, fallback = '操作失败') {
  if (!error) {
    ElMessage.error(fallback)
    return
  }
  if (error.isCancel) return
  ElMessage.error(error.message || fallback)
}

export function errorMessage(error, fallback = '操作失败') {
  if (!error) return fallback
  if (error.isCancel) return ''
  return error.message || fallback
}