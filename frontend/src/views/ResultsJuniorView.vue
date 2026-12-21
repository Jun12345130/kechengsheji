<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { resultApi, runApi } from '@/api'
import { useMetaStore } from '@/stores/meta'
import { useReconciliationGate } from '@/composables/useReconciliationGate'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { displayValue } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const meta = useMetaStore()

const runIdRef = computed(() => Number(route.params.runId))
const juniorIdRef = computed(() => (route.params.juniorSchoolId ? Number(route.params.juniorSchoolId) : null))
const gate = useReconciliationGate(runIdRef)

const selectedId = ref(juniorIdRef.value)
const data = ref(null)
const loading = ref(false)
const error = ref(null)

async function load() {
  if (!juniorIdRef.value) {
    data.value = null
    error.value = null
    return
  }
  loading.value = true
  error.value = null
  data.value = null
  try {
    data.value = await resultApi.juniorSchool(runIdRef.value, juniorIdRef.value)
  } catch (err) {
    error.value = err
  } finally {
    loading.value = false
  }
}

function viewSchool() {
  if (!selectedId.value) return
  router.push({
    name: 'results-junior',
    params: { runId: runIdRef.value, juniorSchoolId: selectedId.value },
  })
}

watch(
  () => gate.passed.value,
  (passed) => {
    if (passed) load()
  },
)

watch(juniorIdRef, (value) => {
  selectedId.value = value
  if (gate.passed.value) load()
})

// 可选初中必须取“该运行所属版本”的选项：不传版本会拿到最新版本的初中主键，
// 后端按 run.data_version 查该初中会 404（project.md D21）
async function loadOptionsForRun() {
  if (!runIdRef.value) return
  try {
    const runData = await runApi.get(runIdRef.value)
    await meta.loadOptions({ data_version_id: runData?.data_version_id || undefined })
  } catch {
    // 选项加载失败不阻断对账；下拉为空时页面已有提示文案
  }
}

watch(runIdRef, () => {
  loadOptionsForRun()
})

onMounted(() => {
  gate.check()
  loadOptionsForRun()
})
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>初中名额</h2>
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
      <div class="card-block">
        <div class="toolbar">
          <el-select v-model="selectedId" placeholder="选择初中" filterable style="width: 260px">
            <el-option
              v-for="item in meta.options.junior_schools"
              :key="item.id"
              :label="item.name"
              :value="item.id"
            />
          </el-select>
          <el-button type="primary" :disabled="!selectedId" @click="viewSchool">查看名额使用情况</el-button>
        </div>
        <div v-if="!meta.options.junior_schools.length" class="muted small">
          可选初中列表为空；如后端未就绪或当前版本无数据，请稍后重试。
        </div>
      </div>

      <ErrorBlock v-if="error" :error="error" title="初中名额加载失败" @retry="load" />
      <el-result
        v-if="error?.isNotFound"
        icon="warning"
        title="初中名额不存在"
        sub-title="该初中在此运行下没有名额记录。"
      />

      <div v-if="!juniorIdRef" class="card-block">
        <el-empty description="请选择一所初中查看名额使用情况" :image-size="70" />
      </div>

      <div v-if="data" class="card-block" v-loading="loading">
        <div class="block-title">{{ data.junior_school?.name || '—' }}</div>
        <el-table :data="data.plans || []" border size="small">
          <el-table-column prop="high_school_name" label="高中" min-width="160" />
          <el-table-column prop="initial_quota" label="初始名额" width="110" />
          <el-table-column prop="admitted_count" label="已录取" width="100" />
          <el-table-column prop="remaining_quota" label="剩余（后端值）" width="130" />
          <template #empty>
            <el-empty description="该初中暂无名额计划" :image-size="60" />
          </template>
        </el-table>
        <div class="muted small mt">名额使用与余额均由后端返回，前端不进行本地计算。</div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.mt {
  margin-top: 8px;
}

.small {
  font-size: 12px;
}

.block-title {
  font-weight: 600;
  margin-bottom: 10px;
}
</style>