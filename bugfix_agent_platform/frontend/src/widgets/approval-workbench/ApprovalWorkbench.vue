<script setup lang="ts">
import { PhCheckCircle, PhGitDiff, PhInfo, PhXCircle } from '@phosphor-icons/vue'
import { computed, ref, watch } from 'vue'

import type { HumanInterruptPayload } from '../../entities/run/types'
import { formatJson } from '../../shared/format'

const props = defineProps<{
  interrupt: { id?: string; value?: HumanInterruptPayload } | null
  pending: boolean
}>()

const emit = defineEmits<{
  submit: [response: Record<string, unknown>]
}>()

const decision = ref<'approve' | 'reject'>('approve')
const feedback = ref('')
const additionalDescription = ref('')
const allowHighRisk = ref(false)

const payload = computed(() => props.interrupt?.value ?? null)
const kind = computed(() => payload.value?.kind)
const isApproval = computed(() =>
  ['patch_approval', 'patch_approval_correction_required'].includes(kind.value ?? ''),
)

watch(
  () =>
    props.interrupt?.id ??
    `${props.interrupt?.value?.kind ?? 'unknown'}:${String(props.interrupt?.value?.run_id ?? '')}`,
  () => {
    decision.value = 'approve'
    feedback.value = ''
    additionalDescription.value = ''
    allowHighRisk.value = false
  },
)

function submit(): void {
  if (isApproval.value) {
    emit('submit', {
      approved: decision.value === 'approve',
      feedback: feedback.value.trim(),
    })
  } else {
    emit('submit', {
      additional_description: additionalDescription.value.trim(),
      allow_high_risk: allowHighRisk.value,
    })
  }
}
</script>

<template>
  <div
    v-if="payload"
    class="approval-workbench"
  >
    <div class="approval-banner">
      <PhInfo
        :size="22"
        weight="fill"
      />
      <div>
        <strong>{{ isApproval ? '需要人工判断本次修复' : 'Agent 需要补充信息' }}</strong>
        <span>{{ payload.instructions ?? payload.message ?? '请检查上下文后提交决定。' }}</span>
      </div>
    </div>

    <template v-if="isApproval">
      <div
        v-if="payload.input_error"
        class="input-error"
      >
        <strong>上一次审批输入未通过校验</strong>
        <pre class="json-view">{{ formatJson(payload.input_error) }}</pre>
      </div>
      <ElTabs model-value="diff">
        <ElTabPane
          label="代码 Diff"
          name="diff"
        >
          <div class="diff-heading">
            <PhGitDiff :size="16" />本轮真实代码变更
          </div>
          <pre class="diff-view">{{ String(payload.diff ?? '未生成 Diff') }}</pre>
        </ElTabPane>
        <ElTabPane
          label="测试结果"
          name="tests"
        >
          <pre class="json-view">{{ formatJson(payload.test_report) }}</pre>
        </ElTabPane>
        <ElTabPane
          label="质量门禁"
          name="gate"
        >
          <pre class="json-view">{{ formatJson(payload.quality_gate_report) }}</pre>
        </ElTabPane>
        <ElTabPane
          label="Reviewer"
          name="review"
        >
          <pre class="json-view">{{ formatJson(payload.review_results ?? payload.review) }}</pre>
        </ElTabPane>
      </ElTabs>

      <div class="decision-block">
        <strong>审批决定</strong>
        <div class="decision-options">
          <button
            type="button"
            :class="{ active: decision === 'approve' }"
            @click="decision = 'approve'"
          >
            <PhCheckCircle
              :size="21"
              weight="fill"
            />
            <span><strong>批准修复</strong><small>生成 Patch 与运行摘要</small></span>
          </button>
          <button
            type="button"
            :class="{ active: decision === 'reject' }"
            @click="decision = 'reject'"
          >
            <PhXCircle
              :size="21"
              weight="fill"
            />
            <span><strong>拒绝并返工</strong><small>把具体意见发送给下一轮 Agent</small></span>
          </button>
        </div>
        <ElInput
          v-if="decision === 'reject'"
          v-model="feedback"
          type="textarea"
          :rows="3"
          placeholder="必填：说明未通过原因，以及下一轮必须修改的内容"
        />
      </div>
    </template>

    <template v-else>
      <div class="info-context">
        <div><span>风险等级</span><strong>{{ payload.risk_level ?? '未标记' }}</strong></div>
        <div><span>缺失信息</span><strong>{{ Array.isArray(payload.missing_information) ? payload.missing_information.join('、') : payload.missing_information ?? '无' }}</strong></div>
      </div>
      <ElForm label-position="top">
        <ElFormItem label="补充说明">
          <ElInput
            v-model="additionalDescription"
            type="textarea"
            :rows="5"
            placeholder="补充复现条件、日志、边界情况或业务约束"
          />
        </ElFormItem>
        <ElCheckbox v-model="allowHighRisk">
          我已了解风险，仍允许 Agent 继续处理
        </ElCheckbox>
      </ElForm>
    </template>

    <div class="approval-actions">
      <span>{{ isApproval && decision === 'reject' ? '拒绝时必须填写返工意见' : '提交后工作流将从 Interrupt 处继续' }}</span>
      <ElButton
        type="primary"
        :loading="pending"
        :disabled="isApproval && decision === 'reject' && !feedback.trim()"
        @click="submit"
      >
        提交{{ isApproval ? '审批' : '补充信息' }}
      </ElButton>
    </div>
  </div>
</template>

<style scoped>
.approval-workbench {
  padding: 16px;
}

.approval-banner {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
  padding: 12px;
  border: 1px solid color-mix(in srgb, var(--warning) 42%, var(--border));
  border-radius: 8px;
  background: var(--warning-soft);
  color: var(--warning);
}

.approval-banner strong,
.approval-banner span {
  display: block;
}

.approval-banner strong {
  color: var(--text-primary);
  font-size: 12px;
}

.approval-banner span {
  margin-top: 4px;
  color: var(--text-secondary);
  font-size: 10px;
  line-height: 1.5;
}

.diff-heading {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  color: var(--text-muted);
  font-size: 10px;
}

.diff-view {
  overflow: auto;
  max-height: 340px;
  margin: 0;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 7px;
  background: #10161d;
  color: #c9d5e1;
  font: 10px/1.65 var(--font-mono);
  white-space: pre;
}

.decision-block {
  padding-top: 15px;
  border-top: 1px solid var(--border);
}

.decision-block > strong {
  display: block;
  margin-bottom: 9px;
  font-size: 11px;
}

.decision-options {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px;
  margin-bottom: 10px;
}

.decision-options button {
  display: flex;
  gap: 9px;
  padding: 11px;
  cursor: pointer;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-surface);
  color: var(--text-muted);
  text-align: left;
}

.decision-options button:first-child.active {
  border-color: var(--success);
  background: var(--success-soft);
  color: var(--success);
}

.decision-options button:last-child.active {
  border-color: var(--danger);
  background: var(--danger-soft);
  color: var(--danger);
}

.decision-options strong,
.decision-options small {
  display: block;
}

.decision-options strong {
  color: var(--text-primary);
  font-size: 11px;
}

.decision-options small {
  margin-top: 3px;
  color: var(--text-muted);
  font-size: 9px;
}

.approval-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 14px;
  padding-top: 13px;
  border-top: 1px solid var(--border);
}

.approval-actions span {
  color: var(--text-muted);
  font-size: 9px;
}

.info-context {
  display: grid;
  grid-template-columns: 120px 1fr;
  margin-bottom: 14px;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.info-context div {
  padding: 10px;
}

.info-context div:first-child {
  border-right: 1px solid var(--border);
}

.info-context span,
.info-context strong {
  display: block;
}

.info-context span {
  color: var(--text-muted);
  font-size: 9px;
}

.info-context strong {
  margin-top: 4px;
  font-size: 10px;
}

.input-error {
  margin-bottom: 12px;
  padding: 10px;
  border: 1px solid var(--danger);
  border-radius: 7px;
  background: var(--danger-soft);
}

.input-error > strong {
  display: block;
  margin-bottom: 8px;
  color: var(--danger);
  font-size: 11px;
}
</style>
