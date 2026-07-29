<script setup lang="ts">
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import { VueFlow, type NodeMouseEvent, useVueFlow } from '@vue-flow/core'
import { PhArrowsOut, PhLock, PhLockOpen } from '@phosphor-icons/vue'
import { nextTick, ref, watch } from 'vue'

import type { NodeExecution, WorkflowDefinition } from '../../entities/workflow/types'
import { buildCanvasElements } from './layout'
import WorkflowGroupNode from './WorkflowGroupNode.vue'
import WorkflowNode from './WorkflowNode.vue'

const props = defineProps<{
  definition: WorkflowDefinition
  executions: NodeExecution[]
}>()

const emit = defineEmits<{
  select: [nodeId: string]
}>()

const nodes = ref<Awaited<ReturnType<typeof buildCanvasElements>>['nodes']>([])
const edges = ref<Awaited<ReturnType<typeof buildCanvasElements>>['edges']>([])
const locked = ref(false)
const { fitView } = useVueFlow('bugfix-workflow')

watch(
  () => [props.definition, props.executions] as const,
  async () => {
    const elements = await buildCanvasElements(props.definition, props.executions)
    nodes.value = elements.nodes
    edges.value = elements.edges
    const activeExecution = [...props.executions]
      .reverse()
      .find((execution) => ['running', 'interrupted', 'error'].includes(execution.status))
    if (activeExecution) {
      await nextTick()
      void fitView({
        nodes: [activeExecution.nodeId],
        padding: 0.75,
        maxZoom: 0.9,
        duration: 280,
      })
    }
  },
  { immediate: true, deep: true },
)

function selectNode(event: NodeMouseEvent): void {
  emit('select', event.node.id)
}
</script>

<template>
  <div class="workflow-canvas">
    <div class="canvas-toolbar">
      <span><i class="status-dot is-running" /> 实时工作流</span>
      <div>
        <ElTooltip content="适应画布">
          <button
            type="button"
            aria-label="适应画布"
            @click="fitView({ padding: 0.12, duration: 260 })"
          >
            <PhArrowsOut :size="16" />
          </button>
        </ElTooltip>
        <ElTooltip :content="locked ? '解锁节点拖动' : '锁定节点位置'">
          <button
            type="button"
            :aria-label="locked ? '解锁节点拖动' : '锁定节点位置'"
            @click="locked = !locked"
          >
            <PhLock
              v-if="locked"
              :size="16"
            />
            <PhLockOpen
              v-else
              :size="16"
            />
          </button>
        </ElTooltip>
      </div>
    </div>
    <VueFlow
      id="bugfix-workflow"
      v-model:nodes="nodes"
      v-model:edges="edges"
      :nodes-draggable="!locked"
      :nodes-connectable="false"
      :elements-selectable="true"
      :min-zoom="0.15"
      :max-zoom="1.5"
      :default-viewport="{ x: -120, y: 32, zoom: 0.72 }"
      @node-click="selectNode"
    >
      <template #node-workflowNode="nodeProps">
        <WorkflowNode v-bind="nodeProps" />
      </template>
      <template #node-workflowGroup="nodeProps">
        <WorkflowGroupNode v-bind="nodeProps" />
      </template>
      <Background
        :gap="18"
        :size="1"
        pattern-color="var(--border)"
      />
      <MiniMap
        pannable
        zoomable
        node-color="var(--border-strong)"
        mask-color="color-mix(in srgb, var(--bg-surface) 78%, transparent)"
      />
      <Controls :show-interactive="false" />
    </VueFlow>
  </div>
</template>

<style scoped>
.workflow-canvas {
  position: relative;
  height: calc(100vh - 214px);
  min-height: 620px;
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-surface);
}

.canvas-toolbar {
  position: absolute;
  z-index: 8;
  top: 12px;
  left: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 7px 6px 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-surface);
  box-shadow: 0 5px 16px rgb(24 36 52 / 8%);
  color: var(--text-secondary);
  font-size: 10px;
  font-weight: 700;
}

.canvas-toolbar > span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding-right: 8px;
  border-right: 1px solid var(--border);
}

.canvas-toolbar > div {
  display: flex;
  gap: 2px;
}

.canvas-toolbar button {
  display: grid;
  width: 28px;
  height: 28px;
  cursor: pointer;
  place-items: center;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
}

.canvas-toolbar button:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
}

:deep(.vue-flow__edge-path) {
  transition: stroke 160ms ease;
}

:deep(.vue-flow__edge.animated path) {
  stroke: var(--accent) !important;
}

:deep(.vue-flow__controls),
:deep(.vue-flow__minimap) {
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-surface);
  box-shadow: none;
}

:deep(.vue-flow__controls-button) {
  border-color: var(--border);
  background: var(--bg-surface);
  color: var(--text-secondary);
}
</style>
