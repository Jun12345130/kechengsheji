<script setup>
import { useRouter } from 'vue-router'

import { useSessionStore } from '@/stores/session'

const router = useRouter()
const session = useSessionStore()

function goHome() {
  if (session.token) {
    router.push('/')
  } else {
    router.push({ name: 'login' })
  }
}
</script>

<template>
  <div class="not-found">
    <div class="code">404</div>
    <h2>页面不存在</h2>
    <p class="muted">请检查地址是否正确，或返回首页继续操作。</p>
    <div class="actions">
      <el-button type="primary" @click="goHome">{{ session.token ? '返回总览' : '前往登录' }}</el-button>
      <el-button @click="router.back()">返回上一页</el-button>
    </div>
  </div>
</template>

<style scoped>
.not-found {
  min-height: 70vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 24px;
  text-align: center;
}

.code {
  font-size: 64px;
  font-weight: 700;
  color: #c0c4cc;
  line-height: 1;
}

.actions {
  margin-top: 16px;
  display: flex;
  gap: 8px;
}
</style>