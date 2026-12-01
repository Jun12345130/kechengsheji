<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { resultApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { usePagedList } from '@/composables/usePagedList'
import { useReconciliationGate } from '@/composables/useReconciliationGate'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { displayNoneIfNil, displayValue } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const meta = useMetaStore()

const runIdRef = computed(() => Number(route.params.runId))
const gate = useReconciliationGate(runIdRef)

const list = usePagedList(
  (params) => resultApi.students(runIdRef.value, params),
  { keyword: '', status: '', batch: '', ordering: '' },
)

const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref(null)

function studentIdOf(row) {
  return row?.student?.id ?? row?.student_id ?? null
}

function statusLabel(status) {
  if (status === 'admitted') return '已录取'
  if (status === 'not_admitted') return '未录取'
  return displayValue(status)
}

function openDetail(row) {
  const studentId = studentIdOf(row)
  if (!studentId) return
  router.push({ name: 'results-students', params: { runId: runIdRef.value, studentId } })
}

function closeDetail() {
  router.push({ name: 'results-students', params: { runId: runIdRef.value } })
}

async function loadDetail(studentId) {
  if (!studentId) {
    detail.value = null
    detailError.value = null
    return
  }
  detailLoading.value = true
  detailError.value = null
  detail.value = null
  try {
    detail.value = await resultApi.studentDetail(runIdRef.value, studentId)
  } catch (err) {
    detailError.value = err
  } finally {
    detailLoading.value = false
  }
}

watch(
  () => route.params.studentId,
  (studentId) => {
    if (gate.passed.value && studentId) loadDetail(Number(studentId))
    if (!studentId) detail.value = null
  },
  { immediate: true },
)

watch(
  () => gate.passed.value,
  (passed) => {
    if (passed) {
      list.load()
      if (route.params.studentId) loadDetail(Number(route.params.studentId))
    }
  },
)

async function init() {
  await gate.check()
}
init()
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>考生结果</h2>
      <span class="sub">
        <el-button size="small" text type="primary" @click="router.push({ name: 'run-detail', params: { runId: runIdRef } })">
          返回运行详情
        </el-button>
      </span>
    </div>

    <div v-if="gate.loading.value" class="card-block" v-loading="true" style="min-height: 160px" />

    <ErrorBlock
      v-else-if="gate.error.value"
      :error="gate.error.value"
      title="对账接口调用失败，结果暂不可展示"
      retry-text="重新对账"
      @retry="gate.check"
    />

    <template v-else-if="gate.blocked.value">
      <el-result icon="error" title="对账未通过，结果已被阻断" :sub-title="`运行 ID：${gate.report.value?.run_id}`">
        <template #extra>
          <div class="muted mb">前端不会自行修正或忽略对账不一致项，请先到运行详情处理。</div>
        </template>
      </el-result>
      <div class="card-block">
        <el-table :data="gate.report.value?.checks || []" border size="small">
          <el-table-column label="检查项" min-width="180">
            <template #default="{ row }">{{ row.code }}</template>
          </el-table-column>
          <el-table-column label="结果" width="100">
            <template #default="{ row }">
              <el-tag :type="row.passed ? 'success' : 'danger'" size="small">{{ row.passed ? '通过' : '未通过' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="message" label="说明" min-width="240" />
        </el-table>
      </div>
    </template>

    <template v-else-if="gate.passed.value">
      <div class="toolbar">
        <el-input v-model="list.filters.keyword" placeholder="考生编号/姓名" clearable style="width: 180px" />
        <el-select v-model="list.filters.status" placeholder="录取状态" clearable style="width: 140px">
          <el-option label="已录取" value="admitted" />
          <el-option label="未录取" value="not_admitted" />
        </el-select>
        <el-select v-model="list.filters.batch" placeholder="录取批次" clearable style="width: 140px">
          <el-option v-for="item in meta.enums.batch" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select v-model="list.filters.ordering" placeholder="排序" clearable style="width: 160px">
          <el-option label="总分从高到低" value="-total_score" />
          <el-option label="总分从低到高" value="total_score" />
          <el-option label="考生编号升序" value="student_no" />
        </el-select>
        <el-button type="primary" @click="list.load({ resetPage: true })">查询</el-button>
        <el-button @click="list.resetFilters()">重置</el-button>
      </div>

      <ErrorBlock v-if="list.error.value" :error="list.error.value" title="考生结果加载失败" @retry="list.load()" />

      <div class="card-block">
        <el-table :data="list.rows.value" v-loading="list.loading.value" border>
          <el-table-column label="考生编号" min-width="120">
            <template #default="{ row }">{{ row.student?.student_no || '—' }}</template>
          </el-table-column>
          <el-table-column label="姓名" min-width="110">
            <template #default="{ row }">{{ row.student?.name || '—' }}</template>
          </el-table-column>
          <el-table-column label="所属初中" min-width="130">
            <template #default="{ row }">{{ row.student?.junior_school_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="总分" width="90">
            <template #default="{ row }">{{ displayValue(row.student?.total_score) }}</template>
          </el-table-column>
          <el-table-column label="同分序号" width="100">
            <template #default="{ row }">{{ displayValue(row.student?.tie_break_no) }}</template>
          </el-table-column>
          <el-table-column label="结果" width="100">
            <template #default="{ row }">
              <el-tag :type="row.status === 'admitted' ? 'success' : 'info'" size="small">
                {{ statusLabel(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="录取批次" width="100">
            <template #default="{ row }">{{ displayNoneIfNil(row.admitted_batch) }}</template>
          </el-table-column>
          <el-table-column label="录取学校" min-width="150">
            <template #default="{ row }">{{ displayNoneIfNil(row.admitted_school_name) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="90" fixed="right">
            <template #default="{ row }">
              <el-button size="small" type="primary" link @click="openDetail(row)">详情</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无考生结果" :image-size="70" />
          </template>
        </el-table>
        <div class="pager">
          <el-pagination
            background
            layout="total, sizes, prev, pager, next"
            :total="list.total.value"
            :current-page="list.page.value"
            :page-size="list.pageSize.value"
            :page-sizes="[20, 50, 100]"
            @current-change="list.onPageChange"
            @size-change="list.onSizeChange"
          />
        </div>
      </div>
    </template>

    <el-drawer
      :model-value="Boolean(route.params.studentId)"
      title="考生详情"
      size="62%"
      @close="closeDetail"
    >
      <div v-loading="detailLoading">
        <ErrorBlock v-if="detailError" :error="detailError" title="考生详情加载失败" @retry="loadDetail(Number(route.params.studentId))" />
        <el-result
          v-if="detailError?.isNotFound"
          icon="warning"
          title="考生结果不存在"
          sub-title="该考生在此运行下没有结果记录。"
        />
        <template v-if="detail">
          <el-descriptions :column="3" border class="mb">
            <el-descriptions-item label="考生编号">{{ detail.student?.student_no || '—' }}</el-descriptions-item>
            <el-descriptions-item label="姓名">{{ detail.student?.name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="所属初中">{{ detail.student?.junior_school_name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="总分">{{ displayValue(detail.student?.total_score) }}</el-descriptions-item>
            <el-descriptions-item label="同分序号">{{ displayValue(detail.student?.tie_break_no) }}</el-descriptions-item>
            <el-descriptions-item label="录取结果">{{ statusLabel(detail.status) }}</el-descriptions-item>
            <el-descriptions-item label="录取批次">{{ displayNoneIfNil(detail.admitted_batch) }}</el-descriptions-item>
            <el-descriptions-item label="录取学校">{{ displayNoneIfNil(detail.admitted_school_name) }}</el-descriptions-item>
            <el-descriptions-item label="录取计划 ID">{{ displayNoneIfNil(detail.admitted_plan_id) }}</el-descriptions-item>
          </el-descriptions>

          <div class="block-title">各志愿处理结果</div>
          <el-table :data="detail.choices || []" border size="small" empty-text="该考生没有志愿记录">
            <el-table-column label="批次" width="80">
              <template #default="{ row }">{{ row.batch }}</template>
            </el-table-column>
            <el-table-column label="志愿序号" width="100">
              <template #default="{ row }">{{ row.order_no }}</template>
            </el-table-column>
            <el-table-column label="高中" min-width="150">
              <template #default="{ row }">{{ row.high_school_name || '—' }}</template>
            </el-table-column>
            <el-table-column label="志愿状态" width="130">
              <template #default="{ row }">
                <EnumTag group="choice_status" :value="row.status" />
              </template>
            </el-table-column>
            <el-table-column label="未录取原因" min-width="220">
              <template #default="{ row }">
                <template v-if="row.reason_code">
                  <div>{{ meta.labelOf('reason_code', row.reason_code) }}</div>
                  <div class="muted small">{{ row.reason_code }}<span v-if="row.reason_text"> · {{ row.reason_text }}</span></div>
                </template>
                <span v-else>—</span>
              </template>
            </el-table-column>
            <el-table-column label="录取时分数" width="110">
              <template #default="{ row }">{{ displayNoneIfNil(row.score_at_admission) }}</template>
            </el-table-column>
          </el-table>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.mb {
  margin-bottom: 12px;
}

.small {
  font-size: 12px;
}

.block-title {
  font-weight: 600;
  margin-bottom: 8px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>