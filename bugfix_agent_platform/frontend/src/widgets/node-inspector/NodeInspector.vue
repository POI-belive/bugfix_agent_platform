<script setup lang="ts">
import { PhClock, PhCpu, PhDatabase, PhWarning } from '@phosphor-icons/vue'
import { computed } from 'vue'

import type { BugfixState } from '../../entities/run/types'
import type {
  NodeExecution,
  WorkflowNodeDefinition,
} from '../../entities/workflow/types'
import { formatDuration, formatJson } from '../../shared/format'

const props = defineProps<{
  open: boolean
  nodeId: string
  definition?: WorkflowNodeDefinition | undefined
  executions: NodeExecution[]
  state: BugfixState
}>()

defineEmits<{ close: [] }>()

const nodeExecutions = computed(() =>
  props.executions.filter((execution) => execution.nodeId === props.nodeId).reverse(),
)
const currentExecution = computed(() => nodeExecutions.value[0])

const stateInput = computed(() =>
  Object.fromEntries(
    (props.definition?.input_keys ?? [])
      .filter((key) => key in props.state)
      .map((key) => [key, props.state[key]]),
  ),
)
const stateOutput = computed(() =>
  Object.fromEntries(
    (props.definition?.output_keys ?? [])
      .filter((key) => key in props.state)
      .map((key) => [key, props.state[key]]),
  ),
)
</script>

<template>
  <ElDrawer
    :model-value="open"
    size="520px"
    direction="rtl"
    destroy-on-close
    @close="$emit('close')"
  >
    <template #header>
      <div class="inspector-heading">
        <span><PhCpu :size="19" /></span>
        <div>
          <strong>{{ definition?.label ?? nodeId }}</strong>
          <small>{{ definition?.role ?? '工作流节点' }}</small>
        </div>
      </div>
    </template>

    <div class="inspector-body">
      <p class="node-description">
        {{ definition?.description }}
      </p>

      <div
        v-if="currentExecution"
        class="execution-summary"
      >
        <div><span>状态</span><strong>{{ currentExecution.status }}</strong></div>
        <div><span>耗时</span><strong>{{ formatDuration(currentExecution.durationMs) }}</strong></div>
        <div><span>轮次</span><strong>{{ currentExecution.iteration ?? 0 }}</strong></div>
        <div><span>尝试</span><strong>{{ currentExecution.attempt ?? 1 }}</strong></div>
      </div>

      <ElAlert
        v-if="currentExecution?.error"
        :title="currentExecution.error"
        type="error"
        show-icon
        :closable="false"
      />

      <ElTabs model-value="input">
        <ElTabPane
          label="输入"
          name="input"
        >
          <div class="data-caption">
            <PhDatabase :size="15" />节点收到的输入快照
          </div>
          <pre class="json-view">{{ formatJson(currentExecution?.input ?? stateInput) }}</pre>
        </ElTabPane>
        <ElTabPane
          label="输出"
          name="output"
        >
          <div class="data-caption">
            <PhDatabase :size="15" />节点产生的输出或当前状态投影
          </div>
          <pre class="json-view">{{ formatJson(currentExecution?.output ?? stateOutput) }}</pre>
        </ElTabPane>
        <ElTabPane
          :label="`进度 ${currentExecution?.progressEvents.length ?? 0}`"
          name="progress"
        >
          <div
            v-if="!currentExecution?.progressEvents.length"
            class="no-data"
          >
            该节点暂无自定义进度事件。
          </div>
          <div
            v-for="(event, index) in currentExecution?.progressEvents ?? []"
            :key="`${event.at}-${index}`"
            class="progress-event"
          >
            <span><PhClock :size="14" />{{ event.at }}</span>
            <pre class="json-view">{{ formatJson(event.payload) }}</pre>
          </div>
        </ElTabPane>
        <ElTabPane
          :label="`执行历史 ${nodeExecutions.length}`"
          name="history"
        >
          <div
            v-for="execution in nodeExecutions"
            :key="execution.executionId"
            class="history-row"
          >
            <PhWarning
              v-if="execution.status === 'error'"
              :size="15"
            />
            <PhClock
              v-else
              :size="15"
            />
            <div>
              <strong>第 {{ execution.iteration ?? 0 }} 轮 · {{ execution.status }}</strong>
              <small>{{ execution.startedAt }} · {{ formatDuration(execution.durationMs) }}</small>
            </div>
          </div>
        </ElTabPane>
      </ElTabs>
    </div>
  </ElDrawer>
</template>

<style scoped>
.inspector-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.inspector-heading > span {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 8px;
  background: var(--accent-soft);
  color: var(--accent);
}

.inspector-heading strong,
.inspector-heading small {
  display: block;
}

.inspector-heading small {
  margin-top: 3px;
  color: var(--text-muted);
  font-size: 10px;
}

.inspector-body {
  padding: 0 2px 24px;
}

.node-description {
  margin: 0 0 16px;
  color: var(--text-secondary);
  line-height: 1.65;
}

.execution-summary {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  margin-bottom: 16px;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.execution-summary > div {
  padding: 10px;
  border-right: 1px solid var(--border);
}

.execution-summary > div:last-child {
  border: 0;
}

.execution-summary span,
.execution-summary strong {
  display: block;
}

.execution-summary span {
  color: var(--text-muted);
  font-size: 9px;
}

.execution-summary strong {
  margin-top: 4px;
  font-size: 11px;
}

.data-caption {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 4px 0 9px;
  color: var(--text-muted);
  font-size: 11px;
}

.no-data {
  padding: 20px 0;
  color: var(--text-muted);
}

.progress-event {
  margin-bottom: 12px;
}

.progress-event > span {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 5px;
  color: var(--text-muted);
  font-size: 10px;
}

.history-row {
  display: flex;
  gap: 9px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border);
  color: var(--text-muted);
}

.history-row strong,
.history-row small {
  display: block;
}

.history-row strong {
  color: var(--text-primary);
  font-size: 11px;
}

.history-row small {
  margin-top: 4px;
  font-size: 9px;
}
</style>
