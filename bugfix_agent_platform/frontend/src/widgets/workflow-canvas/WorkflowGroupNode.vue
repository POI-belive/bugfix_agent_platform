<script setup lang="ts">
import { Handle, Position, type NodeProps } from '@vue-flow/core'
import { PhFlowArrow, PhSpinnerGap } from '@phosphor-icons/vue'

import type { CanvasNodeData } from './layout'

defineProps<NodeProps<CanvasNodeData>>()
</script>

<template>
  <div
    class="workflow-group"
    :class="`is-${data.status}`"
  >
    <Handle
      type="target"
      :position="Position.Top"
    />
    <header>
      <span class="group-icon">
        <PhSpinnerGap
          v-if="data.status === 'running'"
          :size="17"
          class="spin"
        />
        <PhFlowArrow
          v-else
          :size="18"
        />
      </span>
      <div>
        <strong>{{ data.label }}</strong>
        <span>{{ data.role }} · {{ data.childCount }} 个内部节点</span>
      </div>
      <em>{{ data.status === 'running' ? '正在协作' : data.status === 'completed' ? '已完成' : '子图' }}</em>
    </header>
    <Handle
      type="source"
      :position="Position.Bottom"
    />
  </div>
</template>

<style scoped>
.workflow-group {
  width: 100%;
  height: 100%;
  cursor: pointer;
  border: 1px solid var(--border-strong);
  border-radius: 12px;
  background: color-mix(in srgb, var(--bg-subtle) 87%, transparent);
}

.workflow-group:hover,
.workflow-group.selected {
  border-color: var(--accent);
}

.workflow-group.is-running {
  border: 2px solid var(--accent);
  background: color-mix(in srgb, var(--accent-soft) 35%, var(--bg-subtle));
}

.workflow-group.is-completed {
  border-color: color-mix(in srgb, var(--success) 65%, var(--border));
}

.workflow-group.is-error {
  border-color: var(--danger);
}

.workflow-group > header {
  display: flex;
  height: 54px;
  align-items: center;
  gap: 9px;
  padding: 0 14px;
  border-bottom: 1px solid var(--border);
}

.group-icon {
  display: grid;
  width: 30px;
  height: 30px;
  place-items: center;
  border-radius: 7px;
  background: var(--bg-surface);
  color: var(--accent);
}

header strong,
header span {
  display: block;
}

header strong {
  font-size: 13px;
}

header span {
  margin-top: 2px;
  color: var(--text-muted);
  font-size: 9px;
}

header em {
  margin-left: auto;
  color: var(--text-muted);
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.is-running header em {
  color: var(--accent);
}

.spin {
  animation: spin 1.1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

:deep(.vue-flow__handle) {
  width: 8px;
  height: 8px;
  border: 1px solid var(--bg-surface);
  background: var(--border-strong);
}
</style>
