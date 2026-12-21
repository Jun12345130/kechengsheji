<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

import { dataVersionApi } from '@/api'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import EnumTag from './EnumTag.vue'

const app = useAppStore()
const session = useSessionStore()
const versions = ref([])
const loading = ref(false)

async function loadVersions() {
  loading.value = true
  try {
    const data = await dataVersionApi.list({ page: 1, page_size: 100 })
    versions.value = data?.results || []
  } catch (error) {
    ElMessage.error(error.message || '数据版本列表加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await loadVersions()
  if (app.currentDataVersionId && !app.currentDataVersion) {
    const fallback = versions.value.find((item) => item.id === app.currentDataVersionId) || null
    try {
      await app.loadCurrentVersion(fallback)
    } catch (error) {
      if (!error?.isNotFound) ElMessage.error(error.message || '当前数据版本加载失败')
    }
  }
})

watch(
  () => app.refreshKey,
  () => loadVersions(),
)

async function handleChange(id) {
  const fallback = versions.value.find((item) => item.id === id) || null
  try {
    await app.setCurrentVersion(id, fallback)
  } catch (error) {
    ElMessage.error(error.message || '切换数据版本失败')
  }
}

const locked = computed(() => app.currentDataVersion?.status === 'locked')
const frozen = computed(() => Boolean(app.currentDataVersion?.data_frozen))

function versionLabel(item) {
  if (item.student_count !== undefined && item.student_count !== null) {
    return `${item.version_no}（${item.student_count} 名考生）`
  }
  return `${item.version_no}（${item.year ?? '—'}）`
}
</script>

<template>
  <div class="version-bar">
    <span class="muted nowrap">数据版本</span>
    <el-select
      :model-value="app.currentDataVersionId"
      placeholder="请选择数据版本"
      size="small"
      filterable
      clearable
      :loading="loading"
      class="version-select"
      @change="handleChange"
    >
      <el-option
        v-for="item in versions"
        :key="item.id"
        :label="versionLabel(item)"
        :value="item.id"
      />
    </el-select>
    <EnumTag v-if="app.currentDataVersion" group="data_version_status" :value="app.currentDataVersion.status" />
    <el-tooltip
      v-if="app.currentDataVersion?.is_derived"
      content="派生版本仅允许修改志愿与规则参数；高中、初中、考生、招生计划、自主招生资格只读。"
      placement="top"
    >
      <el-tag type="warning" effect="plain" size="small">
        派生自 {{ app.currentDataVersion.source_version_no }}
      </el-tag>
    </el-tooltip>
    <el-tag v-if="locked" type="warning" effect="plain" size="small">已锁定，只读</el-tag>
    <el-tag v-if="frozen" type="info" effect="plain" size="small">数据已冻结</el-tag>
    <router-link v-if="session.user" to="/data-versions" class="nowrap">管理版本</router-link>
  </div>
</template>

<style scoped>
.version-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.version-select {
  width: 240px;
  max-width: 46vw;
}
</style>
