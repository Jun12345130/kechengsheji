<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { runApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import StatsChart from '@/components/StatsChart.vue'
import { useReconciliationGate } from '@/composables/useReconciliationGate'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { displayValue, formatPercent } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const meta = useMetaStore()

const runIdRef = computed(() => Number(route.params.runId))
const gate = useReconciliationGate(runIdRef)

const stats = ref(null)
const loading = ref(false)
const error = ref(null)

const overview = computed(() => stats.value?.overview || {})
const byBatch = computed(() => stats.value?.by_batch || [])
const scoreDistribution = computed(() => stats.value?.score_distribution || [])
const minScoreByPlan = computed(() => (stats.value?.min_score_by_plan || []).filter((item) => item.min_admitted_score !== null && item.min_admitted_score !== undefined))

const batchPoints = computed(() => byBatch.value.map((item) => ({
  name: batchLabel(item.batch),
  value: item.admitted_count ?? 0,
})))
const scorePoints = computed(() => scoreDistribution.value.map((item) => ({
  name: item.range,
  value: item.count ?? 0,
})))
const planPoints = computed(() => minScoreByPlan.value.map((item) => {
  // V202 去主键化：图例/横轴用业务键（高中 · 第N批[ · 第二批初中]），不展示 plan_id
  const junior = item.junior_school_name ? ` · ${item.junior_school_name}` : ''
  return {
    name: `${item.high_school_name || ''} · 第${item.batch}批${junior}`,
    value: item.min_admitted_score,
  }
}))

function batchLabel(batch) {
  return meta.labelOf('batch', batch)
}

async function load() {
  loading.value = true
  error.value = null
  stats.value = null
  try {
    stats.value = await runApi.stats(runIdRef.value)
  } catch (err) {
    error.value = err
  } finally {
    loading.value = false
  }
}

watch(
  () => gate.passed.value,
  (passed) => {
    if (passed) load()
  },
)

gate.check()
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>统计</h2>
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
      title="对账接口调用失败，统计暂不可展示"
      retry-text="重新对账"
      @retry="gate.check"
    />

    <template v-else-if="gate.blocked.value">
      <el-result icon="error" title="对账未通过，统计已被阻断" :sub-title="`运行 ID：${gate.report.value?.run_id}`" />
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
      <ErrorBlock v-if="error" :error="error" title="统计加载失败" @retry="load" />

      <div v-if="loading" class="card-block" v-loading="true" style="min-height: 200px" />

      <template v-else-if="stats">
        <div class="stat-grid">
          <div class="stat-card">
            <div class="label">考生总数</div>
            <div class="value">{{ displayValue(overview.total_students) }}</div>
          </div>
          <div class="stat-card">
            <div class="label">已录取考生</div>
            <div class="value">{{ displayValue(overview.admitted_students) }}</div>
          </div>
          <div class="stat-card">
            <div class="label">未录取考生</div>
            <div class="value">{{ displayValue(overview.not_admitted_students) }}</div>
          </div>
          <div class="stat-card">
            <div class="label">计划总数</div>
            <div class="value">{{ displayValue(overview.total_plans) }}</div>
          </div>
          <div class="stat-card">
            <div class="label">录取总数</div>
            <div class="value">{{ displayValue(overview.admitted_count) }}</div>
          </div>
          <div class="stat-card">
            <div class="label">完成率</div>
            <div class="value">{{ formatPercent(overview.completion_rate) }}</div>
          </div>
        </div>

        <StatsChart
          title="各批次录取人数"
          :points="batchPoints"
          metric="录取人数"
          color="#2563eb"
          allow-share
        />
        <StatsChart
          title="分数段分布"
          :points="scorePoints"
          metric="人数"
          color="#16a34a"
          allow-share
          :rotate="30"
        />
        <StatsChart
          title="各计划最低录取分"
          :points="planPoints"
          metric="最低录取分"
          color="#f59e0b"
          :rotate="35"
          :height="340"
        >
          <div class="muted small mt">最低录取分是录取结果，不是投档门槛。</div>
        </StatsChart>

        <div class="card-block">
          <div class="block-title">批次明细（后端聚合）</div>
          <el-table :data="byBatch" border size="small" empty-text="暂无批次统计">
            <el-table-column label="批次" width="120">
              <template #default="{ row }">{{ batchLabel(row.batch) }}</template>
            </el-table-column>
            <el-table-column prop="plan_count" label="计划数" width="120" />
            <el-table-column prop="admitted_count" label="录取数" width="120" />
            <el-table-column label="完成率" width="120">
              <template #default="{ row }">{{ formatPercent(row.completion_rate) }}</template>
            </el-table-column>
          </el-table>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.small {
  font-size: 12px;
}

.mt {
  margin-top: 8px;
}

.block-title {
  font-weight: 600;
  margin-bottom: 8px;
}
</style>