<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { studentApi } from '@/api'
import { getEntityConfig } from '@/config/baseEntities'
import { usePagedList } from '@/composables/usePagedList'
import { useAppStore } from '@/stores/app'
import { useMetaStore } from '@/stores/meta'
import { useSessionStore } from '@/stores/session'
import { displayNoneIfNil, displayValue, formatDateTime } from '@/utils/format'
import { showError } from '@/utils/feedback'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'

const route = useRoute()
const router = useRouter()
const entity = route.params.entity
const config = getEntityConfig(entity)

const app = useAppStore()
const meta = useMetaStore()
const session = useSessionStore()
const isStudent = entity === 'students'

const initialFilters = { ordering: config.defaultOrdering, data_version_id: app.currentDataVersionId || '' }
config.filters.forEach((field) => {
  initialFilters[field.prop] = field.type === 'number' ? null : ''
})
// 其它页面可带业务键筛选跳入（例：志愿页「计划」列 → 招生计划页自动按 批次/高中/类别/初中 筛好）
config.filters.forEach((field) => {
  const raw = route.query[field.prop]
  if (raw === undefined || raw === null || raw === '') return
  const value = Array.isArray(raw) ? raw[0] : raw
  const numeric = field.type === 'number' || field.prop === 'batch' || field.prop.endsWith('_id')
  const num = Number(value)
  initialFilters[field.prop] = numeric && Number.isFinite(num) ? num : value
})

const { rows, total, loading, error, page, pageSize, filters, load, onPageChange, onSizeChange } = usePagedList(
  config.api.list,
  initialFilters,
)

const locked = computed(() => app.currentDataVersion?.status === 'locked')
const frozen = computed(() => Boolean(app.currentDataVersion?.data_frozen))
const canWrite = computed(() => session.can('can_write_basic_data'))
const readonly = computed(() => !canWrite.value || locked.value || frozen.value)
const readonlyTip = computed(() => {
  if (!canWrite.value) return '当前角色不能修改基础数据'
  if (locked.value) return '当前数据版本已锁定，请复制新版本'
  if (frozen.value) return '数据已冻结，请先申请解冻并经管理员审批'
  return ''
})

const optionsError = ref(null)
const studentOptions = ref([])
const studentLoading = ref(false)

const dialog = reactive({ visible: false, mode: 'create', saving: false, rowId: null })
const formRef = ref(null)
const form = reactive({})
const changeReason = ref('')
const fieldErrors = ref({})
const deletingId = ref(null)

const historyDialog = reactive({
  visible: false,
  loading: false,
  row: null,
  rows: [],
  total: 0,
  error: null,
})

const planSelectOptions = computed(() => {
  const all = meta.options.plans || []
  if (!form.batch) return all
  return all.filter((item) => String(item.batch) === String(form.batch))
})

const formRules = computed(() => {
  const map = {}
  config.fields.forEach((field) => {
    const rules = []
    if (field.required) {
      rules.push({
        required: true,
        message: `请填写${field.label}`,
        trigger: ['select', 'switch'].includes(field.type) ? 'change' : 'blur',
      })
    }
    if (field.requiredWhen) {
      rules.push({
        validator: (rule, value, callback) => {
          if (field.requiredWhen(form) && (value === null || value === undefined || value === '')) {
            callback(new Error(`请选择${field.label}`))
            return
          }
          callback()
        },
        trigger: 'change',
      })
    }
    if (field.type === 'number') {
      rules.push({
        validator: (rule, value, callback) => {
          if (value === null || value === undefined || value === '') {
            callback()
            return
          }
          const num = Number(value)
          if (Number.isNaN(num)) {
            callback(new Error('请输入数字'))
            return
          }
          if (field.min !== undefined && num < field.min) {
            callback(new Error(`不能小于 ${field.min}`))
            return
          }
          if (field.max !== undefined && num > field.max) {
            callback(new Error(`不能大于 ${field.max}`))
            return
          }
          callback()
        },
        trigger: 'blur',
      })
    }
    map[field.prop] = rules
  })
  return map
})

onMounted(() => {
  // 从其它页“带业务键”跳入的筛选已写入 filters，清掉地址栏查询串，避免刷新后又被套上一次旧筛选
  if (Object.keys(route.query).length) window.history.replaceState({}, '', window.location.pathname)
  loadOptionsSafe()
  load()
})

watch(
  () => app.refreshKey,
  () => {
    loadOptionsSafe()
    load()
  },
)

watch(
  () => app.currentDataVersionId,
  (versionId) => {
    // 列表必须跟随顶部所选版本，否则后端会回退到“最新版本”（跨版本串数据）。
    filters.data_version_id = versionId || ''
    loadOptionsSafe()
    load({ resetPage: true })
  },
)

async function loadOptionsSafe() {
  optionsError.value = null
  try {
    await meta.loadOptions({
      data_version_id: app.currentDataVersionId || undefined,
      year: app.currentDataVersion?.year || undefined,
    })
  } catch (err) {
    optionsError.value = err
  }
}

function selectOptionsOf(field) {
  if (field.options) return field.options
  const source = field.optionSource
  return (meta.options[source] || []).map((item) => ({
    value: item.id,
    label: item.code ? `${item.code} ${item.name}` : item.name || `#${item.id}`,
  }))
}

async function searchStudents(keyword) {
  if (!keyword) return
  studentLoading.value = true
  try {
    // 远程搜索考生同样必须限定在顶栏所选版本，否则会跨版本选到别的版本的考生主键（D21）
    const data = await studentApi.list({
      keyword,
      data_version_id: app.currentDataVersionId || undefined,
      page_size: 20,
    })
    studentOptions.value = data?.results || []
  } catch (err) {
    showError(err, '考生搜索失败')
  } finally {
    studentLoading.value = false
  }
}

function ensureStudentOption(id) {
  if (!id) return
  if (!studentOptions.value.some((item) => item.id === id)) {
    studentOptions.value.push({ id, student_no: `#${id}`, name: '' })
  }
}

function handleSearch() {
  load({ resetPage: true })
}

// 志愿页「计划」列：与招生计划页同一套业务键（批次 · 高中 · 类别 · 第二批初中）
function planLabelOf(row) {
  const parts = [`第${row.batch}批`, meta.labelOf('category', row.plan_category), row.high_school_name || '']
  if (row.plan_junior_school_name) parts.push(row.plan_junior_school_name)
  return parts.filter(Boolean).join(' · ')
}

function goPlan(row) {
  const query = { batch: row.batch, high_school_id: row.high_school_id, category: row.plan_category }
  if (row.plan_junior_school_id) query.junior_school_id = row.plan_junior_school_id
  router.push({ name: 'base-data', params: { entity: 'plans' }, query })
}

function handleReset() {
  Object.keys(filters).forEach((key) => {
    filters[key] = ''
  })
  config.filters.forEach((field) => {
    if (field.type === 'number') filters[field.prop] = null
  })
  filters.ordering = config.defaultOrdering
  // 重置只清筛选条件：版本必须回填为顶栏所选版本，否则后端回退“最新版本”（project.md D21）
  filters.data_version_id = app.currentDataVersionId || ''
  load({ resetPage: true })
}

function resetForm() {
  Object.keys(form).forEach((key) => {
    delete form[key]
  })
  config.fields.forEach((field) => {
    if (field.type === 'switch') {
      form[field.prop] = false
    } else if (['number', 'student', 'plan'].includes(field.type)) {
      form[field.prop] = null
    } else {
      form[field.prop] = ''
    }
  })
  changeReason.value = ''
}

function openCreate() {
  if (readonly.value) return
  resetForm()
  dialog.mode = 'create'
  dialog.rowId = null
  fieldErrors.value = {}
  dialog.visible = true
  formRef.value?.clearValidate?.()
}

function openEdit(row) {
  if (readonly.value) return
  resetForm()
  config.fields.forEach((field) => {
    const value = row[field.prop]
    form[field.prop] = value === undefined || value === null ? (field.type === 'switch' ? false : null) : value
  })
  if (config.fields.some((field) => field.type === 'student')) {
    ensureStudentOption(form.student_id)
  }
  dialog.mode = 'edit'
  dialog.rowId = row.id
  changeReason.value = ''
  fieldErrors.value = {}
  dialog.visible = true
  formRef.value?.clearValidate?.()
}

function clearFieldError(prop) {
  if (fieldErrors.value[prop]) {
    const next = { ...fieldErrors.value }
    delete next[prop]
    fieldErrors.value = next
  }
}

function handlePlanChange(planId) {
  clearFieldError('plan_id')
  const plan = (meta.options.plans || []).find((item) => String(item.id) === String(planId))
  if (plan?.high_school_id) form.high_school_id = plan.high_school_id
}

async function submitForm() {
  if (readonly.value || dialog.saving) return
  dialog.saving = true
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) {
    dialog.saving = false
    return
  }

  if (!app.currentDataVersionId) {
    ElMessage.warning(`请先在顶部选择数据版本，再保存${config.title}`)
    dialog.saving = false
    return
  }

  const payload = {}
  config.fields.forEach((field) => {
    let value = form[field.prop]
    if ((field.type === 'input' || field.type === 'textarea') && value === '') value = null
    if (field.type === 'number' && (value === '' || value === undefined)) value = null
    if (field.type === 'switch' && (value === null || value === undefined)) value = false
    payload[field.prop] = value
  })

  // 六类基础数据的写入都必须显式带上所选版本，否则后端会落到“最新版本”。
  payload.data_version_id = app.currentDataVersionId
  if (isStudent) {
    payload.change_reason = changeReason.value.trim()
  }

  // 招生计划年份由数据版本派生，页面不再单独填写（契约 §2.5）。
  if (entity === 'plans') {
    const versionYear = app.currentDataVersion?.year
    if (!versionYear) {
      ElMessage.warning('数据版本信息尚未加载完成，请稍后重试')
      dialog.saving = false
      return
    }
    payload.year = versionYear
  }

  fieldErrors.value = {}
  try {
    if (dialog.mode === 'create') {
      await config.api.create(payload)
      ElMessage.success('新增成功')
    } else {
      await config.api.patch(dialog.rowId, payload)
      ElMessage.success('保存成功')
    }
    dialog.visible = false
    load()
  } catch (err) {
    if (err?.fieldErrors) {
      fieldErrors.value = err.fieldErrors
    }
    if (err?.isConflict) {
      app.loadCurrentVersion().catch(() => {})
    }
    showError(err, dialog.mode === 'create' ? '新增失败' : '保存失败')
  } finally {
    dialog.saving = false
  }
}

async function handleDelete(row) {
  if (readonly.value || deletingId.value) return
  let reason = ''
  if (isStudent) {
    try {
      const result = await ElMessageBox.prompt(
        `确认删除考生「${row.student_no} ${row.name || ''}」？删除后不可恢复；请填写删除原因（会记入修改历史）。`,
        '删除考生',
        {
          type: 'warning',
          confirmButtonText: '确认删除',
          cancelButtonText: '取消',
          inputPlaceholder: '请输入删除原因',
          inputValidator: (value) => (String(value || '').trim() ? true : '请填写删除原因'),
        },
      )
      reason = String(result.value || '').trim()
    } catch {
      return
    }
  } else {
    try {
      await ElMessageBox.confirm(`确认删除该${config.title}？删除后不可恢复。`, '二次确认', {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
      })
    } catch {
      return
    }
  }
  deletingId.value = row.id
  try {
    await config.api.remove(row.id, isStudent ? { change_reason: reason } : undefined)
    ElMessage.success('删除成功')
    load()
  } catch (err) {
    if (err?.isConflict) {
      app.loadCurrentVersion().catch(() => {})
    }
    showError(err, '删除失败')
  } finally {
    deletingId.value = null
  }
}

async function openHistory(row) {
  historyDialog.row = row
  historyDialog.rows = []
  historyDialog.total = 0
  historyDialog.error = null
  historyDialog.visible = true
  historyDialog.loading = true
  try {
    const data = await studentApi.history(row.id, { page: 1, page_size: 100 })
    historyDialog.rows = data?.results || []
    historyDialog.total = data?.count ?? historyDialog.rows.length
  } catch (err) {
    historyDialog.error = err
  } finally {
    historyDialog.loading = false
  }
}
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>{{ config.title }}</h2>
      <span class="sub">服务端分页与排序 · 字段校验由后端最终裁决</span>
    </div>

    <el-alert
      v-if="locked"
      title="当前数据版本已锁定，所有编辑入口已禁用。如需修改，请到数据版本页复制新版本。"
      type="warning"
      :closable="false"
      show-icon
      class="card-block"
    />
    <el-alert
      v-else-if="frozen"
      title="当前数据版本已冻结：基础数据不可修改。如需修改，请由数据管理员在数据版本页申请解冻并经超级管理员审批。"
      type="warning"
      :closable="false"
      show-icon
      class="card-block"
    />
    <el-alert
      v-if="!canWrite"
      title="当前角色只读：可以查看与筛选基础数据，界面不提供新增、编辑或删除入口。"
      type="info"
      :closable="false"
      show-icon
      class="card-block"
    />
    <el-alert
      v-if="!app.currentDataVersionId"
      title="尚未选择数据版本：列表与新增/保存都按所选版本进行，请先在顶部选择数据版本。"
      type="info"
      :closable="false"
      show-icon
      class="card-block"
    />
    <ErrorBlock :error="optionsError" title="下拉选项加载失败，部分选择框不可用" @retry="loadOptionsSafe" />

    <div class="card-block">
      <el-form inline label-width="auto" @submit.prevent="handleSearch">
        <el-form-item v-for="field in config.filters" :key="field.prop" :label="field.label">
          <el-input
            v-if="field.type === 'input'"
            v-model="filters[field.prop]"
            :placeholder="field.placeholder || '请输入'"
            clearable
            style="width: 160px"
            @keyup.enter="handleSearch"
          />
          <el-input-number
            v-else-if="field.type === 'number'"
            v-model="filters[field.prop]"
            :min="field.min"
            :max="field.max"
            :controls="false"
            :placeholder="field.label"
            style="width: 130px"
          />
          <el-select v-else-if="field.type === 'select'" v-model="filters[field.prop]" clearable placeholder="全部" style="width: 160px">
            <el-option v-for="option in selectOptionsOf(field)" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-select v-model="filters.ordering" style="width: 170px" @change="handleSearch">
            <el-option v-for="option in config.orderings" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="handleSearch">查询</el-button>
          <el-button @click="handleReset">重置</el-button>
        </el-form-item>
      </el-form>

      <div class="toolbar">
        <el-tooltip v-if="canWrite" :disabled="!readonly" :content="readonlyTip" placement="top">
          <span>
            <el-button type="primary" :disabled="readonly" @click="openCreate">新增</el-button>
          </span>
        </el-tooltip>
        <span class="spacer" />
        <el-button :loading="loading" @click="load()">刷新</el-button>
      </div>

      <ErrorBlock :error="error" :title="`${config.title}列表加载失败`" @retry="load()" />

      <el-table v-loading="loading" :data="rows" size="small" empty-text="暂无数据">
        <el-table-column
          v-for="col in config.columns"
          :key="col.prop"
          :prop="col.prop"
          :label="col.label"
          :width="col.width"
          :min-width="col.minWidth"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <EnumTag v-if="col.type === 'batch'" group="batch" :value="row[col.prop]" />
            <EnumTag v-else-if="col.type === 'category'" group="category" :value="row[col.prop]" />
            <EnumTag v-else-if="col.type === 'school_type'" group="school_type" :value="row[col.prop]" />
            <EnumTag v-else-if="col.type === 'enum'" :group="col.group" :value="row[col.prop]" />
            <template v-else-if="col.type === 'boolean'">
              {{ row[col.prop] === true ? '是' : row[col.prop] === false ? '否' : '—' }}
            </template>
            <template v-else-if="col.type === 'nullable'">{{ displayNoneIfNil(row[col.prop]) }}</template>
            <template v-else-if="col.type === 'planLink'">
              <el-button link type="primary" size="small" @click="goPlan(row)">{{ planLabelOf(row) }}</el-button>
            </template>
            <template v-else>{{ displayValue(row[col.prop]) }}</template>
          </template>
        </el-table-column>
        <el-table-column
          v-if="canWrite || (isStudent && session.can('can_view_student_history'))"
          label="操作"
          :width="isStudent ? 200 : 130"
          fixed="right"
        >
          <template #default="{ row }">
            <el-button
              v-if="isStudent && session.can('can_view_student_history')"
              link
              type="info"
              size="small"
              @click="openHistory(row)"
            >
              修改记录
            </el-button>
            <el-button v-if="canWrite" link type="primary" size="small" :disabled="readonly" @click="openEdit(row)">编辑</el-button>
            <el-button
              v-if="canWrite"
              link
              type="danger"
              size="small"
              :disabled="readonly"
              :loading="deletingId === row.id"
              @click="handleDelete(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="toolbar" style="margin-top: 12px; margin-bottom: 0; justify-content: flex-end">
        <el-pagination
          background
          layout="total, sizes, prev, pager, next"
          :total="total"
          :current-page="page"
          :page-size="pageSize"
          :page-sizes="[10, 20, 50, 100]"
          @current-change="onPageChange"
          @size-change="onSizeChange"
        />
      </div>
    </div>

    <el-dialog
      v-model="dialog.visible"
      :title="`${dialog.mode === 'create' ? '新增' : '编辑'}${config.title}`"
      width="560px"
      :close-on-click-modal="false"
    >
      <el-alert
        v-if="Object.keys(fieldErrors).length > 0"
        title="部分字段未通过后端校验，请按提示修改"
        type="error"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
      />
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="150px" :disabled="dialog.saving">
        <template v-for="field in config.fields" :key="field.prop">
          <el-form-item
            v-if="!field.visibleWhen || field.visibleWhen(form)"
            :label="field.label"
            :prop="field.prop"
            :error="fieldErrors[field.prop]?.[0]"
          >
            <el-input
              v-if="field.type === 'input'"
              v-model="form[field.prop]"
              :maxlength="field.maxlength"
              clearable
              @input="clearFieldError(field.prop)"
            />
            <el-input-number
              v-else-if="field.type === 'number'"
              v-model="form[field.prop]"
              :min="field.min"
              :max="field.max"
              :controls="false"
              style="width: 100%"
              @change="clearFieldError(field.prop)"
            />
            <el-input
              v-else-if="field.type === 'textarea'"
              v-model="form[field.prop]"
              type="textarea"
              :rows="3"
              :maxlength="field.maxlength"
              @input="clearFieldError(field.prop)"
            />
            <el-select
              v-else-if="field.type === 'select'"
              v-model="form[field.prop]"
              clearable
              filterable
              style="width: 100%"
              @change="clearFieldError(field.prop)"
            >
              <el-option v-for="option in selectOptionsOf(field)" :key="option.value" :label="option.label" :value="option.value" />
            </el-select>
            <el-select
              v-else-if="field.type === 'plan'"
              v-model="form[field.prop]"
              clearable
              filterable
              placeholder="按批次筛选计划"
              style="width: 100%"
              @change="handlePlanChange"
            >
              <el-option
                v-for="plan in planSelectOptions"
                :key="plan.id"
                :label="plan.label || `计划 #${plan.id}`"
                :value="plan.id"
              />
            </el-select>
            <el-select
              v-else-if="field.type === 'student'"
              v-model="form[field.prop]"
              clearable
              filterable
              remote
              :remote-method="searchStudents"
              :loading="studentLoading"
              placeholder="输入考生编号或姓名搜索"
              style="width: 100%"
              @change="clearFieldError(field.prop)"
            >
              <el-option
                v-for="student in studentOptions"
                :key="student.id"
                :label="`${student.student_no || '#' + student.id} ${student.name || ''}`"
                :value="student.id"
              />
            </el-select>
            <el-switch
              v-else-if="field.type === 'switch'"
              v-model="form[field.prop]"
              active-text="是"
              inactive-text="否"
              @change="clearFieldError(field.prop)"
            />
          </el-form-item>
        </template>
        <el-form-item
          v-if="isStudent"
          label="修改原因"
          :error="fieldErrors.change_reason?.[0]"
        >
          <el-input
            v-model="changeReason"
            type="textarea"
            :rows="2"
            maxlength="200"
            show-word-limit
            :placeholder="dialog.mode === 'create' ? '可选，例如：补录考生信息' : '修改总分/同分序号/公办资格时必填；其他修改建议填写'"
            @input="clearFieldError('change_reason')"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="dialog.saving" @click="dialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="dialog.saving" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer
      v-model="historyDialog.visible"
      :title="`考生修改记录 · ${historyDialog.row?.student_no || ''} ${historyDialog.row?.name || ''}`"
      size="760px"
    >
      <el-alert
        title="以下为考生总分、同分序号、公办报考资格的变更留痕（含页面操作与 CSV 导入）；记录不可修改、不可删除。"
        type="info"
        :closable="false"
        show-icon
        class="mb"
      />
      <ErrorBlock v-if="historyDialog.error" :error="historyDialog.error" title="修改记录加载失败" />
      <el-table v-loading="historyDialog.loading" :data="historyDialog.rows" size="small" border empty-text="暂无修改记录">
        <el-table-column label="时间" min-width="150">
          <template #default="{ row }">{{ formatDateTime(row.changed_at) }}</template>
        </el-table-column>
        <el-table-column prop="action_label" label="动作" width="80" />
        <el-table-column prop="field_label" label="字段" width="100" />
        <el-table-column prop="old_value" label="修改前" width="100">
          <template #default="{ row }">{{ row.old_value || '—' }}</template>
        </el-table-column>
        <el-table-column prop="new_value" label="修改后" width="100">
          <template #default="{ row }">{{ row.new_value || '—' }}</template>
        </el-table-column>
        <el-table-column prop="reason" label="原因" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.reason || '—' }}</template>
        </el-table-column>
        <el-table-column prop="changed_by_name" label="操作人" width="100">
          <template #default="{ row }">{{ row.changed_by_name || '系统/—' }}</template>
        </el-table-column>
        <el-table-column prop="source_label" label="来源" width="110" />
      </el-table>
      <div class="muted small" style="margin-top: 8px">共 {{ historyDialog.total }} 条记录</div>
    </el-drawer>
  </div>
</template>
