<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { dataVersionApi } from '@/api'
import { usePagedList } from '@/composables/usePagedList'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import { displayValue, formatDateTime } from '@/utils/format'
import { showError } from '@/utils/feedback'
import EnumTag from '@/components/EnumTag.vue'
import ErrorBlock from '@/components/ErrorBlock.vue'

const app = useAppStore()
const session = useSessionStore()

const list = usePagedList(dataVersionApi.list, { ordering: '' })

const isRuleManager = computed(() => session.role === 'rule_manager')
const canManage = computed(() => session.can('can_manage_versions'))
const canDelete = computed(() => session.can('can_delete_version'))
const canFreeze = computed(() => session.can('can_freeze_data'))
const canReviewUnfreeze = computed(() => session.can('can_review_unfreeze'))
const showUnfreezePanel = computed(() => canFreeze.value || canReviewUnfreeze.value)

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
const freezeDialog = reactive({ visible: false, saving: false, row: null, note: '' })
const unfreezeDialog = reactive({ visible: false, saving: false, row: null, reason: '' })
const reviewDialog = reactive({
  visible: false,
  saving: false,
  request: null,
  decision: 'approve',
  note: '',
})
const unfreezeRequests = ref([])
const unfreezeLoading = ref(false)
const unfreezeError = ref(null)

onMounted(() => {
  list.load()
  if (showUnfreezePanel.value) loadUnfreezeRequests()
})

function openCreate() {
  if (!canManage.value) return
  createForm.year = new Date().getFullYear()
  createForm.seed = null
  createForm.remark = ''
  createFieldErrors.value = {}
  createDialog.visible = true
}

async function submitCreate() {
  if (!canManage.value || createDialog.saving) return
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
      await app.setCurrentVersion(data.id, data).catch(() => {})
    }
  } catch (error) {
    if (error?.fieldErrors) createFieldErrors.value = error.fieldErrors
    showError(error, '创建数据版本失败')
  } finally {
    createDialog.saving = false
  }
}

function openClone(row) {
  if (!canManage.value || row.status !== 'locked') return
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
      await app.setCurrentVersion(data.id, data).catch(() => {})
    }
  } catch (error) {
    showError(error, '复制数据版本失败')
  } finally {
    cloneDialog.saving = false
  }
}

async function useAsCurrent(row) {
  try {
    await app.setCurrentVersion(row.id, row)
    ElMessage.success(`当前数据版本已切换为 ${row.version_no}`)
  } catch (error) {
    showError(error, '切换数据版本失败')
  }
}

function openFreeze(row) {
  if (!canFreeze.value) return
  freezeDialog.row = row
  freezeDialog.note = ''
  freezeDialog.visible = true
}

async function submitFreeze() {
  if (freezeDialog.saving || !freezeDialog.row) return
  freezeDialog.saving = true
  try {
    await dataVersionApi.freeze(freezeDialog.row.id, { note: freezeDialog.note || '' })
    ElMessage.success('数据版本已冻结：基础数据、导入与数据生成将不可修改（规则参数仍可提交审批）')
    freezeDialog.visible = false
    list.load()
    app.bumpRefresh()
    if (app.currentDataVersionId === freezeDialog.row.id) {
      app.loadCurrentVersion().catch(() => {})
    }
  } catch (error) {
    showError(error, '冻结数据版本失败')
  } finally {
    freezeDialog.saving = false
  }
}

function openUnfreeze(row) {
  if (!canFreeze.value) return
  unfreezeDialog.row = row
  unfreezeDialog.reason = ''
  unfreezeDialog.visible = true
}

async function submitUnfreeze() {
  if (unfreezeDialog.saving || !unfreezeDialog.row) return
  if (!unfreezeDialog.reason.trim()) {
    ElMessage.warning('请填写解冻原因')
    return
  }
  unfreezeDialog.saving = true
  try {
    await dataVersionApi.requestUnfreeze(unfreezeDialog.row.id, {
      reason: unfreezeDialog.reason.trim(),
    })
    ElMessage.success('解冻申请已提交，等待超级管理员审批')
    unfreezeDialog.visible = false
    list.load()
    loadUnfreezeRequests()
  } catch (error) {
    showError(error, '提交解冻申请失败')
  } finally {
    unfreezeDialog.saving = false
  }
}

async function handleLock(row) {
  if (!canDelete.value || row.status === 'locked') return
  try {
    await ElMessageBox.confirm(
      `确认手动锁定「${row.version_no}」？锁定后版本与数据都会冻结，不能继续修改，也不能申请解冻。`,
      '手动锁定数据版本',
      { type: 'warning', confirmButtonText: '确认锁定', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await dataVersionApi.lock(row.id)
    ElMessage.success('数据版本已锁定并冻结')
    list.load()
    app.bumpRefresh()
    if (app.currentDataVersionId === row.id) app.loadCurrentVersion().catch(() => {})
  } catch (error) {
    showError(error, '锁定数据版本失败')
  }
}

async function handleDelete(row) {
  if (!canDelete.value) return
  try {
    await ElMessageBox.confirm(
      `确认删除草稿版本「${row.version_no}」？其基础数据与导入/生成/规则记录会一并删除，且不可恢复。`,
      '删除数据版本',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await dataVersionApi.remove(row.id)
    ElMessage.success('数据版本已删除')
    list.load()
    app.bumpRefresh()
    if (app.currentDataVersionId === row.id) {
      app.currentDataVersion.value = null
      app.loadCurrentVersion().catch(() => {})
    }
  } catch (error) {
    showError(error, '删除数据版本失败')
  }
}

async function loadUnfreezeRequests() {
  if (!showUnfreezePanel.value) return
  unfreezeLoading.value = true
  unfreezeError.value = null
  try {
    const data = await dataVersionApi.unfreezeRequests({ page_size: 50 })
    unfreezeRequests.value = data?.results || []
  } catch (error) {
    unfreezeError.value = error
  } finally {
    unfreezeLoading.value = false
  }
}

function openReview(item, decision) {
  if (!canReviewUnfreeze.value || item.status !== 'pending') return
  reviewDialog.request = item
  reviewDialog.decision = decision
  reviewDialog.note = ''
  reviewDialog.visible = true
}

async function submitReview() {
  if (reviewDialog.saving || !reviewDialog.request) return
  reviewDialog.saving = true
  try {
    await dataVersionApi.reviewUnfreeze(reviewDialog.request.id, {
      decision: reviewDialog.decision,
      note: reviewDialog.note || '',
    })
    ElMessage.success(reviewDialog.decision === 'approve' ? '已批准解冻' : '已驳回解冻申请')
    reviewDialog.visible = false
    loadUnfreezeRequests()
    list.load()
    if (app.currentDataVersionId === reviewDialog.request.data_version_id) {
      app.loadCurrentVersion().catch(() => {})
    }
  } catch (error) {
    showError(error, '审批解冻申请失败')
  } finally {
    reviewDialog.saving = false
  }
}

function canRequestUnfreeze(row) {
  return canFreeze.value && row.status !== 'locked' && row.data_frozen && !row.pending_unfreeze
}

function showFreezeButton(row) {
  return canFreeze.value && row.status !== 'locked' && !row.data_frozen
}
</script>

<template>
  <div class="page">
    <div class="page-title">
      <h2>数据版本</h2>
      <span class="sub">
        {{ isRuleManager
          ? '规则管理员仅查看版本号、年份与状态（不展示考生、学校等数据计数）。'
          : '数据管理员维护版本并冻结数据；冻结后只读、需管理员审批才能解冻；运行开始会自动锁定并冻结版本；锁定/删除仅超级管理员可操作。' }}
      </span>
    </div>

    <el-alert
      v-if="session.isViewer"
      title="当前为只读账号（viewer）：可查看版本与冻结状态，但不能新建、复制、冻结、锁定或删除版本。"
      type="info"
      :closable="false"
      show-icon
      class="mb"
    />

    <div class="card-block">
      <div class="toolbar" style="margin-bottom: 0">
        <el-button v-if="canManage" type="primary" @click="openCreate">新建数据版本</el-button>
        <span class="spacer" />
        <el-button :loading="list.loading.value" @click="list.load()">刷新</el-button>
      </div>
    </div>

    <ErrorBlock :error="list.error.value" title="数据版本加载失败" @retry="list.load()" />

    <div class="card-block">
      <el-table v-loading="list.loading.value" :data="list.rows.value" size="small" empty-text="暂无数据版本">
        <el-table-column prop="version_no" label="版本号" min-width="170">
          <template #default="{ row }">
            <span>{{ row.version_no }}</span>
            <el-tag v-if="row.id === app.currentDataVersionId" type="success" size="small" style="margin-left: 6px">当前</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="year" label="年份" width="80" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><EnumTag group="data_version_status" :value="row.status" /></template>
        </el-table-column>
        <template v-if="!isRuleManager">
          <el-table-column label="数据冻结" width="150">
            <template #default="{ row }">
              <el-tag v-if="row.data_frozen" type="info" size="small" effect="plain">已冻结</el-tag>
              <el-tag v-else type="success" size="small" effect="plain">未冻结</el-tag>
              <el-tag v-if="row.pending_unfreeze" type="warning" size="small" effect="plain" style="margin-left: 4px">
                解冻待审批
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="seed" label="seed" width="110">
            <template #default="{ row }">{{ row.seed ?? '—' }}</template>
          </el-table-column>
          <el-table-column prop="student_count" label="考生数" width="80" />
          <el-table-column label="来源" min-width="150">
            <template #default="{ row }">
              <template v-if="row.is_derived">
                <el-tag type="warning" size="small" effect="plain" style="margin-right: 6px">派生</el-tag>
                <span>{{ row.source_version_no }}</span>
              </template>
              <span v-else class="muted">原始版本</span>
            </template>
          </el-table-column>
          <el-table-column prop="high_school_count" label="高中" width="70" />
          <el-table-column prop="junior_school_count" label="初中" width="70" />
          <el-table-column label="冻结说明" min-width="150">
            <template #default="{ row }">
              <span class="muted">{{ row.freeze_note || (row.data_frozen ? '—' : '') }}</span>
              <span v-if="row.data_frozen_by_name" class="muted">（{{ row.data_frozen_by_name }}）</span>
            </template>
          </el-table-column>
        </template>
        <el-table-column label="创建时间" min-width="160">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <template v-if="!isRuleManager">
          <el-table-column label="锁定时间" min-width="160">
            <template #default="{ row }">{{ formatDateTime(row.locked_at) }}</template>
          </el-table-column>
        </template>
        <el-table-column label="操作" :width="isRuleManager ? 100 : 430" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :disabled="row.id === app.currentDataVersionId" @click="useAsCurrent(row)">
              设为当前
            </el-button>
            <template v-if="!isRuleManager">
              <el-button
                v-if="canManage"
                link
                type="warning"
                size="small"
                :disabled="row.status !== 'locked'"
                :title="row.status !== 'locked' ? '只有已锁定的版本可以复制' : ''"
                @click="openClone(row)"
              >
                复制为新版本
              </el-button>
              <el-button v-if="showFreezeButton(row)" link type="primary" size="small" @click="openFreeze(row)">
                冻结数据
              </el-button>
              <el-button v-if="canRequestUnfreeze(row)" link type="warning" size="small" @click="openUnfreeze(row)">
                申请解冻
              </el-button>
              <el-button v-if="canDelete && row.status !== 'locked'" link type="danger" size="small" @click="handleLock(row)">
                手动锁定
              </el-button>
              <el-button
                v-if="canDelete && row.status !== 'locked' && !row.data_frozen"
                link
                type="danger"
                size="small"
                @click="handleDelete(row)"
              >
                删除
              </el-button>
            </template>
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

    <div v-if="showUnfreezePanel" class="card-block">
      <div class="toolbar">
        <strong>解冻申请</strong>
        <span class="muted small">
          {{ canReviewUnfreeze ? '超级管理员可审批数据管理员提交的解冻申请' : '数据管理员提交的解冻申请（仅显示本人提交）' }}
        </span>
        <span class="spacer" />
        <el-button size="small" :loading="unfreezeLoading" @click="loadUnfreezeRequests">刷新</el-button>
      </div>
      <ErrorBlock :error="unfreezeError" title="解冻申请加载失败" @retry="loadUnfreezeRequests" />
      <el-table v-loading="unfreezeLoading" :data="unfreezeRequests" size="small" empty-text="暂无解冻申请">
        <el-table-column label="版本" min-width="150">
          <template #default="{ row }">{{ row.data_version_no || `#${row.data_version_id}` }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }"><EnumTag group="unfreeze_status" :value="row.status" /></template>
        </el-table-column>
        <el-table-column prop="reason" label="解冻原因" min-width="180" show-overflow-tooltip />
        <el-table-column prop="requested_by" label="申请人" width="100" />
        <el-table-column label="申请时间" min-width="150">
          <template #default="{ row }">{{ formatDateTime(row.requested_at) }}</template>
        </el-table-column>
        <el-table-column prop="reviewed_by" label="审批人" width="100">
          <template #default="{ row }">{{ row.reviewed_by || '—' }}</template>
        </el-table-column>
        <el-table-column prop="review_note" label="审批意见" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.review_note || '—' }}</template>
        </el-table-column>
        <el-table-column v-if="canReviewUnfreeze" label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <template v-if="row.status === 'pending'">
              <el-button link type="success" size="small" @click="openReview(row, 'approve')">通过</el-button>
              <el-button link type="danger" size="small" @click="openReview(row, 'reject')">驳回</el-button>
            </template>
            <span v-else class="muted">已处理</span>
          </template>
        </el-table-column>
      </el-table>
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

    <el-dialog v-model="freezeDialog.visible" title="冻结数据版本" width="500px" :close-on-click-modal="false">
      <el-alert
        :title="`确认冻结「${freezeDialog.row?.version_no || ''}」？冻结后基础数据、导入与数据生成均不可修改；规则参数仍可设置但须经审批；如需修改基础数据，须由超级管理员审批解冻。`"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
      />
      <el-form label-width="80px">
        <el-form-item label="冻结说明">
          <el-input v-model="freezeDialog.note" type="textarea" :rows="3" maxlength="200" show-word-limit placeholder="如：数据已核对无误，交接给规则/投档流程" :disabled="freezeDialog.saving" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="freezeDialog.saving" @click="freezeDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="freezeDialog.saving" @click="submitFreeze">确认冻结</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="unfreezeDialog.visible" title="申请解冻" width="500px" :close-on-click-modal="false">
      <el-alert
        :title="`将向超级管理员申请解冻「${unfreezeDialog.row?.version_no || ''}」。审批通过前数据仍保持冻结。`"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
      />
      <el-form label-width="80px">
        <el-form-item label="解冻原因" required>
          <el-input v-model="unfreezeDialog.reason" type="textarea" :rows="3" maxlength="200" show-word-limit placeholder="请说明为什么需要解冻以及将修改哪些数据" :disabled="unfreezeDialog.saving" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="unfreezeDialog.saving" @click="unfreezeDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="unfreezeDialog.saving" @click="submitUnfreeze">提交申请</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="reviewDialog.visible" :title="reviewDialog.decision === 'approve' ? '批准解冻' : '驳回解冻申请'" width="500px" :close-on-click-modal="false">
      <el-alert
        :title="`${reviewDialog.decision === 'approve' ? '批准后该版本将解除冻结，数据管理员可以继续修改数据。' : '驳回后该版本继续保持冻结。'}`"
        :type="reviewDialog.decision === 'approve' ? 'warning' : 'info'"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
      />
      <el-form label-width="80px">
        <el-form-item label="审批意见">
          <el-input v-model="reviewDialog.note" type="textarea" :rows="3" maxlength="200" show-word-limit placeholder="可选" :disabled="reviewDialog.saving" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="reviewDialog.saving" @click="reviewDialog.visible = false">取消</el-button>
        <el-button :type="reviewDialog.decision === 'approve' ? 'success' : 'danger'" :loading="reviewDialog.saving" @click="submitReview">
          {{ reviewDialog.decision === 'approve' ? '确认批准' : '确认驳回' }}
        </el-button>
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
</style>
