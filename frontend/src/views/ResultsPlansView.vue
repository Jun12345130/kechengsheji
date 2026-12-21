<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { resultApi, runApi } from '@/api'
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
  (params) => resultApi.plans(runIdRef.value, params),
  { batch: '', high_school_id: '', category: '', has_remaining: '' },
)

const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref(null)
const detailPage = ref(1)
const DETAIL_PAGE_SIZE = 20

const admittedRows = computed(() => {
  const value = detail.value?.admitted_students
  if (Array.isArray(value)) return value
  if (Array.isArray(value?.results)) return value.results
  return []
})

const admittedTotal = computed(() => {
  const value = detail.value?.admitted_students
  if (Array.isArray(value)) return value.length
  return value?.count ?? admittedRows.value.length
})

const admittedPaginated = computed(() => !Array.isArray(detail.value?.admitted_students) && Boolean(detail.value?.admitted_students?.count))

function planIdOf(row) {
  return row?.plan_id ?? row?.id ?? null
}

function openDetail(row) {
  const planId = planIdOf(row)
  if (!planId) return
  router.push({ name: 'results-plans', params: { runId: runIdRef.value, planId } })
}

function closeDetail() {
  router.push({ name: 'results-plans', params: { runId: runIdRef.value } })
}

async function loadDetail(planId, page = 1) {
  if (!planId) {
    detail.value = null
    detailError.value = null
    return
  }
  detailLoading.value = true
  detailError.value = null
  detail.value = null
  detailPage.value = page
  try {
    detail.value = await resultApi.planDetail(runIdRef.value, planId, { page, page_size: DETAIL_PAGE_SIZE })
  } catch (err) {
    detailError.value = err
  } finally {
    detailLoading.value = false
  }
}

function onDetailPageChange(page) {
  const planId = Number(route.params.planId)
  if (planId) loadDetail(planId, page)
}

watch(
  () => route.params.planId,
  (planId) => {
    if (gate.passed.value && planId) loadDetail(Number(planId))
    if (!planId) detail.value = null
  },
  { immediate: true },
)

watch(
  () => gate.passed.value,
  (passed) => {
    if (passed) {
      list.load()
      if (route.params.planId) loadDetail(Number(route.params.planId))
    }
  },
)

// 高中筛选下拉必须取“该运行所属版本”的选项：此前从未调用 loadOptions，
// 只能靠别的页面残留在 store 里的列表（硬刷新为空、跨页面时是上一个版本的选项）（project.md D21）
async function loadOptionsForRun() {
  if (!runIdRef.value) return
  try {
    const runData = await runApi.get(runIdRef.value)
    await meta.loadOptions({ data_version_id: runData?.data_version_id || undefined })
  } catch {
    // 选项加载失败不阻断结果列表
  }
}

watch(runIdRef, () => {
  loadOptionsForRun()
})

gate.check()
loadOptionsForRun()
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>计划结果</h2>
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
      <el-result icon="error" title="对账未通过，结果已被阻断" :sub-title="`运行 ID：${gate.report.value?.run_id}`" />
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
        <el-select v-model="list.filters.batch" placeholder="批次" clearable style="width: 140px">
          <el-option v-for="item in meta.enums.batch" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select
          v-model="list.filters.high_school_id"
          placeholder="高中"
          clearable
          filterable
          style="width: 200px"
        >
          <el-option v-for="item in meta.options.high_schools" :key="item.id" :label="item.name" :value="item.id" />
        </el-select>
        <el-select v-model="list.filters.category" placeholder="计划类别" clearable style="width: 150px">
          <el-option v-for="item in meta.enums.category" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select v-model="list.filters.has_remaining" placeholder="是否有余额" clearable style="width: 160px">
          <el-option label="仅看有余额" value="true" />
        </el-select>
        <el-button type="primary" @click="list.load({ resetPage: true })">查询</el-button>
        <el-button @click="list.resetFilters()">重置</el-button>
      </div>

      <ErrorBlock v-if="list.error.value" :error="list.error.value" title="计划结果加载失败" @retry="list.load()" />

      <div class="card-block">
        <el-table :data="list.rows.value" v-loading="list.loading.value" border size="small">
          <el-table-column label="批次" width="80">
            <template #default="{ row }">{{ row.batch }}</template>
          </el-table-column>
          <el-table-column prop="high_school_name" label="高中" min-width="140" />
          <el-table-column label="类别" width="110">
            <template #default="{ row }">
              <EnumTag group="category" :value="row.category" />
            </template>
          </el-table-column>
          <el-table-column prop="initial_quota" label="初始计划" width="90" />
          <el-table-column label="转入" width="80">
            <template #default="{ row }">{{ displayValue(row.transferred_in) }}</template>
          </el-table-column>
          <el-table-column prop="admitted_count" label="已录取" width="90" />
          <el-table-column prop="remaining_quota" label="剩余（后端值）" width="115" />
          <el-table-column label="最低录取分" width="100">
            <template #default="{ row }">{{ displayNoneIfNil(row.min_admitted_score) }}</template>
          </el-table-column>
          <el-table-column label="末位录取考生" min-width="200">
            <template #default="{ row }">
              <template v-if="row.last_admitted_student">
                <div>{{ row.last_admitted_student.name }}（{{ row.last_admitted_student.student_no }}）</div>
                <div class="muted small">
                  总分 {{ displayNoneIfNil(row.last_admitted_student.total_score) }} ·
                  志愿序号 {{ displayNoneIfNil(row.last_admitted_student.choice_order) }} ·
                  同分序号 {{ displayNoneIfNil(row.last_admitted_student.tie_break_no) }}
                </div>
              </template>
              <span v-else>无</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90" fixed="right">
            <template #default="{ row }">
              <el-button size="small" type="primary" link @click="openDetail(row)">详情</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无计划结果" :image-size="70" />
          </template>
        </el-table>
        <div class="muted small mt">最低录取分是录取结果，不是投档门槛；与末位考生总分可能不同。</div>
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

    <el-drawer :model-value="Boolean(route.params.planId)" title="计划详情" size="62%" @close="closeDetail">
      <div v-loading="detailLoading">
        <ErrorBlock v-if="detailError" :error="detailError" title="计划详情加载失败" @retry="loadDetail(Number(route.params.planId), detailPage)" />
        <el-result
          v-if="detailError?.isNotFound"
          icon="warning"
          title="计划结果不存在"
          sub-title="该计划在此运行下没有结果记录。"
        />
        <template v-if="detail">
          <el-descriptions :column="3" border class="mb">
            <el-descriptions-item label="批次">{{ detail.batch }}</el-descriptions-item>
            <el-descriptions-item label="高中">{{ detail.high_school_name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="类别">{{ meta.labelOf('category', detail.category) }}</el-descriptions-item>
            <el-descriptions-item label="初始计划数">{{ displayValue(detail.initial_quota) }}</el-descriptions-item>
            <el-descriptions-item label="转入">{{ displayValue(detail.transferred_in) }}</el-descriptions-item>
            <el-descriptions-item label="已录取">{{ displayValue(detail.admitted_count) }}</el-descriptions-item>
            <el-descriptions-item label="剩余（后端值）">{{ displayValue(detail.remaining_quota) }}</el-descriptions-item>
            <el-descriptions-item label="最低录取分">{{ displayNoneIfNil(detail.min_admitted_score) }}</el-descriptions-item>
            <el-descriptions-item label="末位考生总分">
              {{ displayNoneIfNil(detail.last_admitted_student?.total_score) }}
            </el-descriptions-item>
            <el-descriptions-item label="末位志愿序号">
              {{ displayNoneIfNil(detail.last_admitted_student?.choice_order) }}
            </el-descriptions-item>
            <el-descriptions-item label="末位同分序号">
              {{ displayNoneIfNil(detail.last_admitted_student?.tie_break_no) }}
            </el-descriptions-item>
          </el-descriptions>

          <div class="block-title">录取名单</div>
          <el-table :data="admittedRows" border size="small" empty-text="该计划无录取考生">
            <el-table-column prop="student_no" label="考生编号" width="120" />
            <el-table-column prop="name" label="姓名" min-width="110" />
            <el-table-column label="总分" width="90">
              <template #default="{ row }">{{ displayValue(row.total_score) }}</template>
            </el-table-column>
            <el-table-column label="同分序号" width="100">
              <template #default="{ row }">{{ displayValue(row.tie_break_no) }}</template>
            </el-table-column>
            <el-table-column label="志愿序号" width="100">
              <template #default="{ row }">{{ displayValue(row.choice_order) }}</template>
            </el-table-column>
            <el-table-column label="录取顺序" width="100">
              <template #default="{ row }">{{ displayValue(row.admitted_order) }}</template>
            </el-table-column>
          </el-table>
          <div v-if="admittedPaginated" class="pager">
            <el-pagination
              background
              layout="total, prev, pager, next"
              :total="admittedTotal"
              :current-page="detailPage"
              :page-size="DETAIL_PAGE_SIZE"
              @current-change="onDetailPageChange"
            />
          </div>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.mb {
  margin-bottom: 12px;
}

.mt {
  margin-top: 8px;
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