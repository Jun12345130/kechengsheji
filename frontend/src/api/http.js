import axios from 'axios'

export const TOKEN_KEY = 'gz_token'

const DEFAULT_MESSAGES = {
  400: '请求参数有误',
  401: '登录已过期，请重新登录',
  403: '无权限执行该操作',
  404: '资源不存在或已被删除',
  409: '状态冲突，请刷新后重试',
  422: '请求校验失败',
  500: '服务异常，请稍后重试',
  503: '服务暂不可用，请稍后重试',
}

export class ApiError extends Error {
  constructor(options = {}) {
    super(options.message || '请求失败')
    this.name = 'ApiError'
    this.status = options.status || 0
    this.code = options.code || 'UNKNOWN'
    this.detail = options.detail ?? null
    this.fieldErrors = options.fieldErrors || null
    this.traceId = options.traceId || null
    this.isNetwork = Boolean(options.isNetwork)
    this.isCancel = Boolean(options.isCancel)
  }

  get isUnauthorized() {
    return this.status === 401
  }

  get isPermissionDenied() {
    return this.status === 403
  }

  get isNotFound() {
    return this.status === 404
  }

  get isConflict() {
    return this.status === 409
  }

  get isValidation() {
    return this.status === 422
  }

  get isBadRequest() {
    return this.status === 400
  }

  get isServerError() {
    return this.status >= 500
  }
}

let unauthorizedHandler = null

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_KEY)
  }
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export function createIdempotencyKey() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `idem-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`
}

const service = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: { Accept: 'application/json' },
  paramsSerializer: {
    serialize(params) {
      const search = new URLSearchParams()
      Object.entries(params || {}).forEach(([key, value]) => {
        if (value === undefined || value === null || value === '') return
        if (Array.isArray(value)) {
          value.forEach((item) => {
            if (item !== undefined && item !== null && item !== '') search.append(key, item)
          })
        } else {
          search.append(key, value)
        }
      })
      return search.toString()
    },
  },
})

service.interceptors.request.use((config) => {
  const token = getToken()
  if (token && !config.skipAuth) {
    config.headers.Authorization = `Token ${token}`
  }
  const method = String(config.method || 'get').toLowerCase()
  const isWrite = ['post', 'put', 'patch', 'delete'].includes(method)
  if (isWrite && !config.skipIdempotency && !config.headers['Idempotency-Key']) {
    config.headers['Idempotency-Key'] = createIdempotencyKey()
  }
  return config
})

function defaultMessage(status) {
  return DEFAULT_MESSAGES[status] || `请求失败（HTTP ${status}）`
}

async function normalizeError(error) {
  if (error instanceof ApiError) return error

  if (axios.isCancel(error)) {
    return new ApiError({ code: 'CANCELLED', message: '请求已取消', isCancel: true })
  }

  const code = error?.code
  if (code === 'ECONNABORTED' || code === 'ETIMEDOUT') {
    return new ApiError({ code: 'TIMEOUT', message: '请求超时，请检查网络后重试', isNetwork: true })
  }

  if (!error?.response) {
    return new ApiError({ code: 'NETWORK_ERROR', message: '网络异常，请检查后端服务是否可用', isNetwork: true })
  }

  const { status, data, headers } = error.response
  const contentType = String(headers?.['content-type'] || '')

  let payload = data
  if (payload instanceof Blob) {
    try {
      const text = await payload.text()
      payload = JSON.parse(text)
    } catch {
      payload = null
    }
  } else if (typeof payload === 'string') {
    try {
      payload = JSON.parse(payload)
    } catch {
      payload = null
    }
  }

  // 后端返回 HTML 错误页或非 JSON 内容时，按非 JSON 错误处理
  if (!payload || typeof payload !== 'object' || contentType.includes('text/html')) {
    return new ApiError({
      status,
      code: `HTTP_${status}`,
      message: defaultMessage(status),
    })
  }

  return new ApiError({
    status,
    code: payload.code || `HTTP_${status}`,
    message: payload.message || defaultMessage(status),
    detail: payload.detail,
    fieldErrors: payload.field_errors,
    traceId: payload.trace_id,
  })
}

service.interceptors.response.use(
  (response) => response,
  async (error) => {
    const apiError = await normalizeError(error)
    const config = error?.config || {}
    if (apiError.isUnauthorized && !config.skipAuthRedirect && !config.skipAuth) {
      if (typeof unauthorizedHandler === 'function') unauthorizedHandler()
    }
    return Promise.reject(apiError)
  },
)

export function get(url, params, config = {}) {
  return service.request({ method: 'get', url, params, ...config }).then((res) => res.data)
}

export function post(url, data, config = {}) {
  return service.request({ method: 'post', url, data, ...config }).then((res) => res.data)
}

export function put(url, data, config = {}) {
  return service.request({ method: 'put', url, data, ...config }).then((res) => res.data)
}

export function patch(url, data, config = {}) {
  return service.request({ method: 'patch', url, data, ...config }).then((res) => res.data)
}

export function del(url, config = {}) {
  return service.request({ method: 'delete', url, ...config }).then((res) => res.data)
}

function parseFilename(headers, fallback) {
  const disposition = headers?.['content-disposition'] || ''
  if (!disposition) return fallback
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf8Match) {
    try {
      return decodeURIComponent(utf8Match[1])
    } catch {
      return fallback
    }
  }
  const match = disposition.match(/filename="?([^";]+)"?/i)
  return match ? match[1] : fallback
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

/**
 * 下载文件：只接受 CSV（或二进制八位组），
 * 若返回 JSON/HTML 错误体，必须抛错而不是保存成 .csv。
 * 模板下载可通过 allowedTypes 放宽为 Excel 类型。
 */
export async function download(url, params, fallbackName = 'export.csv', allowedTypes = null) {
  let response
  try {
    response = await service.get(url, { params, responseType: 'blob', timeout: 60000 })
  } catch (error) {
    throw await normalizeError(error)
  }

  const contentType = String(response.headers?.['content-type'] || '')
  const blob = response.data
  const accepted = allowedTypes
    ? allowedTypes.some((type) => contentType.includes(type))
    : contentType.includes('text/csv') || contentType.includes('application/octet-stream')

  if (!accepted) {
    let message = '服务器返回的不是 CSV 文件，已取消下载'
    let code = 'INVALID_FILE_TYPE'
    try {
      const text = await blob.text()
      const payload = JSON.parse(text)
      message = payload?.message || message
      code = payload?.code || code
    } catch {
      // 保持默认提示
    }
    throw new ApiError({ status: response.status, code, message })
  }

  const filename = parseFilename(response.headers, fallbackName)
  saveBlob(blob, filename)
  return { filename }
}

export default service