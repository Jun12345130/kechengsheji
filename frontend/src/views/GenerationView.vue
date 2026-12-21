<script setup>
import { computed, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { generationApi } from '@/api'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { showError } from '@/utils/feedback'

const app = useAppStore()
const session = useSessionStore()

const formRef = ref()
const form = reactive({
  seed: 20261201,
  junior_schools: 2,
  high_schools: 4,
  students: 120,
  batch3_school_count: 2,
  batch4_school_count: 2,
  quota_per_junior: 10,
})

const rules = {
  seed: [{ required: true, message: '请填写 seed', trigger: 'blur' }],
  junior_schools: [{ required: true, message: '请填写初中数量', trigger: 'blur' }],
  high_schools: [{ required: true, message: '请填写高中数量', trigger: 'blur' }],
  students: [{ required: true, message: '请填写考生数量', trigger: 'blur' }],
}

const submitting = ref(false)
const result = ref(null)
const error = ref(null)

const canWrite = computed(() => session.can('can_write_imports'))
const hasVersion = computed(() => Boolean(app.currentDataVersionId))
const locked = computed(() => app.currentDataVersion?.status === 'locked')
const frozen = computed(() => Boolean(app.currentDataVersion?.data_frozen))
const canSubmit = computed(() => canWrite.value && hasVersion.value && !locked.value && !frozen.value && !submitting.value)

async function submit() {
  if (!canWrite.value) {
    ElMessage.warning('当前为只读账号，无法执行数据生成')
    return
  }
  if (!app.currentDataVersionId) {
    ElMessage.warning('请先在顶部选择数据版本')
    return
  }
  if (locked.value || frozen.value) {
    ElMessage.warning(locked.value ? '当前数据版本已锁定，不能生成数据' : '当前数据版本已冻结，请先申请解冻并经管理员审批')
    return
  }
  if (submitting.value) return
  submitting.value = true
  try {
    await formRef.value.validate()
  } catch {
    submitting.value = false
    return
  }

  try {
    await ElMessageBox.confirm(
      '数据生成会清空目标版本现有的高中、初中、考生、计划、资格与志愿数据，且不可撤销。确认继续？',
      '生成数据确认',
      { type: 'warning', confirmButtonText: '确认生成', cancelButtonText: '取消' },
    )
  } catch {
    submitting.value = false
    return
  }

  error.value = null
  try {
    const data = await generationApi.create({
      data_version_id: app.currentDataVersionId,
      seed: Number(form.seed),
      scale: {
        junior_schools: Number(form.junior_schools),
        high_schools: Number(form.high_schools),
        students: Number(form.students),
      },
      options: {
        batch3_school_count: Number(form.batch3_school_count),
        batch4_school_count: Number(form.batch4_school_count),
        quota_per_junior: Number(form.quota_per_junior),
      },
    })
    result.value = data
    ElMessage.success('数据生成完成')
    app.bumpRefresh()
    app.loadCurrentVersion().catch(() => {})
  } catch (err) {
    error.value = err
    showError(err, '数据生成失败')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>数据生成</h2>
      <span class="sub">固定 seed 可复现；建议考生规模 50～300</span>
    </div>

    <el-alert
      v-if="!canWrite"
      title="当前角色只读：界面不提供数据生成入口。"
      type="info"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-else-if="frozen"
      title="当前数据版本已冻结，不能生成数据。请由数据管理员在数据版本页申请解冻并经超级管理员审批。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-if="canWrite && !hasVersion"
      title="请先在顶部选择数据版本，生成的数据将写入该版本。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-else-if="canWrite && locked"
      title="当前数据版本已锁定，不能生成数据。请先复制为新版本。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />

    <div v-if="canWrite" class="card-block">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="150px" class="gen-form">
        <el-form-item label="seed">
          <el-input-number v-model="form.seed" :min="1" :step="1" :controls="false" style="width: 220px" />
          <span class="muted small ml">相同 seed + 规模参数将生成相同数据</span>
        </el-form-item>
        <el-form-item label="初中数量" prop="junior_schools">
          <el-input-number v-model="form.junior_schools" :min="1" :max="200" style="width: 220px" />
        </el-form-item>
        <el-form-item label="高中数量" prop="high_schools">
          <el-input-number v-model="form.high_schools" :min="1" :max="200" style="width: 220px" />
        </el-form-item>
        <el-form-item label="考生数量" prop="students">
          <el-input-number v-model="form.students" :min="1" :max="1000" style="width: 220px" />
          <span class="muted small ml">验收建议 50～300</span>
        </el-form-item>
        <el-form-item label="第三批高中数量">
          <el-input-number v-model="form.batch3_school_count" :min="0" :max="200" style="width: 220px" />
        </el-form-item>
        <el-form-item label="第四批高中数量">
          <el-input-number v-model="form.batch4_school_count" :min="0" :max="200" style="width: 220px" />
        </el-form-item>
        <el-form-item label="每初中名额数">
          <el-input-number v-model="form.quota_per_junior" :min="0" :max="500" style="width: 220px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="submitting" :disabled="!canSubmit" @click="submit">
            生成数据
          </el-button>
        </el-form-item>
      </el-form>
    </div>

    <ErrorBlock v-if="canWrite && error" :error="error" title="数据生成失败" />

    <div v-if="canWrite && result" class="card-block">
      <div class="block-title">生成结果</div>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="任务 ID">{{ result.id ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ result.status ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="seed">{{ result.seed ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="初中数">{{ result.counts?.junior_schools ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="高中数">{{ result.counts?.high_schools ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="考生数">{{ result.counts?.students ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="计划数">{{ result.counts?.plans ?? '—' }}</el-descriptions-item>
        <el-descriptions-item label="志愿数">{{ result.counts?.choices ?? '—' }}</el-descriptions-item>
      </el-descriptions>
      <div class="muted small mt">
        生成完成后，基础数据列表会在下次进入时自动刷新；如需查看可前往「基础数据」。
      </div>
    </div>
  </div>
</template>

<style scoped>
.gen-form {
  max-width: 780px;
}

.mb {
  margin-bottom: 12px;
}

.ml {
  margin-left: 8px;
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
</style>
