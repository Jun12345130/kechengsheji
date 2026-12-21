<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { importApi } from '@/api'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { showError } from '@/utils/feedback'

const ENTITY_OPTIONS = [
  { value: 'high_schools', label: '高中' },
  { value: 'junior_schools', label: '初中' },
  { value: 'students', label: '考生' },
  { value: 'plans', label: '招生计划' },
  { value: 'qualifications', label: '自主招生资格' },
  { value: 'choices', label: '志愿' },
]

const app = useAppStore()
const session = useSessionStore()

const form = reactive({ entity: 'students' })
const file = ref(null)
const fileList = ref([])
const uploading = ref(false)
const templateLoading = ref(false)
const result = ref(null)
const error = ref(null)
const lastDryRun = ref(true)

const canWrite = computed(() => session.can('can_write_imports'))
const hasVersion = computed(() => Boolean(app.currentDataVersionId))
const locked = computed(() => app.currentDataVersion?.status === 'locked')
const frozen = computed(() => Boolean(app.currentDataVersion?.data_frozen))
const canSubmit = computed(() => canWrite.value && hasVersion.value && !locked.value && !frozen.value && Boolean(file.value) && !uploading.value)
const canConfirm = computed(() => canSubmit.value && result.value?.dry_run === true && Number(result.value?.valid) > 0)

function handleChange(uploadFile, uploadFiles) {
  file.value = uploadFile?.raw || null
  fileList.value = uploadFiles.slice(-1)
  result.value = null
  error.value = null
}

function handleRemove() {
  file.value = null
  fileList.value = []
  result.value = null
  error.value = null
}

// 切换数据类型或数据版本后，旧文件的校验结果不再有效，必须重新选择并校验
watch(
  [() => form.entity, () => app.currentDataVersionId],
  () => {
    result.value = null
    error.value = null
    file.value = null
    fileList.value = []
  },
)

async function downloadTemplate() {
  templateLoading.value = true
  try {
    const { filename } = await importApi.downloadTemplate(form.entity)
    ElMessage.success(`模板已下载：${filename}`)
  } catch (err) {
    showError(err, '模板下载失败')
  } finally {
    templateLoading.value = false
  }
}

async function doUpload(dryRun) {
  if (!canWrite.value) {
    ElMessage.warning('当前为只读账号，无法执行导入')
    return
  }
  if (!app.currentDataVersionId) {
    ElMessage.warning('请先在顶部选择数据版本')
    return
  }
  if (locked.value || frozen.value) {
    ElMessage.warning(locked.value ? '当前数据版本已锁定，不能导入' : '当前数据版本已冻结，请先申请解冻并经管理员审批')
    return
  }
  if (!file.value) {
    ElMessage.warning('请选择要导入的文件')
    return
  }
  if (uploading.value) return

  uploading.value = true
  error.value = null
  lastDryRun.value = dryRun
  try {
    const formData = new FormData()
    formData.append('entity', form.entity)
    formData.append('data_version_id', String(app.currentDataVersionId))
    formData.append('file', file.value)
    formData.append('dry_run', dryRun ? 'true' : 'false')
    const data = await importApi.upload(formData)
    result.value = { ...data, dry_run: dryRun }
    if (dryRun) {
      ElMessage.success('校验完成，请确认结果后再正式导入')
    } else {
      ElMessage.success(`导入完成：成功 ${data?.imported ?? 0} 行，跳过 ${data?.skipped ?? 0} 行`)
      app.bumpRefresh()
      app.loadCurrentVersion().catch(() => {})
    }
  } catch (err) {
    error.value = err
    if (err?.code === 'IMPORT_NO_VALID_ROWS') {
      ElMessage.error(err.message || '全部行均不合法，未导入任何数据')
    } else if (err?.code === 'DATA_FROZEN' || err?.code === 'DATA_VERSION_LOCKED') {
      ElMessage.error(err.message || '当前数据版本不可导入')
    } else {
      showError(err, '导入失败')
    }
  } finally {
    uploading.value = false
  }
}

async function confirmImport() {
  if (!canConfirm.value) return
  try {
    await ElMessageBox.confirm(
      `将按校验结果正式导入「${ENTITY_OPTIONS.find((item) => item.value === form.entity)?.label}」，非法行会被跳过。确认继续？`,
      '正式导入确认',
      { type: 'warning', confirmButtonText: '确认导入', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  doUpload(false)
}
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>数据导入</h2>
      <span class="sub">先校验（dry_run）再正式导入，允许部分成功</span>
    </div>

    <el-alert
      v-if="!canWrite"
      title="当前角色只读：可下载导入模板；界面不提供上传、校验或正式导入入口。"
      type="info"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-if="canWrite && !hasVersion"
      title="请先在顶部选择数据版本，导入需要绑定目标数据版本。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-else-if="canWrite && locked"
      title="当前数据版本已锁定，不能导入。请先复制为新版本。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-else-if="canWrite && frozen"
      title="当前数据版本已冻结，不能导入。请由数据管理员在数据版本页申请解冻并经超级管理员审批。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />

    <div class="card-block">
      <el-form label-width="120px" class="import-form">
        <el-form-item label="数据类型">
          <el-select v-model="form.entity" style="width: 240px" :disabled="uploading">
            <el-option v-for="item in ENTITY_OPTIONS" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button class="ml" :loading="templateLoading" :disabled="uploading" @click="downloadTemplate">
            下载模板
          </el-button>
        </el-form-item>
        <template v-if="canWrite">
        <el-form-item label="目标数据版本">
          <span v-if="app.currentDataVersion">
            {{ app.currentDataVersion.version_no }}（ID {{ app.currentDataVersion.id }}）
          </span>
          <span v-else-if="app.currentDataVersionId">#{{ app.currentDataVersionId }}</span>
          <span v-else class="muted">未选择</span>
        </el-form-item>
        <el-form-item label="导入文件">
          <el-upload
            v-model:file-list="fileList"
            :auto-upload="false"
            :limit="1"
            accept=".csv"
            :disabled="uploading || !canWrite"
            :on-change="handleChange"
            :on-remove="handleRemove"
          >
            <el-button :disabled="uploading || !canWrite">选择文件</el-button>
            <template #tip>
              <div class="muted small">支持 .csv（UTF-8 或 GBK）；先校验不会写库。</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item>
          <el-button
            type="primary"
            :loading="uploading"
            :disabled="!canSubmit"
            @click="doUpload(true)"
          >
            校验文件（dry_run）
          </el-button>
          <el-button
            type="success"
            :loading="uploading"
            :disabled="!canConfirm"
            @click="confirmImport"
          >
            确认正式导入
          </el-button>
        </el-form-item>
        </template>
      </el-form>
    </div>

    <ErrorBlock v-if="canWrite && error" :error="error" title="导入请求失败" @retry="doUpload(lastDryRun)" />

    <template v-if="canWrite && result">
      <div class="stat-grid">
        <div class="stat-card">
          <div class="label">状态</div>
          <div class="value"><EnumTag group="import_status" :value="result.status" /></div>
        </div>
        <div class="stat-card">
          <div class="label">总行数</div>
          <div class="value">{{ result.total ?? 0 }}</div>
        </div>
        <div class="stat-card">
          <div class="label">合法行（valid）</div>
          <div class="value">{{ result.valid ?? 0 }}</div>
        </div>
        <div class="stat-card">
          <div class="label">非法行（invalid）</div>
          <div class="value">{{ result.invalid ?? 0 }}</div>
        </div>
        <div class="stat-card">
          <div class="label">已入库（imported）</div>
          <div class="value">{{ result.imported ?? 0 }}</div>
        </div>
        <div class="stat-card">
          <div class="label">已跳过（skipped）</div>
          <div class="value">{{ result.skipped ?? 0 }}</div>
        </div>
      </div>

      <el-alert
        v-if="result.dry_run"
        :title="`仅校验，未写库。合法 ${result.valid ?? 0} 行，非法 ${result.invalid ?? 0} 行；确认后可正式导入。`"
        type="info"
        :closable="false"
        show-icon
        class="mb"
      />
      <el-alert
        v-else-if="Number(result.skipped) > 0"
        :title="`部分成功：成功 ${result.imported ?? 0} 行，跳过 ${result.skipped ?? 0} 行（非法行未入库）。`"
        type="warning"
        :closable="false"
        show-icon
        class="mb"
      />
      <el-alert
        v-else
        title="导入完成：全部行已成功入库。"
        type="success"
        :closable="false"
        show-icon
        class="mb"
      />

      <div class="card-block">
        <div class="block-title">逐行错误（{{ result.errors?.length || 0 }}）</div>
        <el-table :data="result.errors || []" border size="small" empty-text="无错误行">
          <el-table-column prop="row" label="行号" width="90" />
          <el-table-column prop="field" label="字段" width="140" />
          <el-table-column prop="code" label="错误码" width="160" />
          <el-table-column prop="message" label="说明" min-width="220" />
          <el-table-column prop="raw" label="原始值" min-width="120" />
        </el-table>
      </div>
    </template>
  </div>
</template>

<style scoped>
.import-form {
  max-width: 760px;
}

.mb {
  margin-bottom: 12px;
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
</style>
