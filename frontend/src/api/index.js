import { get, post, put, patch, del, download } from './http'

function crud(base) {
  return {
    list: (params) => get(`${base}/`, params),
    get: (id) => get(`${base}/${id}/`),
    create: (payload) => post(`${base}/`, payload),
    update: (id, payload) => put(`${base}/${id}/`, payload),
    patch: (id, payload) => patch(`${base}/${id}/`, payload),
    remove: (id, params) => del(`${base}/${id}/`, { params }),
  }
}

export const authApi = {
  login: (payload) => post('/auth/login/', payload, { skipAuth: true, skipIdempotency: true }),
  me: () => get('/auth/me/'),
  logout: () => post('/auth/logout/', null, { skipIdempotency: true }),
}

export const metaApi = {
  enums: () => get('/meta/enums/'),
  options: (params) => get('/meta/options/', params),
}

export const healthApi = {
  check: () => get('/health/'),
}

export const dataVersionApi = {
  list: (params) => get('/data-versions/', params),
  get: (id) => get(`/data-versions/${id}/`),
  create: (payload) => post('/data-versions/', payload),
  clone: (id, payload) => post(`/data-versions/${id}/clone/`, payload),
  lock: (id) => post(`/data-versions/${id}/lock/`, {}),
  freeze: (id, payload) => post(`/data-versions/${id}/freeze/`, payload || {}),
  requestUnfreeze: (id, payload) => post(`/data-versions/${id}/unfreeze-requests/`, payload),
  unfreezeRequests: (params) => get('/unfreeze-requests/', params),
  reviewUnfreeze: (id, payload) => post(`/unfreeze-requests/${id}/review/`, payload),
  remove: (id) => del(`/data-versions/${id}/`),
}

export const highSchoolApi = crud('/high-schools')
export const juniorSchoolApi = crud('/junior-schools')
export const studentApi = crud('/students')
studentApi.history = (id, params) => get(`/students/${id}/history/`, params)
export const planApi = crud('/plans')
export const qualificationApi = crud('/qualifications')
export const choiceApi = {
  ...crud('/choices'),
  bulk: (payload) => post('/choices/bulk/', payload),
}

export const importApi = {
  upload: (formData) => post('/imports/', formData, { timeout: 120000 }),
  get: (id) => get(`/imports/${id}/`),
  downloadTemplate: (entity) =>
    download(`/imports/templates/${entity}/`, {}, `template_${entity}.csv`, [
      'text/csv',
      'application/octet-stream',
    ]),
}

export const generationApi = {
  create: (payload) => post('/data-generations/', payload, { timeout: 120000 }),
  get: (id) => get(`/data-generations/${id}/`),
}

export const ruleApi = {
  current: (params) => get('/rule-configs/current/', params),
  save: (payload) => put('/rule-configs/current/', payload),
  previewTiers: (payload) => post('/rule-configs/preview-tiers/', payload),
  review: (payload) => post('/rule-configs/review/', payload),
  logs: (params) => get('/rule-configs/logs/', params),
}

export const runApi = {
  list: (params) => get('/runs/', params),
  get: (id) => get(`/runs/${id}/`),
  remove: (id, payload) => del(`/runs/${id}/`, { data: payload || {} }),
  deletionLogs: () => get('/runs/deletion-logs/'),
  create: (payload) => post('/runs/', payload),
  precheck: (id) => post(`/runs/${id}/precheck/`, {}),
  execute: (id, batch) => post(`/runs/${id}/execute/`, { batch }),
  cancel: (id) => post(`/runs/${id}/cancel/`, {}),
  progress: (id) => get(`/runs/${id}/progress/`),
  reconciliation: (id) => get(`/runs/${id}/reconciliation/`),
  balances: (id, params) => get(`/runs/${id}/balances/`, params),
  transfers: (id, params) => get(`/runs/${id}/transfers/`, params),
  events: (id, params) => get(`/runs/${id}/events/`, params),
  stats: (id) => get(`/runs/${id}/stats/`),
  exportCsv: (id, params) => download(`/runs/${id}/export/`, { format: 'csv', ...params }, `run_${id}_${params?.type || 'export'}.csv`),
  diff: (id, otherId, params) => get(`/runs/${id}/diff/${otherId}/`, params),
}

export const resultApi = {
  students: (runId, params) => get(`/runs/${runId}/results/students/`, params),
  studentDetail: (runId, studentId) => get(`/runs/${runId}/results/students/${studentId}/`),
  plans: (runId, params) => get(`/runs/${runId}/results/plans/`, params),
  planDetail: (runId, planId, params) => get(`/runs/${runId}/results/plans/${planId}/`, params),
  juniorSchool: (runId, juniorSchoolId) => get(`/runs/${runId}/results/junior-schools/${juniorSchoolId}/`),
}
