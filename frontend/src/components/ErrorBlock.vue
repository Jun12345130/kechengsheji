<script setup>
defineProps({
  error: { type: Object, default: null },
  title: { type: String, default: '加载失败' },
  retryText: { type: String, default: '重试' },
  showRetry: { type: Boolean, default: true },
})

defineEmits(['retry'])
</script>

<template>
  <el-alert v-if="error" :title="title" type="error" :closable="false" show-icon class="card-block">
    <div>{{ error.message || '请求失败' }}</div>
    <div v-if="error.traceId" class="muted">trace_id：{{ error.traceId }}</div>
    <div v-if="error.fieldErrors" class="muted">
      <div v-for="(messages, field) in error.fieldErrors" :key="field">{{ field }}：{{ messages.join('；') }}</div>
    </div>
    <div v-if="showRetry" style="margin-top: 8px">
      <el-button size="small" type="primary" plain @click="$emit('retry')">{{ retryText }}</el-button>
    </div>
  </el-alert>
</template>