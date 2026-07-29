<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  status?: string | undefined
  finalStatus?: string | undefined
}>()

const normalized = computed(() => props.finalStatus || props.status || 'unknown')

const presentation = computed(() => {
  const value = normalized.value.toLowerCase()
  if (['success', 'completed', 'delivered', 'approved'].some((item) => value.includes(item))) {
    return { label: '已完成', type: 'success' as const, dot: 'is-success' }
  }
  if (['error', 'failed', 'platform_failure'].some((item) => value.includes(item))) {
    return { label: '失败', type: 'danger' as const, dot: 'is-error' }
  }
  if (['interrupted', 'approval', 'waiting'].some((item) => value.includes(item))) {
    return { label: '等待人工', type: 'warning' as const, dot: 'is-warning' }
  }
  if (['cancelled', 'canceled'].some((item) => value.includes(item))) {
    return { label: '已中断', type: 'info' as const, dot: '' }
  }
  if (['busy', 'running', 'pending'].some((item) => value.includes(item))) {
    return { label: '运行中', type: 'primary' as const, dot: 'is-running' }
  }
  if (value === 'idle') {
    return { label: '空闲', type: 'info' as const, dot: '' }
  }
  return { label: normalized.value, type: 'info' as const, dot: '' }
})
</script>

<template>
  <ElTag
    :type="presentation.type"
    effect="light"
    round
  >
    <span class="badge-content">
      <span
        class="status-dot"
        :class="presentation.dot"
      />
      {{ presentation.label }}
    </span>
  </ElTag>
</template>

<style scoped>
.badge-content {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
</style>
