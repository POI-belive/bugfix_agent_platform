<script setup lang="ts">
import { PhCheckCircle, PhShieldCheck, PhWarningCircle, PhXCircle } from '@phosphor-icons/vue'
import { computed } from 'vue'

const props = defineProps<{
  report?: Record<string, unknown> | undefined
  passed?: boolean | undefined
}>()

interface GateItem {
  label: string
  passed: boolean
  detail?: string
}

const gateItems = computed<GateItem[]>(() => {
  if (!props.report) return []
  const candidate =
    (props.report.checks as unknown) ??
    (props.report.gates as unknown) ??
    (props.report.items as unknown)
  if (Array.isArray(candidate)) {
    return candidate.map((item, index) => {
      const value = item as Record<string, unknown>
      return {
        label: String(value.label ?? value.name ?? value.id ?? `门禁 ${index + 1}`),
        passed: Boolean(value.passed ?? value.success ?? value.status === 'passed'),
        detail: value.message ? String(value.message) : undefined,
      }
    })
  }
  return Object.entries(props.report)
    .filter(([, value]) => typeof value === 'boolean')
    .map(([key, value]) => ({ label: key, passed: Boolean(value) }))
})
</script>

<template>
  <div class="gate-panel">
    <div
      class="gate-verdict"
      :class="passed ? 'is-passed' : report ? 'is-failed' : 'is-pending'"
    >
      <component
        :is="passed ? PhCheckCircle : report ? PhXCircle : PhShieldCheck"
        :size="23"
        weight="fill"
      />
      <div>
        <strong>{{ passed ? '质量门禁通过' : report ? '质量门禁未通过' : '等待质量门禁' }}</strong>
        <span>{{ passed ? '测试、审查与安全策略均满足要求' : report ? '查看未通过项并等待下一轮修复' : '完成验证子图后生成确定性结论' }}</span>
      </div>
    </div>
    <div
      v-if="gateItems.length"
      class="gate-list"
    >
      <div
        v-for="item in gateItems"
        :key="item.label"
        class="gate-item"
      >
        <PhCheckCircle
          v-if="item.passed"
          :size="16"
          weight="fill"
        />
        <PhWarningCircle
          v-else
          :size="16"
          weight="fill"
        />
        <span><strong>{{ item.label }}</strong><small v-if="item.detail">{{ item.detail }}</small></span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.gate-panel {
  padding: 14px;
}

.gate-verdict {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--text-muted);
}

.gate-verdict.is-passed {
  border-color: color-mix(in srgb, var(--success) 45%, var(--border));
  background: var(--success-soft);
  color: var(--success);
}

.gate-verdict.is-failed {
  color: var(--danger);
}

.gate-verdict strong,
.gate-verdict span {
  display: block;
}

.gate-verdict strong {
  color: var(--text-primary);
  font-size: 12px;
}

.gate-verdict span {
  margin-top: 3px;
  color: var(--text-secondary);
  font-size: 10px;
}

.gate-list {
  margin-top: 10px;
}

.gate-item {
  display: flex;
  gap: 7px;
  padding: 8px 2px;
  border-bottom: 1px solid var(--border);
  color: var(--success);
}

.gate-item:has(.ph-warning-circle) {
  color: var(--warning);
}

.gate-item strong,
.gate-item small {
  display: block;
}

.gate-item strong {
  color: var(--text-primary);
  font-size: 10px;
}

.gate-item small {
  margin-top: 3px;
  color: var(--text-muted);
  font-size: 9px;
}
</style>
