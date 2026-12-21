<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

import { ruleApi } from '@/api'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'
import { displayValue, formatDateTime } from '@/utils/format'
import { showError } from '@/utils/feedback'

const app = useAppStore()
const session = useSessionStore()

const formRef = ref()
const form = reactive({
  city_control_line: 492,
  g1_mode: 'top10_percent',
  first_tier_line: null,
  tier_gap: 40,
})

const rules = {
  city_control_line: [{ required: true, message: '请填写全市最低控制线', trigger: 'blur' }],
  tier_gap: [{ required: true, message: '请填写梯度间隔', trigger: 'blur' }],
}

const loading = ref(false)
const saving = ref(false)
const previewing = ref(false)
const loadError = ref(null)
const saveError = ref(null)
const previewError = ref(null)
const reviewSaving = ref(false)
const reviewNote = ref('')
const saved = ref(null)
const preview = ref(null)
const logs = ref([])
const logsLoading = ref(false)
const logsError = ref(null)

const canWrite = computed(() => session.can('can_save_rules'))
const canApprove = computed(() => session.can('can_approve_rules'))
const isRuleManager = computed(() => session.role === 'rule_manager')
const hasVersion = computed(() => Boolean(app.currentDataVersionId))
const locked = computed(() => app.currentDataVersion?.status === 'locked')
const isManual = computed(() => form.g1_mode === 'manual')
const displayConfig = computed(() => preview.value || saved.value)
const approvalStatus = computed(() => saved.value?.approval_status || 'missing')
const pending = computed(() => saved.value?.pending || null)
const hasPending = computed(() => Boolean(pending.value) && approvalStatus.value === 'pending')
const hasRejected = computed(() => Boolean(pending.value) && approvalStatus.value === 'rejected')

function applyConfig(data) {
  if (!data) return
  saved.value = data
  if (data.g1_mode) form.g1_mode = data.g1_mode
  if (data.city_control_line !== null && data.city_control_line !== undefined) {
    form.city_control_line = data.city_control_line
  }
  if (data.tier_gap !== null && data.tier_gap !== undefined) form.tier_gap = data.tier_gap
  form.first_tier_line = data.first_tier_line ?? null
}

async function loadConfig() {
  if (!app.currentDataVersionId) {
    saved.value = null
    logs.value = []
    return
  }
  loading.value = true
  loadError.value = null
  try {
    const data = await ruleApi.current({ data_version_id: app.currentDataVersionId })
    applyConfig(data)
    reviewNote.value = ''
    loadLogs()
  } catch (err) {
    if (err?.isNotFound) {
      saved.value = null
    } else {
      loadError.value = err
      showError(err, '规则参数加载失败')
    }
  } finally {
    loading.value = false
  }
}

async function loadLogs() {
  if (!app.currentDataVersionId) {
    logs.value = []
    return
  }
  logsLoading.value = true
  logsError.value = null
  try {
    const data = await ruleApi.logs({ data_version_id: app.currentDataVersionId })
    logs.value = data?.results || []
  } catch (err) {
    logsError.value = err
  } finally {
    logsLoading.value = false
  }
}

function buildPayload() {
  const payload = {
    data_version_id: app.currentDataVersionId,
    city_control_line: Number(form.city_control_line),
    g1_mode: form.g1_mode,
    tier_gap: Number(form.tier_gap),
  }
  if (isManual.value) payload.first_tier_line = Number(form.first_tier_line)
  return payload
}

async function validateForm() {
  try {
    await formRef.value.validate()
  } catch {
    return false
  }
  if (isManual.value && (form.first_tier_line === null || form.first_tier_line === undefined || form.first_tier_line === '')) {
    ElMessage.warning('manual 模式必须填写第一梯度线')
    return false
  }
  return true
}

async function doPreview() {
  if (previewing.value) return
  if (!hasVersion.value) {
    ElMessage.warning('请先在顶部选择数据版本')
    return
  }
  previewing.value = true
  previewError.value = null
  try {
    if (!(await validateForm())) return
    const data = await ruleApi.previewTiers(buildPayload())
    preview.value = data
    ElMessage.success('梯度线预览成功（未保存）')
  } catch (err) {
    previewError.value = err
    if (err?.code === 'G1_NO_STUDENTS') {
      ElMessage.error('考生数为 0，无法生成 G₁（G1_NO_STUDENTS），请先生成或导入考生数据')
    } else {
      showError(err, '梯度线预览失败')
    }
  } finally {
    previewing.value = false
  }
}

async function save() {
  if (!canWrite.value) {
    ElMessage.warning('当前角色不能保存规则参数')
    return
  }
  if (locked.value) {
    ElMessage.warning('当前数据版本已锁定，不能保存或提交规则参数')
    return
  }
  if (!hasVersion.value) {
    ElMessage.warning('请先在顶部选择数据版本')
    return
  }
  if (saving.value) return
  saving.value = true
  saveError.value = null
  try {
    if (!(await validateForm())) return
    const data = await ruleApi.save(buildPayload())
    applyConfig(data)
    preview.value = null
    if (data?.submitted) {
      ElMessage.success('规则修改已提交审批，等待超级管理员审批通过后生效')
    } else {
      ElMessage.success('规则参数已保存并立即生效')
    }
    loadLogs()
  } catch (err) {
    saveError.value = err
    if (err?.isConflict) {
      ElMessage.error(err.message || '状态冲突，请刷新后重试')
    } else if (err?.code === 'G1_NO_STUDENTS') {
      ElMessage.error('考生数为 0，无法生成 G₁（G1_NO_STUDENTS）')
    } else {
      showError(err, '规则参数保存失败')
    }
  } finally {
    saving.value = false
  }
}

async function review(decision) {
  if (!canApprove.value || !hasVersion.value || reviewSaving.value) return
  reviewSaving.value = true
  try {
    const note = reviewNote.value.trim()
    const data = await ruleApi.review({
      data_version_id: app.currentDataVersionId,
      decision,
      note,
    })
    applyConfig(data)
    reviewNote.value = ''
    preview.value = null
    ElMessage.success(decision === 'approve' ? '已审批通过，新规则生效' : '已驳回该规则修改，原生效规则不变')
    loadLogs()
  } catch (err) {
    showError(err, '规则审批失败')
  } finally {
    reviewSaving.value = false
  }
}

function snapshotText(snapshot) {
  if (!snapshot) return '—'
  return `L=${displayValue(snapshot.city_control_line)}，G₁=${displayValue(snapshot.first_tier_line)}，Δ=${displayValue(snapshot.tier_gap)}，梯度线=[${(snapshot.tier_lines || []).join('、') || '—'}]`
}

function handleModeChange() {
  if (!isManual.value) form.first_tier_line = null
}

watch(() => app.currentDataVersionId, () => {
  preview.value = null
  loadConfig()
})

onMounted(loadConfig)
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>规则参数</h2>
      <span class="sub">梯度线全部由后端计算，前端只展示；规则修改需经超级管理员审批</span>
    </div>

    <el-alert
      v-if="!hasVersion"
      title="请先在顶部选择数据版本，规则参数需要绑定数据版本。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-if="!canWrite"
      title="当前角色只读：可以查看规则、梯度线与审批记录；界面不提供保存或提交入口。"
      type="info"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-else-if="isRuleManager && !locked"
      title="规则管理员保存后仅提交审批：待超级管理员审批通过后才生效，审批前仍沿用当前已生效规则；审批期间不能创建投档运行。"
      type="info"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-else-if="canApprove && !locked"
      title="超级管理员保存规则将立即生效并记为已审批；审批规则管理员的待审批修改请使用下方“待审批规则”区域。"
      type="info"
      :closable="false"
      show-icon
      class="mb"
    />
    <el-alert
      v-if="locked"
      title="当前数据版本已锁定，规则参数不可修改、不可审批。请先复制为新版本（或由数据管理员创建新草稿版本）。"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    />

    <ErrorBlock v-if="loadError" :error="loadError" title="规则参数加载失败" :show-retry="false" />
    <ErrorBlock v-if="saveError" :error="saveError" title="规则参数保存失败" :show-retry="false" />

    <div v-if="canWrite" class="card-block" v-loading="loading">
      <div class="toolbar">
        <strong>当前生效规则</strong>
        <EnumTag group="rule_approval_status" :value="approvalStatus" />
        <span v-if="saved?.updated_by" class="muted small">
          最近更新：{{ saved.updated_by }} · {{ formatDateTime(saved.updated_at) }}
        </span>
      </div>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="160px" class="rule-form">
        <el-form-item label="G₁ 生成方式" prop="g1_mode">
          <el-radio-group v-model="form.g1_mode" :disabled="!canWrite || locked" @change="handleModeChange">
            <el-radio label="top10_percent">前 10% 自动生成（top10_percent）</el-radio>
            <el-radio label="manual">手动指定（manual）</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="全市最低控制线 L" prop="city_control_line">
          <el-input-number
            v-model="form.city_control_line"
            :min="0"
            :max="750"
            :disabled="!canWrite || locked"
            style="width: 220px"
          />
          <span class="muted small ml">考生总分低于 L 不参与录取</span>
        </el-form-item>
        <el-form-item v-if="isManual" label="第一梯度线 G₁">
          <el-input-number
            v-model="form.first_tier_line"
            :min="0"
            :max="750"
            :disabled="!canWrite || locked"
            style="width: 220px"
          />
          <span class="muted small ml">manual 模式必填，且不得低于 L</span>
        </el-form-item>
        <el-form-item v-else label="第一梯度线 G₁">
          <span class="muted">由后端按前 10% 规则计算回填，前端不自行推导</span>
        </el-form-item>
        <el-form-item label="梯度间隔 Δ" prop="tier_gap">
          <el-input-number
            v-model="form.tier_gap"
            :min="1"
            :max="200"
            :disabled="!canWrite || locked"
            style="width: 220px"
          />
        </el-form-item>
        <el-form-item>
          <el-button :loading="previewing" :disabled="!hasVersion" @click="doPreview">预览梯度线</el-button>
          <el-button
            v-if="canWrite"
            type="primary"
            :loading="saving"
            :disabled="locked || !hasVersion"
            @click="save"
          >
            {{ isRuleManager ? '提交规则审批' : '保存规则参数（立即生效）' }}
          </el-button>
        </el-form-item>
      </el-form>
      <div v-if="!canWrite" class="muted small">
        当前角色为只读（或被审批约束）；写操作需数据准备/审批完成后由对应角色执行。
      </div>
    </div>

    <ErrorBlock v-if="previewError" :error="previewError" title="梯度线预览失败" :show-retry="false" />

    <div v-if="displayConfig" class="card-block">
      <div class="block-title">
        {{ preview ? '梯度线预览结果（未保存）' : '当前已保存的规则参数' }}
      </div>
      <el-descriptions :column="2" border class="mb">
        <el-descriptions-item label="G₁ 生成方式">
          {{ displayConfig.g1_mode === 'manual' ? '手动指定（manual）' : '前 10%（top10_percent）' }}
        </el-descriptions-item>
        <el-descriptions-item label="参与计算考生数 N">
          {{ displayValue(displayConfig.student_count) }}
        </el-descriptions-item>
        <el-descriptions-item label="截取名次 k（g1_rank）">
          {{ displayValue(displayConfig.g1_rank) }}
        </el-descriptions-item>
        <el-descriptions-item label="第一梯度线 G₁">
          {{ displayValue(displayConfig.first_tier_line) }}
        </el-descriptions-item>
        <el-descriptions-item label="梯度间隔 Δ">
          {{ displayValue(displayConfig.tier_gap) }}
        </el-descriptions-item>
        <el-descriptions-item label="全市最低控制线 L">
          {{ displayValue(displayConfig.city_control_line) }}
        </el-descriptions-item>
      </el-descriptions>
      <div class="block-title">完整梯度线（后端返回）</div>
      <div v-if="displayConfig.tier_lines?.length" class="tier-lines">
        <el-tag v-for="(line, index) in displayConfig.tier_lines" :key="index" size="large" class="tier-tag">
          {{ line }}
        </el-tag>
      </div>
      <el-empty v-else description="暂无梯度线数据" :image-size="60" />
      <div class="muted small mt">
        说明：梯度线、G₁、截取名次均由后端计算；前端不按 Δ 自行推导，也不能修改。
      </div>
    </div>

    <div v-if="hasPending || hasRejected" class="card-block">
      <div class="toolbar">
        <strong>{{ hasPending ? '待审批规则（尚未生效）' : '最近一次提交（已驳回）' }}</strong>
        <EnumTag group="rule_approval_status" :value="approvalStatus" />
      </div>
      <el-alert
        v-if="hasPending"
        :title="`由 ${saved?.submitted_by || '规则管理员'} 于 ${formatDateTime(saved?.submitted_at)} 提交；审批通过前不生效，且期间不能创建运行。`"
        type="warning"
        :closable="false"
        show-icon
        class="mb"
      />
      <el-alert
        v-else
        :title="`由 ${saved?.submitted_by || '规则管理员'} 提交，于 ${formatDateTime(saved?.reviewed_at)} 被 ${saved?.reviewed_by || '管理员'} 驳回${saved?.review_note ? '：' + saved.review_note : ''}。`"
        type="error"
        :closable="false"
        show-icon
        class="mb"
      />
      <el-descriptions :column="2" border class="mb">
        <el-descriptions-item label="待审批 L">{{ displayValue(pending?.city_control_line) }}</el-descriptions-item>
        <el-descriptions-item label="待审批 G₁ 模式">
          {{ pending?.g1_mode === 'manual' ? '手动指定（manual）' : '前 10%（top10_percent）' }}
        </el-descriptions-item>
        <el-descriptions-item label="待审批 G₁">{{ displayValue(pending?.first_tier_line) }}</el-descriptions-item>
        <el-descriptions-item label="待审批 Δ">{{ displayValue(pending?.tier_gap) }}</el-descriptions-item>
        <el-descriptions-item label="待审批 N / k">
          {{ displayValue(pending?.student_count) }} / {{ displayValue(pending?.g1_rank) }}
        </el-descriptions-item>
        <el-descriptions-item label="待审批梯度线">
          <span>{{ (pending?.tier_lines || []).join('、') || '—' }}</span>
        </el-descriptions-item>
      </el-descriptions>
      <template v-if="hasPending && canApprove">
        <el-form label-width="90px" class="review-form">
          <el-form-item label="审批意见">
            <el-input v-model="reviewNote" type="textarea" :rows="2" maxlength="200" show-word-limit placeholder="可选，例如：同意按新梯度执行" :disabled="reviewSaving" />
          </el-form-item>
          <el-form-item>
            <el-button type="success" :loading="reviewSaving" @click="review('approve')">审批通过</el-button>
            <el-button type="danger" :loading="reviewSaving" @click="review('reject')">审批驳回</el-button>
          </el-form-item>
        </el-form>
      </template>
      <div v-else-if="hasPending" class="muted small">当前角色不能审批，请等待超级管理员处理。</div>
    </div>

    <div class="card-block">
      <div class="toolbar">
        <strong>规则审批与修改记录</strong>
        <span class="muted small">保留管理员直接保存、规则管理员提交、审批通过/驳回等操作</span>
        <span class="spacer" />
        <el-button size="small" :loading="logsLoading" @click="loadLogs">刷新</el-button>
      </div>
      <ErrorBlock v-if="logsError" :error="logsError" title="规则记录加载失败" @retry="loadLogs" />
      <el-table v-loading="logsLoading" :data="logs" size="small" empty-text="暂无规则修改记录">
        <el-table-column label="时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="动作" width="150">
          <template #default="{ row }">
            <el-tag size="small" :type="row.action === 'approve' || row.action === 'save' ? 'success' : row.action === 'reject' ? 'danger' : 'warning'">
              {{ row.action_label || row.action }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="operator" label="操作人" width="110">
          <template #default="{ row }">{{ row.operator || '—' }}</template>
        </el-table-column>
        <el-table-column prop="reviewer" label="审批人" width="110">
          <template #default="{ row }">{{ row.reviewer || '—' }}</template>
        </el-table-column>
        <el-table-column prop="note" label="说明" min-width="150" show-overflow-tooltip />
        <el-table-column label="参数快照（变更后）" min-width="280" show-overflow-tooltip>
          <template #default="{ row }">{{ snapshotText(row.after) }}</template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.rule-form {
  max-width: 820px;
}

.review-form {
  max-width: 700px;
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

.tier-lines {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.tier-tag {
  font-size: 15px;
}
</style>
