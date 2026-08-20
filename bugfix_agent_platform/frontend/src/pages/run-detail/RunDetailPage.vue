<script setup lang="ts">
import {
  PhArrowClockwise,
  PhArrowLeft,
  PhBracketsCurly,
  PhClock,
  PhGitDiff,
  PhPause,
  PhSparkle,
  PhStop,
  PhWarning,
} from '@phosphor-icons/vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import StatusBadge from '../../shared/components/StatusBadge.vue'
import { formatDateTime, formatJson } from '../../shared/format'
import { readableError } from '../../shared/api/errors'
import { useActiveRunStore } from '../../stores/active-run'
import { useWorkflowDefinitionStore } from '../../stores/workflow-definition'
import ApprovalWorkbench from '../../widgets/approval-workbench/ApprovalWorkbench.vue'
import NodeInspector from '../../widgets/node-inspector/NodeInspector.vue'
import QualityGatePanel from '../../widgets/quality-gate/QualityGatePanel.vue'
import RunTimeline from '../../widgets/run-timeline/RunTimeline.vue'
import WorkflowCanvas from '../../widgets/workflow-canvas/WorkflowCanvas.vue'

const route = useRoute()
const runStore = useActiveRunStore()
const workflowStore = useWorkflowDefinitionStore()
const activeTab = ref('workflow')
const inspectorOpen = ref(false)
const selectedNodeId = ref('')
let lastAutoFocusedInterrupt = ''

const threadId = computed(() => String(route.params.threadId))
const runId = computed(() => (route.query.run ? String(route.query.run) : undefined))
const thread = computed(() => runStore.projection.thread)
const state = computed(() => runStore.state)
const activeInterruptKey = computed(() => {
  const interrupt = runStore.activeInterrupt
  if (!interrupt) return ''
  return (
    interrupt.id ??
    `${interrupt.value?.kind ?? 'unknown'}:${String(interrupt.value?.run_id ?? '')}`
  )
})
const businessRunId = computed(() => String(state.value.run_id ?? ''))
const title = computed(
  () =>
    String(state.value.bug_title ?? thread.value?.metadata?.bug_title ?? '') ||
    'Bug 修复运行',
)
const selectedDefinition = computed(() =>
  workflowStore.definition?.nodes[selectedNodeId.value],
)
const hasPlatformErrors = computed(
  () => Array.isArray(state.value.platform_errors) && state.value.platform_errors.length > 0,
)
const skillObservation = computed(() => {
  const value = state.value.skill_observation
  return value && typeof value === 'object' ? value as Record<string, unknown> : null
})
const skillSummary = computed(() => {
  const summary = skillObservation.value?.summary
  return summary && typeof summary === 'object' ? summary as Record<string, unknown> : {}
})
const generatedDelta = computed(() => {
  const delta = skillObservation.value?.generated_delta
  return delta && typeof delta === 'object' ? delta as Record<string, unknown[]> : {}
})
const toRecordList = (value: unknown): Record<string, unknown>[] =>
  Array.isArray(value)
    ? value.filter((item): item is Record<string, unknown> =>
      Boolean(item) && typeof item === 'object',
    )
    : []
const skillConflicts = computed(() =>
  toRecordList(skillObservation.value?.conflicts),
)
const skillWarnings = computed(() =>
  toRecordList(skillObservation.value?.warnings),
)
const displayRunStatus = computed(() => {
  if (runStore.activeInterrupt) return 'interrupted'
  if (runStore.projection.run?.status === 'interrupted') return 'cancelled'
  return runStore.projection.run?.status ?? thread.value?.status
})

onMounted(async () => {
  await Promise.all([workflowStore.load(), runStore.load(threadId.value, runId.value)])
})

onBeforeUnmount(() => runStore.stop())

watch(
  activeInterruptKey,
  (interruptKey) => {
    if (!interruptKey) {
      lastAutoFocusedInterrupt = ''
      return
    }
    // 每个新 Interrupt 只自动聚焦一次，避免轮询刷新覆盖用户手动切换的标签页。
    if (interruptKey !== lastAutoFocusedInterrupt) {
      lastAutoFocusedInterrupt = interruptKey
      activeTab.value = 'approval'
    }
  },
)

function selectNode(nodeId: string): void {
  selectedNodeId.value = nodeId
  inspectorOpen.value = true
}

async function submitApproval(response: Record<string, unknown>): Promise<void> {
  try {
    await runStore.resume(response)
    ElMessage.success('已提交，工作流继续执行')
    activeTab.value = 'workflow'
  } catch (caught) {
    ElMessage.error(readableError(caught))
  }
}

async function cancelRun(): Promise<void> {
  await ElMessageBox.confirm(
    '这会中断当前 LangGraph Run，但不会删除 Thread 和已有状态。是否继续？',
    '中断运行',
    { confirmButtonText: '中断运行', cancelButtonText: '取消', type: 'warning' },
  )
  await runStore.cancel()
  ElMessage.success('运行已中断')
}
</script>

<template>
  <section class="run-page">
    <div class="run-header">
      <div class="run-heading">
        <ElButton
          text
          tag="router-link"
          to="/runs"
          aria-label="返回运行列表"
        >
          <PhArrowLeft :size="17" />
        </ElButton>
        <div>
          <div class="run-title-line">
            <h2>{{ title }}</h2>
            <StatusBadge
              :status="displayRunStatus"
              :final-status="
                state.final_status && state.final_status !== 'running'
                  ? String(state.final_status)
                  : undefined
              "
            />
          </div>
          <div class="run-meta">
            <span class="mono">{{ threadId }}</span>
            <span>项目 {{ state.project_path ?? thread?.metadata?.project_path ?? '未知' }}</span>
            <span>第 {{ Number(state.iteration ?? 0) }} / {{ Number(state.max_iterations ?? 3) }} 轮</span>
            <span><PhClock :size="13" /> {{ formatDateTime(thread?.state_updated_at) }}</span>
          </div>
        </div>
      </div>
      <div class="run-actions">
        <span
          class="connection"
          :class="`is-${runStore.projection.streamStatus}`"
        >
          <i
            class="status-dot"
            :class="runStore.projection.streamStatus === 'connected' ? 'is-running' : ''"
          />
          {{ runStore.projection.streamStatus === 'connected' ? '实时连接' : runStore.projection.streamStatus === 'error' ? '连接异常' : '状态轮询' }}
        </span>
        <ElButton
          :loading="runStore.loading"
          @click="runStore.refresh(threadId)"
        >
          <PhArrowClockwise :size="16" />刷新
        </ElButton>
        <ElButton
          v-if="runStore.projection.run && ['pending', 'running'].includes(runStore.projection.run.status)"
          type="danger"
          plain
          :loading="runStore.actionPending"
          @click="cancelRun"
        >
          <PhStop :size="16" />中断
        </ElButton>
      </div>
    </div>

    <ElAlert
      v-if="runStore.projection.streamError"
      :title="runStore.projection.streamError"
      type="error"
      show-icon
      :closable="false"
      class="run-alert"
    />
    <ElAlert
      v-if="hasPlatformErrors"
      title="运行记录了平台级错误，工作流应进入平台异常分支，不消耗业务返工轮次。"
      type="warning"
      show-icon
      :closable="false"
      class="run-alert"
    />

    <div
      v-loading="runStore.loading || workflowStore.loading"
      class="run-workspace"
    >
      <main class="run-content">
        <ElTabs
          v-model="activeTab"
          class="run-tabs"
        >
          <ElTabPane name="workflow">
            <template #label>
              工作流画布
            </template>
            <WorkflowCanvas
              v-if="workflowStore.definition"
              :definition="workflowStore.definition"
              :executions="runStore.projection.executions"
              @select="selectNode"
            />
            <div
              v-else
              class="empty-state"
            >
              {{ workflowStore.error || '正在加载工作流定义…' }}
            </div>
          </ElTabPane>
          <ElTabPane name="approval">
            <template #label>
              <span class="approval-tab">
                人工处理
                <i v-if="runStore.activeInterrupt" />
              </span>
            </template>
            <div class="tab-surface">
              <ApprovalWorkbench
                v-if="runStore.activeInterrupt"
                :interrupt="runStore.activeInterrupt"
                :pending="runStore.actionPending"
                @submit="submitApproval"
              />
              <div
                v-else
                class="empty-state"
              >
                <div>
                  <PhPause :size="34" />
                  <div>当前没有等待处理的人工节点</div>
                  <small>信息补充或 Patch 审批出现时，这里会自动展示结构化表单。</small>
                </div>
              </div>
            </div>
          </ElTabPane>
          <ElTabPane name="result">
            <template #label>
              验证结果
            </template>
            <div class="result-grid">
              <section class="surface result-panel">
                <div class="surface-header">
                  <h3>测试报告</h3>
                </div>
                <pre class="json-view">{{ formatJson(state.test_report) }}</pre>
              </section>
              <section class="surface result-panel">
                <div class="surface-header">
                  <h3>Reviewer 结论</h3>
                </div>
                <pre class="json-view">{{ formatJson(state.review_results ?? state.review) }}</pre>
              </section>
              <section class="surface result-panel span-two">
                <div class="surface-header">
                  <h3>修复摘要</h3>
                </div>
                <pre class="json-view">{{ formatJson(state.repair ?? state.code_repair) }}</pre>
              </section>
            </div>
          </ElTabPane>
          <ElTabPane name="skills">
            <template #label>
              <PhSparkle :size="15" />Skill 学习
            </template>
            <div class="skill-grid">
              <section class="surface skill-panel span-two">
                <div class="surface-header">
                  <h3>Skill 观测摘要</h3>
                </div>
                <div
                  v-if="skillObservation"
                  class="skill-summary"
                >
                  <div>
                    <strong>{{ Number(skillSummary.project_skill_count ?? 0) }}</strong>
                    <span>项目 Skill</span>
                  </div>
                  <div>
                    <strong>{{ Number(skillSummary.generated_skill_count_before ?? 0) }}</strong>
                    <span>运行前生成 Skill</span>
                  </div>
                  <div>
                    <strong>{{ Number(skillSummary.generated_skill_count_after ?? 0) }}</strong>
                    <span>运行后生成 Skill</span>
                  </div>
                  <div class="is-positive">
                    <strong>{{ Number(skillSummary.generated_added_count ?? 0) }}</strong>
                    <span>新增</span>
                  </div>
                  <div>
                    <strong>{{ Number(skillSummary.generated_modified_count ?? 0) }}</strong>
                    <span>修改</span>
                  </div>
                  <div :class="{ 'is-danger': skillSummary.project_mutated }">
                    <strong>{{ skillSummary.project_mutated ? '是' : '否' }}</strong>
                    <span>项目 Skill 被污染</span>
                  </div>
                </div>
                <div
                  v-else
                  class="empty-state"
                >
                  <div>
                    <PhSparkle :size="34" />
                    <div>尚未记录 Skill 观测</div>
                    <small>验证通过后会先执行 Skill 观测，再进入人工审批。</small>
                  </div>
                </div>
              </section>

              <section class="surface skill-panel">
                <div class="surface-header">
                  <h3>Generated Skill 变化</h3>
                </div>
                <pre class="json-view">{{ formatJson(generatedDelta) }}</pre>
              </section>
              <section class="surface skill-panel">
                <div class="surface-header">
                  <h3>冲突与告警</h3>
                </div>
                <pre class="json-view">{{ formatJson({ conflicts: skillConflicts, warnings: skillWarnings }) }}</pre>
              </section>
              <section class="surface skill-panel span-two">
                <div class="surface-header">
                  <h3>观测目录</h3>
                </div>
                <dl class="skill-paths">
                  <div>
                    <dt>项目 Skill</dt>
                    <dd>{{ skillObservation?.project_root ?? '未知' }}</dd>
                  </div>
                  <div>
                    <dt>Hermes 生成 Skill</dt>
                    <dd>{{ skillObservation?.generated_root ?? '未知' }}</dd>
                  </div>
                </dl>
              </section>
            </div>
          </ElTabPane>
          <ElTabPane name="state">
            <template #label>
              <PhBracketsCurly :size="15" />完整状态
            </template>
            <div class="tab-surface state-surface">
              <div class="state-notice">
                <PhWarning :size="17" />
                调试视图保留原始 State。日常操作请优先使用画布、节点详情和审批表单。
              </div>
              <pre class="json-view">{{ formatJson(state) }}</pre>
            </div>
          </ElTabPane>
        </ElTabs>
      </main>

      <aside class="run-sidebar">
        <section class="sidebar-section">
          <div class="sidebar-heading">
            <h3>执行时间线</h3><span>{{ runStore.projection.executions.length }}</span>
          </div>
          <RunTimeline
            v-if="workflowStore.definition"
            :executions="runStore.projection.executions"
            :definition="workflowStore.definition"
            @select="selectNode"
          />
        </section>
        <section class="sidebar-section">
          <div class="sidebar-heading">
            <h3>质量门禁</h3><PhGitDiff :size="16" />
          </div>
          <QualityGatePanel
            :report="state.quality_gate_report"
            :passed="Boolean(state.validation_passed)"
          />
        </section>
        <section class="sidebar-section run-identifiers">
          <div class="sidebar-heading">
            <h3>运行标识</h3>
          </div>
          <dl>
            <div><dt>Business Run</dt><dd>{{ businessRunId || '待 intake 生成' }}</dd></div>
            <div><dt>LangGraph Run</dt><dd>{{ runStore.projection.run?.run_id ?? '未知' }}</dd></div>
            <div><dt>最终状态</dt><dd>{{ state.final_status ?? 'running' }}</dd></div>
          </dl>
        </section>
      </aside>
    </div>

    <NodeInspector
      :open="inspectorOpen"
      :node-id="selectedNodeId"
      :definition="selectedDefinition"
      :executions="runStore.projection.executions"
      :state="state"
      @close="inspectorOpen = false"
    />
  </section>
</template>

<style scoped>
.run-page {
  padding: 18px 22px 28px;
}

.run-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 15px;
}

.run-heading {
  display: flex;
  gap: 7px;
}

.run-heading > .el-button {
  margin-left: -10px;
}

.run-title-line {
  display: flex;
  align-items: center;
  gap: 11px;
}

.run-title-line h2 {
  max-width: 660px;
  overflow: hidden;
  margin: 0;
  font-size: 20px;
  letter-spacing: -0.025em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.run-meta {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 7px;
  color: var(--text-muted);
  font-size: 10px;
}

.run-meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.run-meta span + span {
  padding-left: 14px;
  border-left: 1px solid var(--border);
}

.run-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.connection {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-right: 4px;
  color: var(--text-muted);
  font-size: 10px;
}

.connection.is-error {
  color: var(--danger);
}

.run-alert {
  margin-bottom: 10px;
}

.run-workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 286px;
  gap: 14px;
  min-height: 700px;
}

.run-content {
  min-width: 0;
}

.run-tabs :deep(.el-tabs__header) {
  margin-bottom: 10px;
}

.run-tabs :deep(.el-tabs__item) {
  height: 34px;
  font-size: 12px;
}

.run-tabs :deep(.el-tabs__item svg) {
  margin-right: 5px;
}

.approval-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.approval-tab i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--warning);
  box-shadow: 0 0 0 3px var(--warning-soft);
}

.tab-surface {
  min-height: 620px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-surface);
}

.tab-surface .empty-state small {
  display: block;
  margin-top: 6px;
}

.result-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.result-panel {
  min-width: 0;
}

.result-panel .json-view {
  max-height: 390px;
  border: 0;
  border-radius: 0 0 9px 9px;
}

.span-two {
  grid-column: span 2;
}

.skill-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.skill-panel {
  min-width: 0;
}

.skill-panel .json-view {
  max-height: 360px;
  border: 0;
  border-radius: 0 0 9px 9px;
}

.skill-summary {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 10px;
  padding: 14px;
}

.skill-summary > div {
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 9px;
  background: var(--bg-subtle);
}

.skill-summary strong {
  display: block;
  overflow: hidden;
  color: var(--text-primary);
  font: 17px var(--font-mono);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-summary span {
  display: block;
  margin-top: 5px;
  color: var(--text-muted);
  font-size: 9px;
}

.skill-summary .is-positive strong {
  color: var(--success);
}

.skill-summary .is-danger strong {
  color: var(--danger);
}

.skill-paths {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 14px;
}

.skill-paths div {
  min-width: 0;
}

.skill-paths dt {
  color: var(--text-muted);
  font-size: 9px;
}

.skill-paths dd {
  overflow: hidden;
  margin: 5px 0 0;
  color: var(--text-secondary);
  font: 10px var(--font-mono);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.state-surface {
  padding: 14px;
}

.state-surface .json-view {
  max-height: calc(100vh - 270px);
}

.state-notice {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 10px;
  color: var(--text-muted);
  font-size: 10px;
}

.run-sidebar {
  display: grid;
  align-content: start;
  gap: 12px;
  padding-top: 44px;
}

.sidebar-section {
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 9px;
  background: var(--bg-surface);
}

.sidebar-heading {
  display: flex;
  height: 42px;
  align-items: center;
  justify-content: space-between;
  padding: 0 12px;
  border-bottom: 1px solid var(--border);
}

.sidebar-heading h3 {
  margin: 0;
  font-size: 11px;
}

.sidebar-heading span {
  display: grid;
  min-width: 21px;
  height: 21px;
  place-items: center;
  border-radius: 10px;
  background: var(--bg-subtle);
  color: var(--text-muted);
  font: 9px var(--font-mono);
}

.run-identifiers dl {
  margin: 0;
  padding: 6px 12px 12px;
}

.run-identifiers dl > div {
  padding: 8px 0;
  border-bottom: 1px solid var(--border);
}

.run-identifiers dl > div:last-child {
  border: 0;
}

.run-identifiers dt {
  color: var(--text-muted);
  font-size: 9px;
}

.run-identifiers dd {
  overflow: hidden;
  margin: 4px 0 0;
  color: var(--text-secondary);
  font: 9px var(--font-mono);
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
