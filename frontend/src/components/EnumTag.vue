<script setup>
import { computed } from 'vue'

import { useMetaStore } from '@/stores/meta'

const props = defineProps({
  group: { type: String, required: true },
  value: { type: [String, Number, Boolean], default: null },
  type: { type: String, default: '' },
  size: { type: String, default: 'small' },
})

const meta = useMetaStore()
const label = computed(() => meta.labelOf(props.group, props.value))
const tagType = computed(() => props.type || meta.tagTypeOf(props.group, props.value))
</script>

<template>
  <el-tag :type="tagType" effect="light" :size="size">{{ label }}</el-tag>
</template>