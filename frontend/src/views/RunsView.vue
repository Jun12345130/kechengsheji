<script setup>
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { runApi } from '@/api'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import { useMetaStore } from '@/stores/meta'
import { usePagedList } from '@/composables/usePagedList'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { formatDateTime, displayValue } from '@/utils/format'
import { showError } from '@/utils/feedback'

const router = useRouter()
const app = useAppStore()
const session = useSessionStore()
const meta = useMetaStore()

const list = usePagedList((params) => runApi.list(params), { status: '', data_version_id: '' })

const createVisible = ref(false)
const createSubmitting = ref(false)
const createForm = reactive({ mode: 'all' })

const canWrite = computed(() => session.isOperator)
const hasVersion = computed(() => Boolean(app.currentDataVersionId))
const locked = computed(() => app.currentDataVersion?.status === 'locked')
const canCreate = computed(() => canWrite.value && hasVersion.value && !locked.value)

function modeLabel(mode) {
  if (mode === 'all') return '一次跑完（all）'
  if (mode === 'by_batch') return '按批执行（by_batch）'
  return displayValue(mode)
}

function openCreate() {
  if (!canWrite.value) {
    ElMessage.warning('当前为只读账号，无法创建运行')
    return
  }
  if (!app.currentDataVersionId) {
    ElMessage.warning('请先在顶部选择数据版本')
    return
  }
  if (locked.value) {
    ElMessage.warning('当前数据版本已锁定，请先复制为新版本再创建运行')
    return
  }
  createForm.mode = 'all'
  createVisible.value = true
}

async function submitCreate() {
  if (createSubmitting.value) return
  createSubmitting.value = true
  try {
    const data = await runApi.create({
      data_version_id: app.currentDataVersionId,
      mode: createForm.mode,
    })
    createVisible.value = false
    ElMessage.success(`运行已创建：${data?.run_no || data?.id}`)
    app.bumpRefresh()
    if (data?.id) {
      router.push({ name: 'run-detail', params: { runId: data.id } })
    } else {
      list.load()
    }
  } catch (err) {
    if (err?.code === 'RUN_IN_PROGRESS') {
      ElMessage.error('该数据版本已有运行中的任务（RUN_IN_PROGRESS），请先完成或取消')
    } else if (err?.code === 'DATA_VERSION_NOT_READY') {
      ElMessage.error('数据版本不存在或数据不完整（DATA_VERSION_NOT_READY）')
    } else {
      showError(err, '创建运行失败')
    }
    list.load()
  } finally {
    createSubmitting.value = false
  }
}

function goDetail(row) {
  router.push({ name: 'run-detail', params: { runId: row.id } })
}
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>投档运行</h2>
      <span class="sub">运行记录与服务端分页</span>
    </div>

    <div class="toolbar">
      <el-select v-model="list.filters.status" placeholder="运行状态" clearable style="width: 160px">
        <el-option
          v-for="item in meta.enums.run_status"
          :key="item.value"
          :label="item.label"
          :value="item.value"
        />
      </el-select>
      <el-input
        v-model.number="list.filters.data_version_id"
        placeholder="数据版本 ID"
        clearable
        style="width: 160px"
      />
      <el-button type="primary" @click="list.load({ resetPage: true })">查询</el-button>
      <el-button @click="list.resetFilters()">重置</el-button>
      <div class="spacer" />
      <el-button type="success" :disabled="!canCreate" @click="openCreate">新建运行</el-button>
    </div>

    <el-alert
      v-if="!canWrite"
      title="当前为只读账号（viewer），可以查看运行记录，但不能创建或执行运行。"
      type="info"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-else-if="locked"
      title="当前数据版本已锁定，无法新建运行。请在「数据版本」中复制为新版本。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />

    <ErrorBlock v-if="list.error.value" :error="list.error.value" title="运行列表加载失败" @retry="list.load()" />

    <div class="card-block">
      <el-table :data="list.rows.value" v-loading="list.loading.value" border>
        <el-table-column prop="run_no" label="运行编号" min-width="170" />
        <el-table-column prop="data_version_no" label="数据版本" min-width="140">
          <template #default="{ row }">
            {{ row.data_version_no || displayValue(row.data_version_id) }}
          </template>
        </el-table-column>
        <el-table-column label="模式" width="150">
          <template #default="{ row }">{{ modeLabel(row.mode) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <EnumTag group="run_status" :value="row.status" />
          </template>
        </el-table-column>
        <el-table-column label="当前批次" width="100">
          <template #default="{ row }">
            {{ row.current_batch === null || row.current_batch === undefined ? '—' : `第 ${row.current_batch} 批` }}
          </template>
        </el-table-column>
        <el-table-column label="操作人" min-width="120">
          <template #default="{ row }">{{ row.operator?.username || '—' }}</template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="primary" link @click="goDetail(row)">进入详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无运行记录" :image-size="70" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          background
          layout="total, sizes, prev, pager, next, jumper"
          :total="list.total.value"
          :current-page="list.page.value"
          :page-size="list.pageSize.value"
          :page-sizes="[10, 20, 50, 100]"
          @current-change="list.onPageChange"
          @size-change="list.onSizeChange"
        />
      </div>
    </div>

    <el-dialog v-model="createVisible" title="新建投档运行" width="480px">
      <el-alert
        :title="`将基于数据版本：${app.currentDataVersion?.version_no || '#' + app.currentDataVersionId}`"
        type="info"
        :closable="false"
        show-icon
        class="mb"
      />
      <el-form label-width="110px">
        <el-form-item label="执行模式">
          <el-radio-group v-model="createForm.mode">
            <el-radio label="all">一次跑完（all）</el-radio>
            <el-radio label="by_batch">按批执行（by_batch）</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <div class="muted small">
        创建后需在详情页执行预检，预检通过后才能执行投档。
      </div>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="createSubmitting" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.mb {
  margin-bottom: 12px;
}

.small {
  font-size: 12px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>