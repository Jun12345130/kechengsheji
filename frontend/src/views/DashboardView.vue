<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { dataVersionApi, healthApi, planApi, runApi, studentApi } from '@/api'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import { formatDateTime } from '@/utils/format'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'

const router = useRouter()
const app = useAppStore()
const versionScopeText = computed(() => {
  if (app.currentDataVersion?.version_no) return `版本 ${app.currentDataVersion.version_no}`
  return app.currentDataVersionId ? '顶栏所选版本' : '未选版本（最新版本）'
})

const session = useSessionStore()
const canBasic = computed(() => session.can('can_view_basic_data'))
const canRuns = computed(() => session.can('can_view_runs'))
const canRules = computed(() => session.can('can_view_rules'))
const canImports = computed(() => session.can('can_view_imports'))
const showStudents = computed(() => canBasic.value)
const showRuns = computed(() => canRuns.value)

const counts = reactive({ versions: null, students: null, plans: null, runs: null })
const countErrors = reactive({ versions: null, students: null, plans: null, runs: null })

const health = reactive({ loading: false, data: null, error: null })
const recent = ref([])
const recentLoading = ref(false)
const recentError = ref(null)

async function loadCount(key, fetcher) {
  countErrors[key] = null
  try {
    const data = await fetcher()
    counts[key] = data?.count ?? 0
  } catch (error) {
    counts[key] = null
    countErrors[key] = error
  }
}

async function loadHealth() {
  health.loading = true
  health.error = null
  try {
    health.data = await healthApi.check()
  } catch (error) {
    health.data = null
    health.error = error
  } finally {
    health.loading = false
  }
}

async function loadRecent() {
  recentLoading.value = true
  recentError.value = null
  try {
    const data = await runApi.list({ page: 1, page_size: 5 })
    recent.value = data?.results || []
  } catch (error) {
    recentError.value = error
  } finally {
    recentLoading.value = false
  }
}

// 考生/招生计划数量属于版本数据：必须按顶栏所选版本统计，否则会拿“最新版本”的数量冒充所选版本（project.md D21）
function loadVersionCounts() {
  const dataVersionId = app.currentDataVersionId || undefined
  loadCount('students', () => studentApi.list({ page: 1, page_size: 1, data_version_id: dataVersionId }))
  loadCount('plans', () => planApi.list({ page: 1, page_size: 1, data_version_id: dataVersionId }))
}

onMounted(() => {
  loadHealth()
  if (showRuns.value) {
    loadRecent()
    loadCount('runs', () => runApi.list({ page: 1, page_size: 1 }))
  }
  loadCount('versions', () => dataVersionApi.list({ page: 1, page_size: 1 }))
  if (showStudents.value) {
    loadVersionCounts()
  }
})

watch(
  () => [app.currentDataVersionId, app.refreshKey],
  () => {
    if (showStudents.value) loadVersionCounts()
  },
)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>总览</h2>
      <span class="sub">数据准备 → 规则参数 → 预检 → 投档 → 结果与对账</span>
    </div>

    <div class="card-block">
      <div class="toolbar" style="margin-bottom: 0">
        <strong>后端健康检查</strong>
        <el-tag v-if="health.loading" type="info" size="small">检查中…</el-tag>
        <el-tag v-else-if="health.data" type="success" size="small">服务正常</el-tag>
        <el-tag v-else-if="health.error" type="danger" size="small">不可用</el-tag>
        <span v-if="health.data" class="muted">{{ health.data.status || 'ok' }}</span>
        <span v-if="health.error" class="muted">{{ health.error.message }}</span>
        <span class="spacer" />
        <el-button size="small" :loading="health.loading" @click="loadHealth">重新检查</el-button>
      </div>
    </div>

    <div class="stat-grid">
      <div class="stat-card">
        <div class="label">数据版本</div>
        <div class="value">{{ counts.versions ?? '—' }}</div>
        <div v-if="countErrors.versions" class="muted">加载失败：{{ countErrors.versions.message }}</div>
      </div>
      <div v-if="showStudents" class="stat-card">
        <div class="label">考生</div>
        <div class="value">{{ counts.students ?? '—' }}</div>
        <div class="muted" style="font-size: 12px">{{ versionScopeText }}</div>
        <div v-if="countErrors.students" class="muted">加载失败：{{ countErrors.students.message }}</div>
      </div>
      <div v-if="showStudents" class="stat-card">
        <div class="label">招生计划</div>
        <div class="value">{{ counts.plans ?? '—' }}</div>
        <div class="muted" style="font-size: 12px">{{ versionScopeText }}</div>
        <div v-if="countErrors.plans" class="muted">加载失败：{{ countErrors.plans.message }}</div>
      </div>
      <div v-if="showRuns" class="stat-card">
        <div class="label">运行次数</div>
        <div class="value">{{ counts.runs ?? '—' }}</div>
        <div v-if="countErrors.runs" class="muted">加载失败：{{ countErrors.runs.message }}</div>
      </div>
    </div>

    <div class="card-block">
      <div class="toolbar">
        <strong>快捷入口</strong>
      </div>
      <div class="toolbar" style="margin-bottom: 0">
        <el-button @click="router.push('/data-versions')">数据版本</el-button>
        <el-button v-if="showStudents" @click="router.push('/base-data/students')">考生数据</el-button>
        <el-button v-if="canImports" @click="router.push('/imports')">数据导入</el-button>
        <el-button v-if="canRules" @click="router.push('/rule-configs')">规则参数</el-button>
        <el-button v-if="showRuns" type="primary" @click="router.push('/runs')">投档运行</el-button>
      </div>
    </div>

    <div v-if="showRuns" class="card-block">
      <div class="toolbar">
        <strong>最近运行</strong>
        <span class="spacer" />
        <el-button size="small" @click="loadRecent">刷新</el-button>
      </div>
      <ErrorBlock :error="recentError" title="运行记录加载失败" @retry="loadRecent" />
      <el-table v-loading="recentLoading" :data="recent" size="small" empty-text="暂无运行记录">
        <el-table-column prop="run_no" label="运行编号" min-width="160" />
        <el-table-column prop="data_version_no" label="数据版本" min-width="130" />
        <el-table-column label="模式" width="100">
          <template #default="{ row }">{{ row.mode === 'by_batch' ? '按批执行' : '全部执行' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }"><EnumTag group="run_status" :value="row.status" /></template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="router.push(`/runs/${row.id}`)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>
