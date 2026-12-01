<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { runApi } from '@/api'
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

const form = ref({
  compareType: 'student',
  otherRunId: null,
  objectId: null,
  batch: '',
})

const comparing = ref(false)
const result = ref(null)
const error = ref(null)

const otherRuns = computed(() => runs.value.filter((item) => item.id !== runIdRef.value))

async function loadBaseRun() {
  try {
    baseRun.value = await runApi.get(runIdRef.value)
  } catch {
    baseRun.value = null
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
    ElMessage.warning(form.value.compareType === 'student' ? '请填写考生 ID' : '请填写计划 ID')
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
            style="width: 340px"
          >
            <el-option
              v-for="item in otherRuns"
              :key="item.id"
              :label="`${item.run_no} · ${item.status}`"
              :value="item.id"
            />
          </el-select>
          <span class="muted small ml">仅列出前 100 条运行记录</span>
        </el-form-item>
        <el-form-item label="对比对象">
          <el-radio-group v-model="form.compareType">
            <el-radio label="student">考生（student_id）</el-radio>
            <el-radio label="plan">计划（plan_id）</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="form.compareType === 'student' ? '考生 ID' : '计划 ID'">
          <el-input-number v-model="form.objectId" :min="1" :controls="false" style="width: 220px" />
        </el-form-item>
        <el-form-item v-if="form.compareType === 'plan'" label="限定批次">
          <el-select v-model="form.batch" placeholder="不限定" clearable style="width: 220px">
            <el-option v-for="item in meta.enums.batch" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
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
          <span class="muted small">基准 {{ result.base_run_id }} ↔ 对比 {{ result.other_run_id }}</span>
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