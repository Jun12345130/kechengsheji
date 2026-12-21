import { ref } from 'vue'
import { defineStore } from 'pinia'
import { ElMessage } from 'element-plus'

import { metaApi } from '@/api'

// 契约规定的兜底枚举：后端 /api/meta/enums/ 可覆盖，但任何情况下都要能展示
const FALLBACK_ENUMS = {
  batch: [
    { value: 1, label: '第一批' },
    { value: 2, label: '第二批' },
    { value: 3, label: '第三批' },
    { value: 4, label: '第四批' },
  ],
  category: [
    { value: 'self_recruit', label: '自主招生' },
    { value: 'quota', label: '名额分配' },
    { value: 'unified', label: '统招' },
  ],
  school_type: [
    { value: 'batch3', label: '第三批高中' },
    { value: 'batch4', label: '第四批高中' },
  ],
  data_version_status: [
    { value: 'draft', label: '草稿' },
    { value: 'locked', label: '已锁定' },
  ],
  run_status: [
    { value: 'draft', label: '未预检' },
    { value: 'validating', label: '预检中' },
    { value: 'ready', label: '可执行' },
    { value: 'queued', label: '排队中' },
    { value: 'running', label: '执行中' },
    { value: 'succeeded', label: '成功' },
    { value: 'failed', label: '失败' },
    { value: 'cancelled', label: '已取消' },
  ],
  batch_status: [
    { value: 'pending', label: '未开始' },
    { value: 'running', label: '进行中' },
    { value: 'completed', label: '已完成' },
    { value: 'failed', label: '失败' },
  ],
  choice_status: [
    { value: 'admitted', label: '该志愿录取' },
    { value: 'not_admitted', label: '该志愿未录取' },
    { value: 'not_reached', label: '未轮到该志愿' },
    { value: 'invalid', label: '无效志愿' },
  ],
  reason_code: [
    { value: 'BELOW_CITY_CONTROL_LINE', label: '低于全市公办高中最低控制线' },
    { value: 'BELOW_PLAN_CONTROL_LINE', label: '低于该计划控制线' },
    { value: 'QUALIFICATION_MISSING', label: '不具备自主招生资格' },
    { value: 'NOT_IN_QUALIFICATION_LIST', label: '不在该校资格名单内' },
    { value: 'QUOTA_NOT_OWNED', label: '不属于该初中获得的名额' },
    { value: 'QUOTA_EXHAUSTED', label: '所属初中名额已用完' },
    { value: 'PLAN_FULL', label: '计划已满' },
    { value: 'NOT_SELECTED', label: '同轮次排序未入围' },
    { value: 'ADMITTED_IN_PREVIOUS_BATCH', label: '前一批次已录取' },
    { value: 'ADMITTED_BY_PRIOR_CHOICE', label: '前序志愿已录取' },
    { value: 'INVALID_CHOICE', label: '志愿为空、重复或不属于该批次' },
    { value: 'INVALID_PLAN', label: '计划不存在或不适用于该考生' },
    { value: 'NO_CHOICE', label: '未填报该批次志愿' },
    { value: 'UNKNOWN', label: '原因待确认' },
  ],
  event_type: [
    { value: 'batch_start', label: '批次开始' },
    { value: 'admit', label: '录取' },
    { value: 'reject', label: '拒绝' },
    { value: 'skip', label: '跳过' },
    { value: 'transfer', label: '结转' },
    { value: 'batch_end', label: '批次结束' },
  ],
  event_result: [
    { value: 'success', label: '成功' },
    { value: 'failed', label: '失败' },
    { value: 'skipped', label: '跳过' },
  ],
  import_status: [
    { value: 'validated', label: '仅校验' },
    { value: 'success', label: '全部成功' },
    { value: 'partial_success', label: '部分成功' },
    { value: 'failed', label: '全部失败' },
  ],
  precheck_severity: [
    { value: 'error', label: '错误' },
    { value: 'warning', label: '警告' },
  ],
  precheck_code: [
    { value: 'DUPLICATE_STUDENT_NO', label: '考生编号重复' },
    { value: 'INVALID_SCORE', label: '总分超出合法范围' },
    { value: 'DUPLICATE_TIE_BREAK', label: '同一总分内同分序号重复' },
    { value: 'DUPLICATE_CHOICE', label: '同一考生同批次志愿序号重复' },
    { value: 'INVALID_CHOICE_BATCH', label: '志愿批次与计划批次不一致' },
    { value: 'INVALID_PLAN', label: '计划不存在或已停用' },
    { value: 'QUOTA_PLAN_MISSING_JUNIOR', label: '名额分配计划缺少初中' },
    { value: 'PLAN_QUOTA_NEGATIVE', label: '计划数为负数' },
    { value: 'TIER_LINE_INVALID', label: '梯度线参数不合法' },
    { value: 'QUALIFICATION_MISSING', label: '有自招志愿但无资格' },
    { value: 'STUDENT_WITHOUT_CHOICE', label: '考生未填任何志愿' },
  ],
  qualification_status: [
    { value: 'valid', label: '有效' },
    { value: 'invalid', label: '无效' },
  ],
  role: [
    { value: 'admin', label: '超级管理员' },
    { value: 'viewer', label: '只读管理员' },
    { value: 'data_admin', label: '数据管理员' },
    { value: 'rule_manager', label: '梯度/规则管理员' },
    { value: 'run_manager', label: '投档管理员' },
  ],
  rule_approval_status: [
    { value: 'approved', label: '已审批生效' },
    { value: 'pending', label: '待超级管理员审批' },
    { value: 'rejected', label: '已驳回' },
    { value: 'missing', label: '未设置' },
  ],
  rule_log_action: [
    { value: 'save', label: '管理员直接保存' },
    { value: 'submit', label: '规则管理员提交审批' },
    { value: 'approve', label: '审批通过' },
    { value: 'reject', label: '审批驳回' },
  ],
  unfreeze_status: [
    { value: 'pending', label: '待审批' },
    { value: 'approved', label: '已批准' },
    { value: 'rejected', label: '已驳回' },
  ],
  plan_status: [
    { value: 'active', label: '启用' },
    { value: 'inactive', label: '停用' },
  ],
}

function cloneFallback() {
  return Object.fromEntries(Object.entries(FALLBACK_ENUMS).map(([key, list]) => [key, [...list]]))
}

export const useMetaStore = defineStore('meta', () => {
  const enums = ref(cloneFallback())
  const enumsLoaded = ref(false)
  const enumsError = ref(null)
  const options = ref({ high_schools: [], junior_schools: [], plans: [] })
  const optionsLoading = ref(false)
  const optionsError = ref(null)
  let enumsPromise = null
  let warnedFallback = false

  async function loadEnums(force = false) {
    if (enumsLoaded.value && !force) return enums.value
    if (enumsPromise && !force) return enumsPromise
    enumsPromise = metaApi
      .enums()
      .then((data) => {
        const merged = cloneFallback()
        Object.entries(data || {}).forEach(([group, list]) => {
          if (Array.isArray(list) && list.length > 0) merged[group] = list
        })
        enums.value = merged
        enumsLoaded.value = true
        enumsError.value = null
        return merged
      })
      .catch((error) => {
        enumsError.value = error
        enums.value = cloneFallback()
        if (!warnedFallback) {
          warnedFallback = true
          ElMessage.warning('枚举字典加载失败，已使用内置兜底文案')
        }
        return enums.value
      })
      .finally(() => {
        enumsPromise = null
      })
    return enumsPromise
  }

  function labelOf(group, value) {
    if (value === null || value === undefined || value === '') return '—'
    const list = enums.value[group] || []
    const found = list.find((item) => String(item.value) === String(value))
    if (found) return found.label
    return `${value}（未知值）`
  }

  function tagTypeOf(group, value) {
    const map = {
      run_status: {
        draft: 'info',
        validating: 'warning',
        ready: 'primary',
        queued: 'warning',
        running: 'warning',
        succeeded: 'success',
        failed: 'danger',
        cancelled: 'info',
      },
      batch_status: { pending: 'info', running: 'warning', completed: 'success', failed: 'danger' },
      data_version_status: { draft: 'warning', locked: 'info' },
      choice_status: { admitted: 'success', not_admitted: 'danger', not_reached: 'info', invalid: 'danger' },
      import_status: { validated: 'info', success: 'success', partial_success: 'warning', failed: 'danger' },
      precheck_severity: { error: 'danger', warning: 'warning' },
      rule_approval_status: {
        approved: 'success',
        pending: 'warning',
        rejected: 'danger',
        missing: 'info',
      },
      unfreeze_status: { pending: 'warning', approved: 'success', rejected: 'danger' },
      role: {
        admin: 'danger',
        data_admin: 'primary',
        rule_manager: 'warning',
        run_manager: 'success',
        viewer: 'info',
      },
    }
    return map[group]?.[value] || 'info'
  }

  async function loadOptions(params = {}) {
    optionsLoading.value = true
    optionsError.value = null
    try {
      const data = await metaApi.options(params)
      options.value = {
        high_schools: data?.high_schools || [],
        junior_schools: data?.junior_schools || [],
        plans: data?.plans || [],
      }
      return options.value
    } catch (error) {
      optionsError.value = error
      throw error
    } finally {
      optionsLoading.value = false
    }
  }

  function findOptionName(group, id) {
    if (id === null || id === undefined) return '—'
    const found = (options.value[group] || []).find((item) => String(item.id) === String(id))
    return found?.name || found?.label || `#${id}`
  }

  return {
    enums,
    enumsLoaded,
    enumsError,
    options,
    optionsLoading,
    optionsError,
    loadEnums,
    labelOf,
    tagTypeOf,
    loadOptions,
    findOptionName,
  }
})
