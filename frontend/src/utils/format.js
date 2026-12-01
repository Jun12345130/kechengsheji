// 展示层格式化工具：只做展示，不做任何业务计算

export function isNil(value) {
  return value === null || value === undefined
}

export function formatDateTime(value) {
  if (isNil(value) || value === '') return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

export function formatDate(value) {
  if (isNil(value) || value === '') return '—'
  return formatDateTime(value).slice(0, 10)
}

// null 与 0 必须区分：null 显示占位符，0 正常显示
export function displayValue(value, placeholder = '—') {
  if (isNil(value) || value === '') return placeholder
  return value
}

// 分数、名额等“无数据”场景统一显示“无”，避免把 null 显示成 0
export function displayNoneIfNil(value) {
  if (isNil(value)) return '无'
  return value
}

export function formatPercent(rate) {
  if (isNil(rate)) return '—'
  const num = Number(rate)
  if (Number.isNaN(num)) return '—'
  return `${(num * 100).toFixed(1)}%`
}

export function formatNumber(value) {
  if (isNil(value)) return '—'
  const num = Number(value)
  if (Number.isNaN(num)) return String(value)
  return num.toLocaleString('zh-CN')
}