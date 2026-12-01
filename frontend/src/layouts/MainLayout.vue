<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'

import { useSessionStore } from '@/stores/session'
import { useMetaStore } from '@/stores/meta'
import { useAppStore } from '@/stores/app'
import VersionBar from '@/components/VersionBar.vue'
import EnumTag from '@/components/EnumTag.vue'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const meta = useMetaStore()
const app = useAppStore()

const activeMenu = computed(() => (route.path.startsWith('/runs/') ? '/runs' : route.path))

onMounted(() => {
  meta.loadEnums()
  if (app.currentDataVersionId && !app.currentDataVersion) {
    app.loadCurrentVersion().catch(() => {})
  }
})

async function handleLogout() {
  try {
    await ElMessageBox.confirm('确认退出登录？', '提示', { type: 'warning' })
  } catch {
    return
  }
  await session.logout()
  router.replace({ name: 'login' })
}
</script>

<template>
  <el-container class="layout">
    <el-aside width="210px" class="aside">
      <div class="brand">广州中考录取模拟</div>
      <el-menu :default-active="activeMenu" router class="menu">
        <el-menu-item index="/">总览</el-menu-item>
        <el-menu-item index="/data-versions">数据版本</el-menu-item>
        <el-sub-menu index="base-data">
          <template #title>基础数据</template>
          <el-menu-item index="/base-data/high-schools">高中</el-menu-item>
          <el-menu-item index="/base-data/junior-schools">初中</el-menu-item>
          <el-menu-item index="/base-data/students">考生</el-menu-item>
          <el-menu-item index="/base-data/plans">招生计划</el-menu-item>
          <el-menu-item index="/base-data/qualifications">自主招生资格</el-menu-item>
          <el-menu-item index="/base-data/choices">志愿</el-menu-item>
        </el-sub-menu>
        <el-menu-item v-if="session.isOperator" index="/imports">数据导入</el-menu-item>
        <el-menu-item v-if="session.isOperator" index="/generations">数据生成</el-menu-item>
        <el-menu-item index="/rule-configs">规则参数</el-menu-item>
        <el-menu-item index="/runs">投档运行</el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="header">
        <div class="header-left">
          <VersionBar />
        </div>
        <div class="header-right">
          <span class="username">{{ session.displayName }}</span>
          <EnumTag v-if="session.role" group="role" :value="session.role" type="info" />
          <el-button size="small" text @click="handleLogout">退出登录</el-button>
        </div>
      </el-header>

      <el-main class="main">
        <el-alert
          v-if="!session.isOperator"
          title="当前为只读账号（viewer）：所有写操作按钮已禁用，后端也会拒绝写请求。"
          type="info"
          :closable="false"
          show-icon
          class="readonly-alert"
        />
        <router-view :key="route.fullPath" />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.layout {
  min-height: 100vh;
}

.aside {
  background: #fff;
  border-right: 1px solid #e5e7eb;
}

.brand {
  height: 52px;
  line-height: 52px;
  padding: 0 16px;
  font-weight: 600;
  font-size: 15px;
  color: #111827;
  border-bottom: 1px solid #f0f0f0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.menu {
  border-right: none;
}

.header {
  height: 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: #fff;
  border-bottom: 1px solid #e5e7eb;
  padding: 0 16px;
  flex-wrap: wrap;
}

.header-left {
  min-width: 0;
  flex: 1;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.username {
  font-weight: 500;
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.main {
  padding: 0;
  background: #f5f7fa;
}

.readonly-alert {
  margin: 12px 16px 0;
}
</style>