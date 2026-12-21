<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { runApi } from '@/api'
import { useSessionStore } from '@/stores/session'
import { useMetaStore } from '@/stores/meta'
import { usePagedList } from '@/composables/usePagedList'
import { useRunPolling } from '@/composables/useRunPolling'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { displayValue, formatDateTime } from '@/utils/format'
import { showError } from '@/utils/feedback'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const meta = useMetaStore()

const runIdRef = computed(() => Number(route.params.runId))
const canWrite = computed(() => session.can('can_manage_runs'))

const run = ref(null)
const runLoading = ref(false)
const runError = ref(null)
const precheck = ref(null)
const precheckLoading = ref(false)
const precheckError = ref(null)
const executeBatch = ref('all')
const executing = ref(false)
const cancelling = ref(false)
const activeTab = ref('balances')

const polling = useRunPolling(runIdRef)

const isActiveRun = computed(() => {
  const status = polling.progress.value?.status || run.value?.status
  return status === 'queued' || status === 'running'
})

const canPrecheck = computed(
  () => canWrite.value && !isActiveRun.value && !['succeeded', 'failed', 'cancelled'].includes(run.value?.status),
)

const precheckPassed = computed(() => precheck.value?.passed === true || run.value?.status === 'ready')

const canExecute = computed(
  () =>
    canWrite.value &&
    precheckPassed.value &&
    !isActiveRun.value &&
    !['queued', 'running', 'succeeded', 'failed', 'cancelled'].includes(run.value?.status),
)

const batchProgressMap = computed(() => {
  const map = {}
  ;(polling.progress.value?.batches || []).forEach((item) => {
    map[Number(item.batch)] = item
  })
  return map
})

const nextBatch = computed(() => {
  for (let batch = 1; batch <= 4; batch += 1) {
    if (batchProgressMap.value[batch]?.status !== 'completed') return batch
  }
  return null
})

const completedCount = computed(
  () => [1, 2, 3, 4].filter((batch) => batchProgressMap.value[batch]?.status === 'completed').length,
)

function batchOptionDisabled(value) {
  if (!canExecute.value) return true
  if (value === 'all') return completedCount.value > 0
  return Number(value) !== nextBatch.value
}

// ---------- 计划余额 ----------
const {
  rows: balanceRows,
  total: balanceTotal,
  loading: balanceLoading,
  error: balanceError,
  page: balancePage,
  pageSize: balancePageSize,
  filters: balanceFilters,
  load: loadBalanceList,
  onPageChange: onBalancePageChange,
  onSizeChange: onBalanceSizeChange,
} = usePagedList(
  (params) => runApi.balances(runIdRef.value, params),
  { batch: 1, high_school_id: '', only_remaining: '' },
)
const isQuotaBatch = computed(() => Number(balanceFilters.batch) === 2)

// ---------- 结转流水 ----------
const {
  rows: transferRows,
  total: transferTotal,
  loading: transferLoading,
  error: transferError,
  page: transferPage,
  pageSize: transferPageSize,
  filters: transferFilters,
  load: loadTransferList,
  onPageChange: onTransferPageChange,
  onSizeChange: onTransferSizeChange,
} = usePagedList(
  (params) => runApi.transfers(runIdRef.value, params),
  { from_batch: '', to_batch: '', high_school_id: '' },
)

// ---------- 事件日志（加载更多） ----------
const events = ref([])
const eventsTotal = ref(0)
const eventsLoading = ref(false)
const eventsError = ref(null)
const eventFilters = reactive({ batch: '', event_type: '', result: '', keyword: '' })
let eventsPage = 1
let eventsSeq = 0
const eventsHasMore = computed(() => events.value.length < eventsTotal.value)

async function loadEvents(reset = false) {
  if (reset) {
    events.value = []
    eventsTotal.value = 0
    eventsPage = 1
  }
  const seq = ++eventsSeq
  eventsLoading.value = true
  eventsError.value = null
  try {
    const params = { page: eventsPage, page_size: 50 }
    Object.entries(eventFilters).forEach(([key, value]) => {
      if (value !== '' && value !== null && value !== undefined) params[key] = value
    })
    const data = await runApi.events(runIdRef.value, params)
    if (seq !== eventsSeq) return
    const list = data?.results || []
    events.value = reset ? list : [...events.value, ...list]
    eventsTotal.value = data?.count || 0
    eventsPage += 1
  } catch (err) {
    if (seq !== eventsSeq) return
    eventsError.value = err
  } finally {
    if (seq === eventsSeq) eventsLoading.value = false
  }
}

function resetEventFilters() {
  eventFilters.batch = ''
  eventFilters.event_type = ''
  eventFilters.result = ''
  eventFilters.keyword = ''
  loadEvents(true)
}

// ---------- 对账 ----------
const recon = ref(null)
const reconLoading = ref(false)
const reconError = ref(null)

async function loadReconciliation() {
  reconLoading.value = true
  reconError.value = null
  try {
    recon.value = await runApi.reconciliation(runIdRef.value)
  } catch (err) {
    recon.value = null
    reconError.value = err
  } finally {
    reconLoading.value = false
  }
}

// ---------- 导出 ----------
const exportingType = ref('')

async function exportCsv(type) {
  if (exportingType.value) return
  exportingType.value = type
  try {
    const { filename } = await runApi.exportCsv(runIdRef.value, { type })
    ElMessage.success(`CSV 已下载：${filename}`)
  } catch (err) {
    showError(err, 'CSV 导出失败')
  } finally {
    exportingType.value = ''
  }
}

// ---------- 运行主流程 ----------
async function loadProgressOnce() {
  const runId = runIdRef.value
  if (!runId) return
  try {
    const data = await runApi.progress(runId)
    if (String(runIdRef.value) !== String(runId)) return
    if (!polling.progress.value) polling.progress.value = data
  } catch (err) {
    if (String(runIdRef.value) !== String(runId)) return
    polling.pollError.value = err
  }
}

// 计划余额/结转流水里的“高中”下拉必须取该运行所属版本的选项：
// 直接调 meta.loadOptions() 不传版本会拿到“最新版本”的高中主键，别的版本的运行按高中筛选就筛不出数据（project.md D21）
function loadOptionsForRun(runData) {
  meta.loadOptions({ data_version_id: runData?.data_version_id || undefined }).catch(() => {})
}

async function loadRun() {
  if (!runIdRef.value) return
  runLoading.value = true
  runError.value = null
  try {
    const data = await runApi.get(runIdRef.value)
    run.value = data
    loadOptionsForRun(data)
    if (data?.status === 'queued' || data?.status === 'running') {
      polling.start()
    } else if (['ready', 'succeeded', 'failed', 'cancelled'].includes(data?.status) && !polling.progress.value) {
      // 刷新或按批执行后恢复真实进度，避免按批顺序被重置为第 1 批
      loadProgressOnce()
    }
    if (activeTab.value === 'balances' && !balanceRows.value.length) {
      loadBalanceList()
    }
  } catch (err) {
    // 404 时不得继续展示旧数据；500/503/网络异常保留已展示内容，仅提示并允许重试
    if (err?.isNotFound) {
      run.value = null
      polling.stop()
    }
    runError.value = err
  } finally {
    runLoading.value = false
  }
}

async function doPrecheck() {
  if (!canWrite.value) {
    ElMessage.warning('当前角色不能执行预检（仅投档管理员/超级管理员可操作）')
    return
  }
  if (precheckLoading.value) return
  precheckLoading.value = true
  precheckError.value = null
  try {
    const data = await runApi.precheck(runIdRef.value)
    precheck.value = data
    if (data?.passed) {
      ElMessage.success('预检通过，可以执行投档')
    } else {
      ElMessage.warning(`预检未通过：${data?.summary?.error_count ?? 0} 个错误，${data?.summary?.warning_count ?? 0} 个警告`)
    }
    await loadRun()
  } catch (err) {
    precheckError.value = err
    if (err?.code === 'RUN_ALREADY_STARTED') {
      ElMessage.error('运行已开始，不能再预检（RUN_ALREADY_STARTED）')
    } else {
      showError(err, '预检失败')
    }
  } finally {
    precheckLoading.value = false
  }
}

function executeErrorMessage(err) {
  const map = {
    PRECHECK_REQUIRED: '未预检或预检未通过，不能执行（PRECHECK_REQUIRED）',
    RUN_IN_PROGRESS: '已有批次正在执行（RUN_IN_PROGRESS）',
    BATCH_OUT_OF_ORDER: '不能跳批执行，请先完成前一批次（BATCH_OUT_OF_ORDER）',
    RUN_FINISHED: '运行已结束，不能继续执行（RUN_FINISHED）',
    BATCH_ALREADY_COMPLETED: '该批次已完成，不能重复执行（BATCH_ALREADY_COMPLETED）',
    DATA_VERSION_LOCKED: '数据版本已锁定（DATA_VERSION_LOCKED）',
    DERIVED_VERSION_READ_ONLY: '派生版本仅允许修改志愿与规则参数（DERIVED_VERSION_READ_ONLY）',
  }
  return map[err?.code] || null
}

async function doExecute() {
  if (!canWrite.value) {
    ElMessage.warning('当前角色不能执行投档（仅投档管理员/超级管理员可操作）')
    return
  }
  if (!precheckPassed.value) {
    ElMessage.warning('请先完成预检并通过，才能执行投档')
    return
  }
  if (executing.value) return
  executing.value = true

  const batchLabel = executeBatch.value === 'all' ? '全部批次（1→2→3→4）' : `第 ${executeBatch.value} 批`
  try {
    await ElMessageBox.confirm(`确认执行投档：${batchLabel}？执行后数据版本将被锁定。`, '执行确认', {
      type: 'warning',
      confirmButtonText: '确认执行',
      cancelButtonText: '取消',
    })
  } catch {
    executing.value = false
    return
  }

  try {
    await runApi.execute(runIdRef.value, executeBatch.value)
    ElMessage.success('已提交执行（202），正在轮询进度')
    polling.start()
    await loadRun()
  } catch (err) {
    const message = executeErrorMessage(err)
    if (message) {
      ElMessage.error(message)
    } else {
      showError(err, '执行投档失败')
    }
    await loadRun()
  } finally {
    executing.value = false
  }
}

async function doCancel() {
  if (!canWrite.value) {
    ElMessage.warning('当前角色不能取消运行（仅投档管理员/超级管理员可操作）')
    return
  }
  if (cancelling.value) return
  cancelling.value = true
  try {
    await ElMessageBox.confirm('确认取消当前运行？已完成的批次结果会保留，取消后不能继续执行。', '取消运行', {
      type: 'warning',
      confirmButtonText: '确认取消',
      cancelButtonText: '返回',
    })
  } catch {
    cancelling.value = false
    return
  }
  try {
    await runApi.cancel(runIdRef.value)
    ElMessage.success('运行已取消')
    polling.stop()
    await loadRun()
  } catch (err) {
    showError(err, '取消运行失败')
  } finally {
    cancelling.value = false
  }
}

function handleTabChange(name) {
  if (name === 'balances') loadBalanceList()
  if (name === 'transfers') loadTransferList()
  if (name === 'events') loadEvents(true)
  if (name === 'reconciliation') loadReconciliation()
}

function onBalanceBatchChange() {
  loadBalanceList({ resetPage: true })
}

function onTransferFilterChange() {
  loadTransferList({ resetPage: true })
}

function goResults(name) {
  router.push({ name, params: { runId: runIdRef.value } })
}

watch(
  () => polling.progress.value?.status,
  async (status) => {
    if (status === 'ready') {
      // 按批执行的某一批已完成：刷新运行状态，并把批次选择切到下一批
      await loadRun()
      if (completedCount.value > 0 && nextBatch.value) {
        executeBatch.value = nextBatch.value
      }
      return
    }
    if (['succeeded', 'failed', 'cancelled'].includes(status)) {
      await loadRun()
      if (status === 'succeeded') {
        ElMessage.success('运行已完成')
      } else if (status === 'failed') {
        ElMessage.error('运行失败，请查看事件日志与错误提示')
      } else {
        ElMessage.warning('运行已取消')
      }
      if (activeTab.value === 'reconciliation') loadReconciliation()
    }
  },
)

watch(runIdRef, () => {
  run.value = null
  precheck.value = null
  precheckError.value = null
  recon.value = null
  events.value = []
  eventsTotal.value = 0
  // 余额与结转按运行隔离，切换运行必须先清空，避免展示上一次运行的数据
  balanceRows.value = []
  balanceTotal.value = 0
  balancePage.value = 1
  transferRows.value = []
  transferTotal.value = 0
  transferPage.value = 1
  exportingType.value = ''
  loadRun()
})

onMounted(() => {
  loadRun()
})
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>运行详情</h2>
      <span class="sub">
        <el-button size="small" text type="primary" @click="router.push({ name: 'runs' })">返回运行列表</el-button>
      </span>
    </div>

    <ErrorBlock v-if="runError" :error="runError" title="运行加载失败" @retry="loadRun" />
    <el-alert
      v-if="run && !canWrite"
      title="当前角色只读：可以查看预检结果、执行进度、余额、结转、事件、对账与结果；界面不提供预检、执行或取消入口。"
      type="info"
      :closable="false"
      show-icon
      class="card-block"
    />
    <el-result
      v-if="runError?.isNotFound"
      icon="warning"
      title="运行不存在或已被删除"
      sub-title="请返回运行列表重新选择。"
    >
      <template #extra>
        <el-button type="primary" @click="router.push({ name: 'runs' })">返回运行列表</el-button>
      </template>
    </el-result>

    <template v-if="run">
      <div class="card-block" v-loading="runLoading">
        <div class="block-title-row">
          <span class="block-title">{{ run.run_no }}</span>
          <EnumTag group="run_status" :value="run.status" />
          <span v-if="isActiveRun" class="muted small">执行中，进度自动刷新</span>
        </div>
        <el-descriptions :column="3" border>
          <el-descriptions-item label="运行 ID">{{ run.id }}</el-descriptions-item>
          <el-descriptions-item label="数据版本">
            {{ run.data_version_no || displayValue(run.data_version_id) }}
          </el-descriptions-item>
          <el-descriptions-item label="模式">
            {{ run.mode === 'by_batch' ? '按批执行（by_batch）' : '一次跑完（all）' }}
          </el-descriptions-item>
          <el-descriptions-item label="当前批次">
            {{ run.current_batch === null || run.current_batch === undefined ? '—' : `第 ${run.current_batch} 批` }}
          </el-descriptions-item>
          <el-descriptions-item label="操作人">{{ run.operator?.username || '—' }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatDateTime(run.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="开始时间">{{ formatDateTime(run.started_at) }}</el-descriptions-item>
          <el-descriptions-item label="结束时间">{{ formatDateTime(run.finished_at) }}</el-descriptions-item>
        </el-descriptions>
      </div>

      <div class="card-block">
        <div class="block-title-row">
          <span class="block-title">预检</span>
          <el-button
            v-if="canWrite"
            size="small"
            type="primary"
            :loading="precheckLoading"
            :disabled="!canPrecheck"
            @click="doPrecheck"
          >
            执行预检
          </el-button>
          <span v-if="canWrite" class="muted small">未预检或预检未通过时，执行按钮不可用</span>
        </div>

        <ErrorBlock v-if="precheckError" :error="precheckError" title="预检失败" :show-retry="false" />

        <template v-if="precheck">
          <el-alert
            :title="precheck.passed ? '预检通过（passed=true）' : '预检未通过（passed=false），不能执行投档'"
            :type="precheck.passed ? 'success' : 'error'"
            :closable="false"
            show-icon
            class="mb"
          />
          <div class="muted small mb">
            错误 {{ precheck.summary?.error_count ?? 0 }} 项，警告 {{ precheck.summary?.warning_count ?? 0 }} 项；
            检查时间：{{ formatDateTime(precheck.checked_at) }}
          </div>
          <el-table :data="precheck.issues || []" border size="small" empty-text="预检未发现问题">
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <EnumTag group="precheck_severity" :value="row.severity" />
              </template>
            </el-table-column>
            <el-table-column label="问题码" min-width="200">
              <template #default="{ row }">{{ meta.labelOf('precheck_code', row.code) }}（{{ row.code }}）</template>
            </el-table-column>
            <el-table-column prop="entity" label="对象类型" width="110" />
            <el-table-column prop="entity_id" label="对象 ID" width="100" />
            <el-table-column prop="student_id" label="考生 ID" width="100" />
            <el-table-column prop="batch" label="批次" width="80" />
            <el-table-column prop="field" label="字段" width="120" />
            <el-table-column prop="message" label="说明" min-width="220" />
          </el-table>
        </template>
        <el-empty v-else description="尚未预检，请点击「执行预检」" :image-size="60" />
      </div>

      <div v-if="canWrite" class="card-block">
        <div class="block-title-row">
          <span class="block-title">执行</span>
          <el-select v-model="executeBatch" style="width: 260px" :disabled="!canExecute">
            <el-option label="全部批次（1→2→3→4）" value="all" :disabled="batchOptionDisabled('all')" />
            <el-option
              v-for="batch in [1, 2, 3, 4]"
              :key="batch"
              :label="`第 ${batch} 批`"
              :value="batch"
              :disabled="batchOptionDisabled(batch)"
            />
          </el-select>
          <el-button
            type="primary"
            :loading="executing"
            :disabled="!canExecute || batchOptionDisabled(executeBatch)"
            @click="doExecute"
          >
            执行投档
          </el-button>
          <el-button
            type="danger"
            plain
            :loading="cancelling"
            :disabled="!canWrite || !isActiveRun"
            @click="doCancel"
          >
            取消运行
          </el-button>
        </div>
        <el-alert
          v-if="!precheckPassed"
          title="请先通过预检。预检未通过或尚未预检时，前端不会发起执行请求。"
          type="warning"
          :closable="false"
          show-icon
        />
        <el-alert
          v-else-if="isActiveRun"
          title="运行进行中：进度与批次状态正在轮询更新。"
          type="info"
          :closable="false"
          show-icon
        />
        <div class="muted small mt">
          按批执行时需上一批 completed 后才能执行下一批；已完成批次不可重复执行。每个写操作均带独立的 Idempotency-Key。
        </div>
      </div>

      <div class="card-block">
        <div class="block-title-row">
          <span class="block-title">进度</span>
          <el-tag v-if="polling.polling.value" type="warning" size="small">轮询中（900ms）</el-tag>
          <el-tag v-else-if="polling.progress.value" type="info" size="small">轮询已停止</el-tag>
        </div>

        <ErrorBlock
          v-if="polling.pollError.value"
          :error="polling.pollError.value"
          title="进度轮询失败"
          retry-text="重新轮询"
          @retry="polling.retry"
        />

        <template v-if="polling.progress.value">
          <el-descriptions :column="4" border class="mb">
            <el-descriptions-item label="运行状态">
              <EnumTag group="run_status" :value="polling.progress.value.status" />
            </el-descriptions-item>
            <el-descriptions-item label="当前批次">
              {{ displayValue(polling.progress.value.current_batch) }}
            </el-descriptions-item>
            <el-descriptions-item label="批次状态">
              <EnumTag
                v-if="polling.progress.value.current_batch_status"
                group="batch_status"
                :value="polling.progress.value.current_batch_status"
              />
              <span v-else>—</span>
            </el-descriptions-item>
            <el-descriptions-item label="当前梯度（分数）">
              {{ displayValue(polling.progress.value.current_tier) }}
            </el-descriptions-item>
            <el-descriptions-item label="当前志愿轮次">
              {{ displayValue(polling.progress.value.current_choice_order) }}
            </el-descriptions-item>
            <el-descriptions-item label="已处理考生数">
              {{ displayValue(polling.progress.value.processed_students) }}
            </el-descriptions-item>
            <el-descriptions-item label="已录取数">
              {{ displayValue(polling.progress.value.admitted_count) }}
            </el-descriptions-item>
            <el-descriptions-item label="考生总数">
              {{ displayValue(polling.progress.value.total_students) }}
            </el-descriptions-item>
          </el-descriptions>
          <el-table :data="polling.progress.value.batches || []" border size="small">
            <el-table-column label="批次" width="100">
              <template #default="{ row }">第 {{ row.batch }} 批</template>
            </el-table-column>
            <el-table-column label="批次状态" width="120">
              <template #default="{ row }">
                <EnumTag group="batch_status" :value="row.status" />
              </template>
            </el-table-column>
            <el-table-column label="已录取数" width="120">
              <template #default="{ row }">{{ displayValue(row.admitted_count) }}</template>
            </el-table-column>
            <el-table-column label="批次剩余（后端汇总）" min-width="160">
              <template #default="{ row }">{{ displayValue(row.remaining_quota) }}</template>
            </el-table-column>
          </el-table>
          <div class="muted small mt">进度数据全部来自后端轮询接口，页面不按本地计时器推算。</div>
        </template>
        <el-empty v-else description="暂无进度数据" :image-size="60" />
      </div>

      <div class="card-block">
        <div class="block-title-row">
          <span class="block-title">结果与导出</span>
        </div>
        <div class="toolbar">
          <el-button @click="goResults('results-students')">考生结果</el-button>
          <el-button @click="goResults('results-plans')">计划结果</el-button>
          <el-button @click="goResults('results-junior')">初中名额</el-button>
          <el-button @click="goResults('run-stats')">统计</el-button>
          <el-button @click="goResults('run-compare')">运行对比</el-button>
        </div>
        <div class="toolbar">
          <el-button :loading="exportingType === 'students'" :disabled="Boolean(exportingType)" @click="exportCsv('students')">
            导出考生 CSV
          </el-button>
          <el-button :loading="exportingType === 'plans'" :disabled="Boolean(exportingType)" @click="exportCsv('plans')">
            导出计划 CSV
          </el-button>
          <el-button :loading="exportingType === 'transfers'" :disabled="Boolean(exportingType)" @click="exportCsv('transfers')">
            导出结转 CSV
          </el-button>
          <el-button :loading="exportingType === 'stats'" :disabled="Boolean(exportingType)" @click="exportCsv('stats')">
            导出统计 CSV
          </el-button>
        </div>
        <div class="muted small">
          仅支持 CSV（UTF-8 with BOM）。如后端返回 JSON/HTML 错误体，前端会提示且不会保存为 .csv。
        </div>
        <el-alert
          v-if="recon && recon.passed === false"
          title="对账未通过：结果页与统计页已被阻断，请先处理不一致项。"
          type="error"
          :closable="false"
          show-icon
          class="mt"
        />
      </div>

      <el-tabs v-model="activeTab" class="run-tabs" @tab-change="handleTabChange">
        <el-tab-pane label="计划余额" name="balances">
          <div class="toolbar">
            <el-select v-model="balanceFilters.batch" style="width: 150px" @change="onBalanceBatchChange">
              <el-option label="第一批" :value="1" />
              <el-option label="第二批" :value="2" />
              <el-option label="第三批" :value="3" />
              <el-option label="第四批" :value="4" />
            </el-select>
            <el-select
              v-model="balanceFilters.high_school_id"
              placeholder="高中"
              clearable
              filterable
              style="width: 200px"
              @change="onBalanceBatchChange"
            >
              <el-option
                v-for="item in meta.options.high_schools"
                :key="item.id"
                :label="item.name"
                :value="item.id"
              />
            </el-select>
            <el-select
              v-model="balanceFilters.only_remaining"
              placeholder="仅看有余额"
              clearable
              style="width: 160px"
              @change="onBalanceBatchChange"
            >
              <el-option label="仅看余额 > 0" value="true" />
            </el-select>
          </div>
          <el-alert
            v-if="Number(balanceFilters.batch) === 2"
            title="第二批按「高中 + 初中」展示，不能汇总为单高中。"
            type="info"
            :closable="false"
            show-icon
            class="mb"
          />
          <el-alert
            v-else-if="Number(balanceFilters.batch) === 4"
            title="第四批不接收结转，transferred_in 固定为 0。"
            type="info"
            :closable="false"
            show-icon
            class="mb"
          />
          <ErrorBlock v-if="balanceError" :error="balanceError" title="余额加载失败" @retry="loadBalanceList" />
          <el-table :data="balanceRows" v-loading="balanceLoading" border size="small">
            <el-table-column prop="high_school_name" label="高中" min-width="150" />
            <el-table-column v-if="isQuotaBatch" prop="junior_school_name" label="初中" min-width="130" />
            <el-table-column prop="initial_quota" label="初始计划数" width="110" />
            <el-table-column v-if="!isQuotaBatch" prop="transferred_in" label="转入" width="90" />
            <el-table-column v-if="!isQuotaBatch" prop="transferred_out" label="转出" width="90" />
            <el-table-column prop="admitted_count" label="已录取" width="90" />
            <el-table-column prop="remaining_quota" label="剩余（后端值）" width="120" />
            <template #empty>
              <el-empty description="该批次暂无余额数据" :image-size="60" />
            </template>
          </el-table>
          <div class="pager">
            <el-pagination
              background
              layout="total, sizes, prev, pager, next"
              :total="balanceTotal"
              :current-page="balancePage"
              :page-size="balancePageSize"
              :page-sizes="[20, 50, 100]"
              @current-change="onBalancePageChange"
              @size-change="onBalanceSizeChange"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="结转流水" name="transfers">
          <div class="toolbar">
            <el-select
              v-model="transferFilters.from_batch"
              placeholder="来源批次"
              clearable
              style="width: 150px"
              @change="onTransferFilterChange"
            >
              <el-option v-for="batch in [1, 2, 3]" :key="batch" :label="`第 ${batch} 批`" :value="batch" />
            </el-select>
            <el-select
              v-model="transferFilters.to_batch"
              placeholder="目标批次"
              clearable
              style="width: 150px"
              @change="onTransferFilterChange"
            >
              <el-option v-for="batch in [2, 3]" :key="batch" :label="`第 ${batch} 批`" :value="batch" />
            </el-select>
            <el-select
              v-model="transferFilters.high_school_id"
              placeholder="高中"
              clearable
              filterable
              style="width: 200px"
              @change="onTransferFilterChange"
            >
              <el-option
                v-for="item in meta.options.high_schools"
                :key="item.id"
                :label="item.name"
                :value="item.id"
              />
            </el-select>
          </div>
          <ErrorBlock v-if="transferError" :error="transferError" title="结转流水加载失败" @retry="loadTransferList" />
          <el-table :data="transferRows" v-loading="transferLoading" border size="small">
            <el-table-column prop="id" label="ID" width="90" />
            <el-table-column prop="high_school_name" label="高中" min-width="150" />
            <el-table-column label="来源批次" width="110">
              <template #default="{ row }">第 {{ row.from_batch }} 批</template>
            </el-table-column>
            <el-table-column label="目标批次" width="110">
              <template #default="{ row }">第 {{ row.to_batch }} 批</template>
            </el-table-column>
            <el-table-column label="金额" width="100">
              <template #default="{ row }">{{ displayValue(row.amount) }}</template>
            </el-table-column>
            <el-table-column prop="remark" label="备注" min-width="160" />
            <el-table-column label="创建时间" min-width="170">
              <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无结转流水" :image-size="60" />
            </template>
          </el-table>
          <div class="pager">
            <el-pagination
              background
              layout="total, sizes, prev, pager, next"
              :total="transferTotal"
              :current-page="transferPage"
              :page-size="transferPageSize"
              :page-sizes="[20, 50, 100]"
              @current-change="onTransferPageChange"
              @size-change="onTransferSizeChange"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="事件日志" name="events">
          <div class="toolbar">
            <el-select v-model="eventFilters.batch" placeholder="批次" clearable style="width: 120px">
              <el-option v-for="batch in [1, 2, 3, 4]" :key="batch" :label="`第 ${batch} 批`" :value="batch" />
            </el-select>
            <el-select v-model="eventFilters.event_type" placeholder="事件类型" clearable style="width: 150px">
              <el-option
                v-for="item in meta.enums.event_type"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
            <el-select v-model="eventFilters.result" placeholder="结果" clearable style="width: 120px">
              <el-option
                v-for="item in meta.enums.event_result"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
            <el-input v-model="eventFilters.keyword" placeholder="关键字/考生编号" clearable style="width: 180px" />
            <el-button type="primary" @click="loadEvents(true)">查询</el-button>
            <el-button @click="resetEventFilters">重置</el-button>
            <div class="spacer" />
            <span class="muted small">已加载 {{ events.length }} / {{ eventsTotal }} 条</span>
          </div>
          <ErrorBlock
            v-if="eventsError"
            :error="eventsError"
            title="事件日志加载失败（不影响主流程）"
            @retry="loadEvents(events.length === 0)"
          />
          <el-table :data="events" v-loading="eventsLoading" border size="small">
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="批次" width="80">
              <template #default="{ row }">{{ displayValue(row.batch) }}</template>
            </el-table-column>
            <el-table-column label="梯度" width="80">
              <template #default="{ row }">{{ displayValue(row.tier) }}</template>
            </el-table-column>
            <el-table-column label="志愿" width="80">
              <template #default="{ row }">{{ displayValue(row.choice_order) }}</template>
            </el-table-column>
            <el-table-column label="事件" width="110">
              <template #default="{ row }">{{ meta.labelOf('event_type', row.event_type) }}</template>
            </el-table-column>
            <el-table-column label="结果" width="90">
              <template #default="{ row }">
                <EnumTag v-if="row.result" group="event_result" :value="row.result" />
                <span v-else>—</span>
              </template>
            </el-table-column>
            <el-table-column prop="student_no" label="考生编号" width="120" />
            <el-table-column prop="high_school_name" label="高中" min-width="140" />
            <el-table-column prop="message" label="说明" min-width="220" />
            <template #empty>
              <el-empty description="暂无事件日志" :image-size="60" />
            </template>
          </el-table>
          <div v-if="eventsHasMore" class="load-more">
            <el-button :loading="eventsLoading" @click="loadEvents(false)">加载更多</el-button>
          </div>
          <div v-else-if="events.length" class="muted small load-more">已加载全部日志</div>
        </el-tab-pane>

        <el-tab-pane label="对账" name="reconciliation">
          <div class="toolbar">
            <el-button :loading="reconLoading" @click="loadReconciliation">重新对账</el-button>
          </div>
          <ErrorBlock v-if="reconError" :error="reconError" title="对账失败" @retry="loadReconciliation" />
          <template v-if="recon">
            <el-alert
              :title="recon.passed ? '对账通过（passed=true）' : `对账未通过（passed=false），运行 ID：${recon.run_id}`"
              :type="recon.passed ? 'success' : 'error'"
              :closable="false"
              show-icon
              class="mb"
            />
            <el-table :data="recon.checks || []" border size="small">
              <el-table-column label="检查项" min-width="180">
                <template #default="{ row }">{{ row.code }}</template>
              </el-table-column>
              <el-table-column label="结果" width="100">
                <template #default="{ row }">
                  <el-tag :type="row.passed ? 'success' : 'danger'" size="small">
                    {{ row.passed ? '通过' : '未通过' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="message" label="说明" min-width="240" />
            </el-table>
            <div v-if="!recon.passed" class="muted small mt">
              对账失败时结果页与统计页将被阻断；前端不会自行修正或忽略不一致项。
            </div>
          </template>
          <el-empty v-else-if="!reconLoading" description="尚未对账，点击「重新对账」开始" :image-size="60" />
        </el-tab-pane>
      </el-tabs>
    </template>
  </div>
</template>

<style scoped>
.mb {
  margin-bottom: 12px;
}

.mt {
  margin-top: 10px;
}

.small {
  font-size: 12px;
}

.block-title {
  font-weight: 600;
}

.block-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.run-tabs {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 0 16px 16px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.load-more {
  display: flex;
  justify-content: center;
  margin-top: 12px;
}
</style>
