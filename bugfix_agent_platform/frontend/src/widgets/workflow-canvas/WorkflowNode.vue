<script setup lang="ts">
import { Handle, Position, type NodeProps } from '@vue-flow/core'
import {
  PhCheck,
  PhCode,
  PhCpu,
  PhGear,
  PhGitPullRequest,
  PhHourglass,
  PhShieldCheck,
  PhUser,
  PhWarning,
} from '@phosphor-icons/vue'
import { computed } from 'vue'

import type { CanvasNodeData } from './layout'

const props = defineProps<NodeProps<CanvasNodeData>>()

const icon = computed(() => {
  if (props.data.kind === 'supervisor_agent') return PhCpu
  if (props.data.kind === 'executor_agent') return PhCode
  if (props.data.kind === 'reviewer_agent' || props.data.kind === 'gate') return PhShieldCheck
  if (props.data.kind === 'human') return PhUser
  if (props.data.kind === 'terminal') return PhWarning
  if (props.data.kind === 'platform') return PhGear
  return PhGitPullRequest
})

const statusLabel = computed(() => {
  const labels: Record<string, string> = {
    pending: '待执行',
    running: '执行中',
    completed: '已完成',
    interrupted: '等待人工',
    error: '执行失败',
    skipped: '已跳过',
  }
  return labels[props.data.status] ?? props.data.status
})
</script>

<template>
  <div
    class="workflow-node"
    :class="`is-${data.status}`"
  >
    <Handle
      type="target"
      :position="Position.Top"
    />
    <div class="node-topline">
      <span class="node-icon"><component
        :is="icon"
        :size="17"
        weight="duotone"
      /></span>
      <span class="node-role">{{ data.role }}</span>
      <span class="node-status">
        <PhHourglass
          v-if="data.status === 'running'"
          :size="13"
        />
        <PhCheck
          v-else-if="data.status === 'completed'"
          :size="13"
          weight="bold"
        />
        {{ statusLabel }}
      </span>
    </div>
    <strong>{{ data.label }}</strong>
    <p>{{ data.description }}</p>
    <Handle
      type="source"
      :position="Position.Bottom"
    />
  </div>
</template>

<style scoped>
.workflow-node {
  width: 226px;
  height: 92px;
  padding: 11px 12px;
  cursor: pointer;
  border: 1px solid var(--border-strong);
  border-left: 3px solid var(--border-strong);
  border-radius: 8px;
  background: var(--bg-surface);
  box-shadow: 0 4px 12px rgb(26 39 55 / 5%);
}

.workflow-node:hover,
.workflow-node.selected {
  border-color: var(--accent);
}

.workflow-node.is-running {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent-soft) 35%, var(--bg-surface));
}

.workflow-node.is-completed {
  border-left-color: var(--success);
}

.workflow-node.is-error {
  border-color: var(--danger);
  background: var(--danger-soft);
}

.workflow-node.is-interrupted {
  border-color: var(--warning);
  background: var(--warning-soft);
}

.node-topline {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--text-muted);
  font-size: 9px;
  font-weight: 700;
}

.node-icon {
  display: grid;
  color: var(--text-secondary);
}

.node-role {
  text-transform: uppercase;
  letter-spacing: 0.07em;
}

.node-status {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: auto;
  color: var(--text-secondary);
}

.is-running .node-status {
  color: var(--accent);
}

.is-completed .node-status {
  color: var(--success);
}

.is-error .node-status {
  color: var(--danger);
}

.workflow-node strong {
  display: block;
  overflow: hidden;
  margin-top: 7px;
  color: var(--text-primary);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workflow-node p {
  display: -webkit-box;
  overflow: hidden;
  margin: 4px 0 0;
  color: var(--text-muted);
  font-size: 10px;
  line-height: 1.35;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

:deep(.vue-flow__handle) {
  width: 7px;
  height: 7px;
  border: 1px solid var(--bg-surface);
  background: var(--border-strong);
}
</style>
