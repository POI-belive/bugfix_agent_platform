<script setup lang="ts">
import { PhArrowLeft, PhBug, PhFlask, PhFolderOpen, PhPlay } from '@phosphor-icons/vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import type { CreateBugfixRunInput } from '../../entities/run/types'
import { createBugfixRun } from '../../shared/api/langgraph'
import { readableError } from '../../shared/api/errors'
import { platformApi, type ProjectItem } from '../../shared/api/platform'

const router = useRouter()
const formRef = ref<FormInstance>()
const projects = ref<ProjectItem[]>([])
const loadingProjects = ref(false)
const submitting = ref(false)
const pageError = ref('')

const form = reactive({
  projectId: '',
  bugTitle: '',
  bugDescription: '',
  reproductionSteps: '',
  expectedBehavior: '',
  actualBehavior: '',
  testCommand: 'python -m pytest -q',
  riskOverride: false,
})

const rules: FormRules = {
  projectId: [{ required: true, message: '请选择测试项目', trigger: 'change' }],
  testCommand: [{ required: true, message: '请输入测试命令', trigger: 'blur' }],
}

const selectedProject = computed(() =>
  projects.value.find((item) => item.id === form.projectId),
)

onMounted(async () => {
  loadingProjects.value = true
  try {
    const response = await platformApi.listProjects()
    projects.value = response.items
    if (projects.value.length === 1) {
      selectProject(projects.value[0]!)
    }
  } catch (caught) {
    pageError.value = readableError(caught)
  } finally {
    loadingProjects.value = false
  }
})

function selectProject(project: ProjectItem): void {
  form.projectId = project.id
  form.testCommand = project.default_test_command.join(' ')
}

function splitCommand(value: string): string[] {
  return value.match(/(?:[^\s"]+|"[^"]*")+/g)?.map((part) => part.replace(/^"|"$/g, '')) ?? []
}

function optionalText(value: string): string | undefined {
  const trimmed = value.trim()
  return trimmed || undefined
}

function optionalSteps(value: string): string[] | undefined {
  const steps = value
    .split('\n')
    .map((item) => item.replace(/^\s*\d+[.)、]?\s*/, '').trim())
    .filter(Boolean)
  return steps.length > 0 ? steps : undefined
}

async function submit(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid || !selectedProject.value) return
  submitting.value = true
  pageError.value = ''
  try {
    const bugTitle = optionalText(form.bugTitle)
    const bugDescription = optionalText(form.bugDescription)
    const reproductionSteps = optionalSteps(form.reproductionSteps)
    const expectedBehavior = optionalText(form.expectedBehavior)
    const actualBehavior = optionalText(form.actualBehavior)
    const input: CreateBugfixRunInput = {
      project_path: selectedProject.value.relative_path,
      ...(bugTitle ? { bug_title: bugTitle } : {}),
      ...(bugDescription ? { bug_description: bugDescription } : {}),
      ...(reproductionSteps ? { reproduction_steps: reproductionSteps } : {}),
      ...(expectedBehavior ? { expected_behavior: expectedBehavior } : {}),
      ...(actualBehavior ? { actual_behavior: actualBehavior } : {}),
      risk_override: form.riskOverride,
      test_command: splitCommand(form.testCommand),
    }
    const { thread, run } = await createBugfixRun(input)
    ElMessage.success('工作流已启动')
    await router.push({ name: 'run-detail', params: { threadId: thread.thread_id }, query: { run: run.run_id } })
  } catch (caught) {
    pageError.value = readableError(caught)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <section class="page create-page">
    <div class="page-heading">
      <div>
        <ElButton
          text
          tag="router-link"
          to="/runs"
          class="back-link"
        >
          <PhArrowLeft :size="16" /> 返回运行列表
        </ElButton>
        <h2>提交 Bug 线索</h2>
        <p>可以只选择项目并启动，让 Agent 先结合代码、测试和项目文档推断问题；信息越具体，越容易形成可验证修复。</p>
      </div>
    </div>

    <ElAlert
      v-if="pageError"
      :title="pageError"
      type="error"
      show-icon
      :closable="false"
    />

    <div class="create-layout">
      <div class="surface form-surface">
        <ElForm
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
        >
          <section class="form-section">
            <div class="section-heading">
              <span><PhFolderOpen :size="18" /></span>
              <div><strong>测试项目</strong><small>从后端白名单目录选择，浏览器不会获得宿主机任意路径。</small></div>
            </div>
            <ElFormItem
              label="项目"
              prop="projectId"
            >
              <ElSelect
                v-model="form.projectId"
                v-loading="loadingProjects"
                filterable
                placeholder="选择本地测试项目"
                @change="(id: string) => { const item = projects.find((p) => p.id === id); if (item) selectProject(item) }"
              >
                <ElOption
                  v-for="project in projects"
                  :key="project.id"
                  :label="project.label"
                  :value="project.id"
                >
                  <div class="project-option">
                    <strong>{{ project.label }}</strong>
                    <span>{{ project.relative_path }}</span>
                  </div>
                </ElOption>
              </ElSelect>
            </ElFormItem>
            <p
              v-if="selectedProject?.description"
              class="project-description"
            >
              {{ selectedProject.description }}
            </p>
          </section>

          <section class="form-section">
            <div class="section-heading">
              <span><PhBug :size="18" /></span>
              <div><strong>问题线索</strong><small>这些字段都是可选项；信息不足时分诊 Agent 会请求人工补充。</small></div>
            </div>
            <ElFormItem
              label="Bug 标题"
              prop="bugTitle"
            >
              <ElInput
                v-model="form.bugTitle"
                maxlength="120"
                show-word-limit
                placeholder="可选，例如：折扣为 0 时订单结算异常"
              />
            </ElFormItem>
            <ElFormItem
              label="详细描述"
              prop="bugDescription"
            >
              <ElInput
                v-model="form.bugDescription"
                type="textarea"
                :rows="4"
                placeholder="可选，影响范围、出现频率、用户原话、日志片段或任何已知线索"
              />
            </ElFormItem>
            <div class="two-columns">
              <ElFormItem
                label="预期行为"
                prop="expectedBehavior"
              >
                <ElInput
                  v-model="form.expectedBehavior"
                  type="textarea"
                  :rows="3"
                />
              </ElFormItem>
              <ElFormItem
                label="实际行为"
                prop="actualBehavior"
              >
                <ElInput
                  v-model="form.actualBehavior"
                  type="textarea"
                  :rows="3"
                />
              </ElFormItem>
            </div>
          </section>

          <section class="form-section">
            <div class="section-heading">
              <span><PhFlask :size="18" /></span>
              <div><strong>复现与验证</strong><small>每行一个步骤。测试命令以参数数组安全传递，不经过 Shell 拼接。</small></div>
            </div>
            <ElFormItem
              label="复现步骤"
              prop="reproductionSteps"
            >
              <ElInput
                v-model="form.reproductionSteps"
                type="textarea"
                :rows="5"
                placeholder="可选，每行一个线索。例如：&#10;1. 启动测试项目&#10;2. 调用 calculate_discount(100, 0)&#10;3. 观察异常"
              />
            </ElFormItem>
            <ElFormItem
              label="测试命令"
              prop="testCommand"
            >
              <ElInput
                v-model="form.testCommand"
                class="mono"
              />
            </ElFormItem>
            <ElCheckbox v-model="form.riskOverride">
              允许处理分诊为高风险的修改
            </ElCheckbox>
          </section>

          <div class="form-actions">
            <ElButton
              tag="router-link"
              to="/runs"
            >
              取消
            </ElButton>
            <ElButton
              type="primary"
              :loading="submitting"
              @click="submit"
            >
              <PhPlay
                :size="17"
                weight="fill"
              />
              启动工作流
            </ElButton>
          </div>
        </ElForm>
      </div>

      <aside class="create-aside">
        <div class="aside-index">
          01
        </div>
        <strong>先由分诊 Agent 判断</strong>
        <p>规范化问题、检查信息完整度，并标识风险。</p>
        <div class="aside-index">
          02
        </div>
        <strong>主管 Agent 拆解任务</strong>
        <p>调查和修复阶段会把任务分发给不同专长的执行 Agent。</p>
        <div class="aside-index">
          03
        </div>
        <strong>确定性门禁与人工审批</strong>
        <p>测试和双 Reviewer 通过后，才会进入可读、可操作的人工审批页面。</p>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.create-page {
  max-width: 1220px;
}

.back-link {
  margin: -7px 0 10px -14px;
}

.create-layout {
  display: grid;
  grid-template-columns: minmax(640px, 850px) 260px;
  gap: 22px;
  align-items: start;
}

.form-surface {
  padding: 4px 24px 20px;
}

.form-section {
  padding: 22px 0 18px;
  border-bottom: 1px solid var(--border);
}

.section-heading {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 18px;
}

.section-heading > span {
  display: grid;
  width: 31px;
  height: 31px;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 7px;
  background: var(--accent-soft);
  color: var(--accent);
}

.section-heading strong,
.section-heading small {
  display: block;
}

.section-heading small {
  margin-top: 4px;
  color: var(--text-muted);
  font-weight: 400;
}

.two-columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.project-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
}

.project-option span {
  color: var(--text-muted);
  font: 11px var(--font-mono);
}

.project-description {
  margin: -7px 0 0;
  color: var(--text-secondary);
  line-height: 1.6;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 20px;
}

.create-aside {
  position: sticky;
  top: 96px;
  padding: 20px;
  border-left: 2px solid var(--border-strong);
}

.create-aside strong {
  display: block;
  margin-bottom: 4px;
}

.create-aside p {
  margin: 0 0 24px;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.65;
}

.aside-index {
  margin-bottom: 6px;
  color: var(--accent);
  font: 700 10px var(--font-mono);
  letter-spacing: 0.12em;
}
</style>
