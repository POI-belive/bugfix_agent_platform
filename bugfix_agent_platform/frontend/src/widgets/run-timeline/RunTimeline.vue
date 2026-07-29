<script setup lang="ts">
import { PhCheck, PhClock, PhSpinnerGap, PhWarning } from '@phosphor-icons/vue'

import type { NodeExecution, WorkflowDefinition } from '../../entities/workflow/types'
import { formatDuration, formatDateTime } from '../../shared/format'

defineProps<{
  executions: NodeExecution[]
  definition: WorkflowDefinition
}>()

defineEmits<{ select: [nodeId: string] }>()
</script>

<template>
  <div class="timeline">
    <div
      v-if="executions.length === 0"
      class="timeline-empty"
    >
      节点开始执行后，会在这里形成实时事件轨迹。
    </div>
    <button
      v-for="execution in [...executions].reverse()"
      :key="execution.executionId"
      type="button"
      class="timeline-item"
      :class="`is-${execution.status}`"
      @click="$emit('select', execution.nodeId)"
    >
      <span class="timeline-icon">
        <PhSpinnerGap
          v-if="execution.status === 'running'"
          :size="15"
          class="spin"
        />
        <PhCheck
          v-else-if="execution.status === 'completed'"
          :size="15"
          weight="bold"
        />
        <PhWarning
          v-else-if="execution.status === 'error'"
          :size="15"
          weight="fill"
        />
        <PhClock
          v-else
          :size="15"
        />
      </span>
      <span class="timeline-copy">
        <strong>{{ definition.nodes[execution.nodeId]?.label ?? execution.runtimeName }}</strong>
        <small>{{ formatDateTime(execution.startedAt) }} · {{ formatDuration(execution.durationMs) }}</small>
      </span>
    </button>
  </div>
</template>

<style scoped>
.timeline {
  overflow: auto;
  max-height: 390px;
}

.timeline-empty {
  padding: 24px 16px;
  color: var(--text-muted);
  font-size: 12px;
  line-height: 1.6;
}

.timeline-item {
  display: grid;
  width: 100%;
  grid-template-columns: 25px 1fr;
  gap: 7px;
  padding: 11px 12px;
  cursor: pointer;
  border: 0;
  border-bottom: 1px solid var(--border);
  background: transparent;
  color: inherit;
  text-align: left;
}

.timeline-item:hover {
  background: var(--bg-hover);
}

.timeline-icon {
  display: grid;
  width: 23px;
  height: 23px;
  place-items: center;
  border-radius: 50%;
  background: var(--bg-subtle);
  color: var(--text-muted);
}

.is-running .timeline-icon {
  background: var(--accent-soft);
  color: var(--accent);
}

.is-completed .timeline-icon {
  background: var(--success-soft);
  color: var(--success);
}

.is-error .timeline-icon {
  background: var(--danger-soft);
  color: var(--danger);
}

.timeline-copy strong,
.timeline-copy small {
  display: block;
}

.timeline-copy strong {
  overflow: hidden;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.timeline-copy small {
  margin-top: 4px;
  color: var(--text-muted);
  font-size: 9px;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
