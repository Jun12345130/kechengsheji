<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { dataVersionApi, planApi, runApi, studentApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { displayNoneIfNil, displayValue } from '@/utils/format'
import { showError } from '@/utils/feedback'

const route = useRoute()
const router = useRouter()
const meta = useMetaStore()

const runIdRef = computed(() => Number(route.params.runId))
const baseRun = ref(null)
const runs = ref([])
const runsLoading = ref(false)
const versions = ref([])
const students = ref([])
const plans = ref([])
const objectsLoading = ref(false)

const form = ref({
  compareType: 'student',
  otherRunId: null,
  objectId: null,
  batch: '',
})

const comparing = ref(false)
const result = ref(null)
const error = ref(null)

const otherRuns = computed(() =>
  runs.value.filter(
    (item) =>
      item.id !== runIdRef.value &&
      baseLineageKey.value !== null &&
      lineageKeyOf(item.data_version_id) === baseLineageKey.value,
  ),
)

const baseVersionNo = computed(() => baseRun.value?.data_version_no || '')
const otherVersionNo = computed(
  () => runs.value.find((item) => item.id === form.value.otherRunId)?.data_version_no || '',
)
const crossVersion = computed(
  () => Boolean(baseVersionNo.value) && Boolean(otherVersionNo.value) && baseVersionNo.value !== otherVersionNo.value,
)

function lineageKeyOf(versionId) {
  const version = versions.value.find((item) => item.id === versionId)
  if (!version) return null
  return version.lineage_root_id || version.id
}

const baseLineageKey = computed(() => lineageKeyOf(baseRun.value?.data_version_id))

const studentOptions = computed(() =>
  students.value.map((item) => ({
    value: item.id,
    label: `${item.student_no} · ${item.name}（${Number(item.total_score)} 分）`,
  })),
)

const planOptions = computed(() => {
  const batch = form.value.batch === '' ? null : Number(form.value.batch)
  return plans.value
    .filter((item) => batch === null || item.batch === batch)
    .map((item) => ({
      value: item.id,
      label: `${item.high_school_name} · ${meta.labelOf('batch', item.batch)} · ${meta.labelOf('category', item.category)} · 计划 ${item.initial_quota} 人`,
    }))
})

const objectOptions = computed(() =>
  form.value.compareType === 'student' ? studentOptions.value : planOptions.value,
)

const selectedObjectLabel = computed(
  () => objectOptions.value.find((item) => item.value === form.value.objectId)?.label || '—',
)

watch(
  () => form.value.compareType,
  () => {
    form.value.objectId = null
    result.value = null
    error.value = null
  },
)

watch(
  () => form.value.objectId,
  () => {
    result.value = null
    error.value = null
  },
)

watch(
  () => form.value.batch,
  () => {
    if (form.value.compareType !== 'plan') return
    const stillValid = planOptions.value.some((item) => item.value === form.value.objectId)
    if (!stillValid) form.value.objectId = null
  },
)

async function loadVersions() {
  try {
    const data = await dataVersionApi.list({ page: 1, page_size: 200 })
    versions.value = data?.results || []
  } catch (err) {
    showError(err, '数据版本列表加载失败，无法按血缘过滤运行')
  }
}

async function loadBaseRun() {
  try {
    baseRun.value = await runApi.get(runIdRef.value)
    await loadObjects()
  } catch {
    baseRun.value = null
  }
}

async function loadObjects() {
  const versionId = baseRun.value?.data_version_id
  if (!versionId) return
  objectsLoading.value = true
  try {
    const [studentData, planData] = await Promise.all([
      studentApi.list({ data_version_id: versionId, page: 1, page_size: 200, ordering: 'student_no' }),
      planApi.list({ data_version_id: versionId, page: 1, page_size: 200, ordering: 'id' }),
    ])
    students.value = studentData?.results || []
    plans.value = planData?.results || []
  } catch (err) {
    showError(err, '基准版本的考生/计划列表加载失败，无法选择对比对象')
  } finally {
    objectsLoading.value = false
  }
}

async function loadRuns() {
  runsLoading.value = true
  try {
    const data = await runApi.list({ page: 1, page_size: 100, ordering: '-created_at' })
    runs.value = data?.results || []
  } catch (err) {
    showError(err, '运行列表加载失败，无法选择对比运行')
  } finally {
    runsLoading.value = false
  }
}

async function doCompare() {
  if (!form.value.otherRunId) {
    ElMessage.warning('请选择要对比的另一运行')
    return
  }
  if (!form.value.objectId) {
    ElMessage.warning(form.value.compareType === 'student' ? '请选择要对比的考生' : '请选择要对比的计划')
    return
  }
  if (comparing.value) return

  comparing.value = true
  error.value = null
  result.value = null
  try {
    const params = {}
    if (form.value.compareType === 'student') {
      params.student_id = Number(form.value.objectId)
    } else {
      params.plan_id = Number(form.value.objectId)
      if (form.value.batch) params.batch = Number(form.value.batch)
    }
    result.value = await runApi.diff(runIdRef.value, form.value.otherRunId, params)
  } catch (err) {
    error.value = err
    if (err?.isBadRequest) {
      ElMessage.error(err.message || '两次运行不可比较（400）')
    } else {
      showError(err, '运行对比失败')
    }
  } finally {
    comparing.value = false
  }
}

function reasonLabel(code) {
  if (!code) return '—'
  return meta.labelOf('reason_code', code)
}

onMounted(() => {
  loadBaseRun()
  loadVersions()
  loadRuns()
})
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>运行对比</h2>
      <span class="sub">
        <el-button size="small" text type="primary" @click="router.push({ name: 'run-detail', params: { runId: runIdRef } })">
          返回运行详情
        </el-button>
      </span>
    </div>

    <div class="card-block">
      <div class="muted mb">
        基准运行：{{ baseRun?.run_no || `#${runIdRef}` }}
        <span v-if="baseRun?.data_version_no">（数据版本 {{ baseRun.data_version_no }}）</span>
      </div>
      <el-form label-width="120px" class="compare-form">
        <el-form-item label="对比运行">
          <el-select
            v-model="form.otherRunId"
            placeholder="选择另一运行"
            filterable
            :loading="runsLoading"
            style="width: 380px"
          >
            <el-option
              v-for="item in otherRuns"
              :key="item.id"
              :label="`${item.run_no} · ${item.data_version_no} · ${item.status}`"
              :value="item.id"
            />
          </el-select>
          <span class="muted small ml">仅列出与基准运行同源（互为复制版本）的运行</span>
          <div v-if="!runsLoading && otherRuns.length === 0" class="muted small mt">
            暂无同源运行：请先在“数据版本”页面复制基准版本，在复制版本里调整志愿后重新投档。
          </div>
        </el-form-item>
        <el-form-item label="对比对象">
          <el-radio-group v-model="form.compareType">
            <el-radio label="student">考生</el-radio>
            <el-radio label="plan">计划</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="form.compareType === 'plan'" label="限定批次">
          <el-select v-model="form.batch" placeholder="不限定" clearable style="width: 220px">
            <el-option v-for="item in meta.enums.batch" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item :label="form.compareType === 'student' ? '对比考生' : '对比计划'">
          <el-select
            v-model="form.objectId"
            filterable
            clearable
            :loading="objectsLoading"
            :placeholder="form.compareType === 'student' ? '输入考生编号或姓名搜索' : '输入高中名称搜索'"
            style="width: 380px"
          >
            <el-option v-for="item in objectOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <span class="muted small ml">
            {{ form.compareType === 'student' ? '按考生编号/姓名选择，无需记主键 ID' : '按高中/批次/类别选择，无需记主键 ID' }}
          </span>
          <div v-if="!objectsLoading && objectOptions.length === 0" class="muted small mt">
            基准版本暂无可选{{ form.compareType === 'student' ? '考生' : '计划（或该批次无计划）' }}。
          </div>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="comparing" @click="doCompare">开始对比</el-button>
        </el-form-item>
      </el-form>
    </div>

    <ErrorBlock v-if="error" :error="error" title="运行对比失败" :show-retry="false" />

    <template v-if="result">
      <div class="card-block">
        <div class="block-title-row">
          <span class="block-title">对比结果</span>
          <el-tag :type="result.changed ? 'warning' : 'success'" size="small">
            {{ result.changed ? '有差异' : '无差异' }}
          </el-tag>
          <span class="muted small">
            基准 {{ result.base_run_id }}（{{ baseVersionNo }}） ↔ 对比 {{ result.other_run_id }}（{{ otherVersionNo }}）
          </span>
          <span class="muted small">对比对象：{{ selectedObjectLabel }}</span>
          <el-tag v-if="crossVersion" type="warning" size="small" effect="plain">跨版本同源对比</el-tag>
          <el-tag v-else size="small" effect="plain">同版本对比</el-tag>
        </div>

        <el-result
          v-if="!result.changed"
          icon="success"
          title="两次运行在该对象上无差异"
          sub-title="base 与 other 的状态与余额完全一致。"
        />

        <template v-else>
          <div v-if="form.compareType === 'student'">
            <el-descriptions :column="2" border class="mb">
              <el-descriptions-item label="基准运行结果">
                {{ result.base?.status === 'admitted' ? '已录取' : '未录取' }} ·
                {{ displayNoneIfNil(result.base?.admitted_school_name) }}
              </el-descriptions-item>
              <el-descriptions-item label="对比运行结果">
                {{ result.other?.status === 'admitted' ? '已录取' : '未录取' }} ·
                {{ displayNoneIfNil(result.other?.admitted_school_name) }}
              </el-descriptions-item>
            </el-descriptions>
            <div class="block-title">志愿差异</div>
            <el-table :data="result.choice_diff || []" border size="small" empty-text="志愿处理结果无差异">
              <el-table-column label="批次" width="90">
                <template #default="{ row }">{{ row.batch }}</template>
              </el-table-column>
              <el-table-column label="志愿序号" width="100">
                <template #default="{ row }">{{ row.order_no }}</template>
              </el-table-column>
              <el-table-column label="基准志愿高中" min-width="150">
                <template #default="{ row }">
                  {{ row.base_choice_present ? displayNoneIfNil(row.base_high_school_name) : '（无此志愿）' }}
                </template>
              </el-table-column>
              <el-table-column label="对比志愿高中" min-width="150">
                <template #default="{ row }">
                  {{ row.other_choice_present ? displayNoneIfNil(row.other_high_school_name) : '（无此志愿）' }}
                </template>
              </el-table-column>
              <el-table-column label="基准状态" width="140">
                <template #default="{ row }">
                  <EnumTag v-if="row.base_status" group="choice_status" :value="row.base_status" />
                  <span v-else>—</span>
                </template>
              </el-table-column>
              <el-table-column label="对比状态" width="140">
                <template #default="{ row }">
                  <EnumTag v-if="row.other_status" group="choice_status" :value="row.other_status" />
                  <span v-else>—</span>
                </template>
              </el-table-column>
              <el-table-column label="基准原因" min-width="200">
                <template #default="{ row }">{{ reasonLabel(row.base_reason_code) }}</template>
              </el-table-column>
              <el-table-column label="对比原因" min-width="200">
                <template #default="{ row }">{{ reasonLabel(row.other_reason_code) }}</template>
              </el-table-column>
            </el-table>
          </div>

          <div v-else>
            <el-descriptions :column="2" border title="基准运行">
              <el-descriptions-item label="已录取数">{{ displayValue(result.base?.admitted_count) }}</el-descriptions-item>
              <el-descriptions-item label="剩余（后端值）">{{ displayValue(result.base?.remaining_quota) }}</el-descriptions-item>
              <el-descriptions-item label="最低录取分">{{ displayNoneIfNil(result.base?.min_admitted_score) }}</el-descriptions-item>
            </el-descriptions>
            <el-descriptions :column="2" border title="对比运行" class="mt">
              <el-descriptions-item label="已录取数">{{ displayValue(result.other?.admitted_count) }}</el-descriptions-item>
              <el-descriptions-item label="剩余（后端值）">{{ displayValue(result.other?.remaining_quota) }}</el-descriptions-item>
              <el-descriptions-item label="最低录取分">{{ displayNoneIfNil(result.other?.min_admitted_score) }}</el-descriptions-item>
            </el-descriptions>
            <el-alert
              v-for="(item, index) in result.warnings || []"
              :key="index"
              :title="item"
              type="warning"
              :closable="false"
              show-icon
              class="mt"
            />
          </div>
        </template>
      </div>
    </template>
  </div>
</template>

<style scoped>
.compare-form {
  max-width: 760px;
}

.mb {
  margin-bottom: 12px;
}

.mt {
  margin-top: 12px;
}

.ml {
  margin-left: 8px;
}

.small {
  font-size: 12px;
}

.block-title {
  font-weight: 600;
  margin-bottom: 8px;
}

.block-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
</style>