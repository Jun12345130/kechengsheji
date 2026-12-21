<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { useSessionStore } from '@/stores/session'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()

const formRef = ref(null)
const form = reactive({ username: '', password: '' })
const submitting = ref(false)
const error = ref(null)

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function submit() {
  if (submitting.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  error.value = null
  try {
    await session.login(form.username.trim(), form.password)
    ElMessage.success('登录成功')
    const redirect = typeof route.query.redirect === 'string' && route.query.redirect ? route.query.redirect : '/'
    await router.replace(redirect)
  } catch (err) {
    error.value = err
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-wrap">
    <div class="login-card">
      <h1>广州中考录取模拟系统</h1>
      <div class="sub">课程设计演示 · 请使用管理员分配的账号登录</div>

      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="submit">
        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="form.username"
            placeholder="admin / data_admin / rule_manager / run_manager / viewer"
            autocomplete="username"
            :disabled="submitting"
            @keyup.enter="submit"
          />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            autocomplete="current-password"
            :disabled="submitting"
            @keyup.enter="submit"
          />
        </el-form-item>

        <el-alert v-if="error" :title="error.message || '登录失败'" type="error" :closable="false" show-icon style="margin-bottom: 12px">
          <div v-if="error.traceId" class="muted">trace_id：{{ error.traceId }}</div>
        </el-alert>

        <el-button type="primary" native-type="submit" :loading="submitting" style="width: 100%">登录</el-button>
      </el-form>

      <div class="muted tip">
        账号由管理员在 Django Admin 创建；前端不保存密码。登录凭证使用 DRF Token，仅存浏览器 localStorage。
      </div>
    </div>
  </div>
</template>

<style scoped>
.tip {
  margin-top: 16px;
  font-size: 12px;
  line-height: 1.6;
}
</style>
