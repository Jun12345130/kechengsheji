<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { dataVersionApi } from '@/api'
import { usePagedList } from '@/composables/usePagedList'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import { formatDateTime } from '@/utils/format'
import { showError } from '@/utils/feedback'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'

const app = useAppStore()
const session = useSessionStore()

const list = usePagedList(dataVersionApi.list, { ordering: '' })

const createDialog = reactive({ visible: false, saving: false })
const createFormRef = ref(null)
const createForm = reactive({ year: new Date().getFullYear(), seed: null, remark: '' })
const createFieldErrors = ref({})
const createRules = {
  year: [{ required: true, message: '请输入招生年份', trigger: 'blur' }],
}

function fieldErrorText(prop) {
  const value = createFieldErrors.value?.[prop]
  if (!value) return ''
  return Array.isArray(value) ? value.join('；') : String(value)
}

const cloneDialog = reactive({ visible: false, saving: false, remark: '', source: null })

onMounted(() => {
  list.load()
})

function openCreate() {
  if (!session.isOperator) return
  createForm.year = new Date().getFullYear()
  createForm.seed = null
  createForm.remark = ''
  createFieldErrors.value = {}
  createDialog.visible = true
}

async function submitCreate() {
  if (createDialog.saving) return
  createDialog.saving = true
  createFieldErrors.value = {}
  const valid = await createFormRef.value?.validate().catch(() => false)
  if (!valid) {
    createDialog.saving = false
    return
  }
  try {
    const data = await dataVersionApi.create({
      year: createForm.year,
      seed: createForm.seed === null || createForm.seed === undefined ? null : createForm.seed,
      remark: createForm.remark || null,
    })
    ElMessage.success('数据版本已创建')
    createDialog.visible = false
    list.load()
    app.bumpRefresh()
    if (data?.id) {
      await app.setCurrentVersion(data.id).catch(() => {})
    }
  } catch (error) {
    if (error?.fieldErrors) createFieldErrors.value = error.fieldErrors
    showError(error, '创建数据版本失败')
  } finally {
    createDialog.saving = false
  }
}

function openClone(row) {
  if (!session.isOperator) return
  cloneDialog.source = row
  cloneDialog.remark = ''
  cloneDialog.visible = true
}

async function submitClone() {
  if (cloneDialog.saving || !cloneDialog.source) return
  cloneDialog.saving = true
  try {
    const data = await dataVersionApi.clone(cloneDialog.source.id, {
      remark: cloneDialog.remark || null,
    })
    ElMessage.success('已复制为新数据版本，原版本保持锁定')
    cloneDialog.visible = false
    list.load()
    app.bumpRefresh()
    if (data?.id) {
      await app.setCurrentVersion(data.id).catch(() => {})
    }
  } catch (error) {
    showError(error, '复制数据版本失败')
    if (error?.isConflict) app.loadCurrentVersion().catch(() => {})
  } finally {
    cloneDialog.saving = false
  }
}

async function useAsCurrent(row) {
  try {
    await app.setCurrentVersion(row.id)
    ElMessage.success(`当前数据版本已切换为 ${row.version_no}`)
  } catch (error) {
    showError(error, '切换数据版本失败')
  }
}
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>数据版本</h2>
      <span class="sub">运行开始后版本会锁定；锁定后只能复制为新版本继续编辑（派生版本仅允许改志愿与规则参数，用于调整前后对比）</span>
    </div>

    <div class="card-block">
      <div class="toolbar" style="margin-bottom: 0">
        <el-tooltip :disabled="session.isOperator" content="只读账号无写权限" placement="top">
          <span>
            <el-button type="primary" :disabled="!session.isOperator" @click="openCreate">新建数据版本</el-button>
          </span>
        </el-tooltip>
        <span class="spacer" />
        <el-button :loading="list.loading.value" @click="list.load()">刷新</el-button>
      </div>
    </div>

    <ErrorBlock :error="list.error.value" title="数据版本加载失败" @retry="list.load()" />

    <div class="card-block">
      <el-table v-loading="list.loading.value" :data="list.rows.value" size="small" empty-text="暂无数据版本">
        <el-table-column prop="version_no" label="版本号" min-width="150">
          <template #default="{ row }">
            <span>{{ row.version_no }}</span>
            <el-tag v-if="row.id === app.currentDataVersionId" type="success" size="small" style="margin-left: 6px">当前</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="year" label="年份" width="80" />
        <el-table-column prop="seed" label="seed" width="110">
          <template #default="{ row }">{{ row.seed ?? '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><EnumTag group="data_version_status" :value="row.status" /></template>
        </el-table-column>
        <el-table-column prop="student_count" label="考生数" width="90" />
        <el-table-column label="来源" min-width="160">
          <template #default="{ row }">
            <template v-if="row.is_derived">
              <el-tag type="warning" size="small" effect="plain" style="margin-right: 6px">派生</el-tag>
              <span>{{ row.source_version_no }}</span>
            </template>
            <span v-else class="muted">原始版本</span>
          </template>
        </el-table-column>
        <el-table-column prop="high_school_count" label="高中数" width="90" />
        <el-table-column prop="junior_school_count" label="初中数" width="90" />
        <el-table-column label="创建时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="锁定时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.locked_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="210" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :disabled="row.id === app.currentDataVersionId" @click="useAsCurrent(row)">
              设为当前
            </el-button>
            <el-tooltip
              :disabled="session.isOperator && row.status === 'locked'"
              :content="row.status === 'locked' ? '只读账号无写权限' : '只有已锁定的版本可以复制'"
              placement="top"
            >
              <span>
                <el-button
                  link
                  type="warning"
                  size="small"
                  :disabled="!session.isOperator || row.status !== 'locked'"
                  @click="openClone(row)"
                >
                  复制为新版本
                </el-button>
              </span>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>

      <div class="toolbar" style="margin-top: 12px; margin-bottom: 0; justify-content: flex-end">
        <el-pagination
          background
          layout="total, sizes, prev, pager, next"
          :total="list.total.value"
          :current-page="list.page.value"
          :page-size="list.pageSize.value"
          :page-sizes="[10, 20, 50, 100]"
          @current-change="list.onPageChange"
          @size-change="list.onSizeChange"
        />
      </div>
    </div>

    <el-dialog v-model="createDialog.visible" title="新建数据版本" width="480px" :close-on-click-modal="false">
      <el-form ref="createFormRef" :model="createForm" :rules="createRules" label-width="100px">
        <el-form-item label="招生年份" prop="year" :error="fieldErrorText('year')">
          <el-input-number v-model="createForm.year" :min="2000" :max="2100" :disabled="createDialog.saving" />
        </el-form-item>
        <el-form-item label="seed" :error="fieldErrorText('seed')">
          <el-input-number
            v-model="createForm.seed"
            :min="0"
            :controls="false"
            placeholder="可选，用于固定随机数据"
            :disabled="createDialog.saving"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="createForm.remark" type="textarea" :rows="3" maxlength="200" show-word-limit :disabled="createDialog.saving" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="createDialog.saving" @click="createDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="createDialog.saving" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="cloneDialog.visible" title="复制为新数据版本" width="480px" :close-on-click-modal="false">
      <el-alert
        v-if="cloneDialog.source"
        :title="`将基于 ${cloneDialog.source.version_no} 复制全部基础数据，生成一个新的草稿版本。原版本不会被解锁。派生版本只允许修改志愿与规则参数，高中、初中、考生、招生计划、自主招生资格均为只读。`"
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
      />
      <el-form label-width="70px">
        <el-form-item label="备注">
          <el-input v-model="cloneDialog.remark" type="textarea" :rows="3" maxlength="200" show-word-limit :disabled="cloneDialog.saving" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="cloneDialog.saving" @click="cloneDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="cloneDialog.saving" @click="submitClone">确认复制</el-button>
      </template>
    </el-dialog>
  </div>
</template>