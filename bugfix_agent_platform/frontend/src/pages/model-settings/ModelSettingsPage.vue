<script setup lang="ts">
import {
  PhArrowClockwise,
  PhCheckCircle,
  PhFloppyDisk,
  PhKey,
  PhWarningCircle,
} from '@phosphor-icons/vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import type { ModelConfig } from '../../shared/api/platform'
import { useModelConfigStore } from '../../stores/model-config'

const formRef = ref<FormInstance>()
const modelConfigStore = useModelConfigStore()

const form = reactive({
  provider: 'deepseek' as ModelConfig['provider'],
  apiKey: '',
  baseUrl: 'https://api.deepseek.com',
  model: 'deepseek-v4-pro',
  anthropicVersion: '2023-06-01',
})

const rules: FormRules = {
  provider: [{ required: true, message: '请选择模型供应商', trigger: 'change' }],
  baseUrl: [{ required: true, message: '请输入 Base URL', trigger: 'blur' }],
  model: [{ required: true, message: '请输入模型名', trigger: 'blur' }],
  anthropicVersion: [{ required: true, message: '请输入 Anthropic-Version', trigger: 'blur' }],
}

const config = computed(() => modelConfigStore.config)
const providers = computed(() => modelConfigStore.providers)
const loading = computed(() => modelConfigStore.loading)
const saving = computed(() => modelConfigStore.saving)
const error = computed(() => modelConfigStore.error)
const statusType = computed(() => (config.value?.api_key_configured ? 'success' : 'warning'))
const providerLabel = computed(
  () => providers.value.find((item) => item.provider === form.provider)?.label ?? form.provider,
)

onMounted(() => void load())

async function load(): Promise<void> {
  await modelConfigStore.loadAll()
  syncFormFromConfig()
}

async function save(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  const response = await modelConfigStore.save({
    provider: form.provider,
    ...(form.apiKey.trim() ? { api_key: form.apiKey.trim() } : {}),
    base_url: form.baseUrl.trim(),
    model: form.model.trim(),
    anthropic_version: form.anthropicVersion.trim(),
  })
  if (response) {
    form.apiKey = ''
    ElMessage.success('模型配置已保存')
  }
}

function selectProvider(provider: ModelConfig['provider']): void {
  form.provider = provider
  const item = providers.value.find((candidate) => candidate.provider === provider)
  if (!item) return
  form.baseUrl = item.default_base_url
  form.model = item.default_model
  form.apiKey = ''
  if (provider !== 'anthropic') {
    form.anthropicVersion = '2023-06-01'
  }
}

function syncFormFromConfig(): void {
  const response = modelConfigStore.config
  if (!response) return
  form.provider = response.provider
  form.apiKey = ''
  form.baseUrl = response.base_url
  form.model = response.model
  form.anthropicVersion = response.anthropic_version
}
</script>

<template>
  <section class="page settings-page">
    <div class="page-heading">
      <div>
        <h2>模型配置</h2>
        <p>配置内部模型网关使用的供应商、凭证和默认模型。</p>
      </div>
      <ElButton
        :loading="loading"
        @click="load"
      >
        <PhArrowClockwise :size="17" />重新读取
      </ElButton>
    </div>

    <ElAlert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <div class="settings-layout">
      <div class="surface form-surface">
        <div class="config-status">
          <component
            :is="config?.api_key_configured ? PhCheckCircle : PhWarningCircle"
            :size="28"
            weight="fill"
          />
          <div>
            <strong>{{ config?.api_key_configured ? `${providerLabel} Key 已配置` : `${providerLabel} Key 未配置` }}</strong>
            <span>{{ config?.api_key_hint || '保存后将写入模型网关配置' }}</span>
          </div>
          <ElTag :type="statusType">
            {{ config?.provider ?? form.provider }}
          </ElTag>
        </div>

        <ElForm
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
        >
          <ElFormItem
            label="模型供应商"
            prop="provider"
          >
            <ElSelect
              v-model="form.provider"
              @change="selectProvider"
            >
              <ElOption
                v-for="provider in providers"
                :key="provider.provider"
                :label="provider.label"
                :value="provider.provider"
              />
            </ElSelect>
          </ElFormItem>

          <ElFormItem :label="`${providerLabel} API Key`">
            <ElInput
              v-model="form.apiKey"
              type="password"
              show-password
              placeholder="留空表示保持当前 Key"
              autocomplete="off"
            >
              <template #prefix>
                <PhKey :size="16" />
              </template>
            </ElInput>
          </ElFormItem>

          <div class="two-columns">
            <ElFormItem
              label="Base URL"
              prop="baseUrl"
            >
              <ElInput
                v-model="form.baseUrl"
                class="mono"
              />
            </ElFormItem>
            <ElFormItem
              label="模型名"
              prop="model"
            >
              <ElInput
                v-model="form.model"
                class="mono"
              />
            </ElFormItem>
          </div>

          <ElFormItem
            v-if="form.provider === 'anthropic'"
            label="Anthropic-Version"
            prop="anthropicVersion"
          >
            <ElInput
              v-model="form.anthropicVersion"
              class="mono"
            />
          </ElFormItem>

          <div class="form-actions">
            <ElButton
              type="primary"
              :loading="saving"
              @click="save"
            >
              <PhFloppyDisk
                :size="17"
                weight="fill"
              />
              保存配置
            </ElButton>
          </div>
        </ElForm>
      </div>

      <aside class="surface apply-panel">
        <strong>生效方式</strong>
        <p>Hermes 固定调用内部模型网关；网关每次请求都会读取最新配置。保存后，新任务会直接使用新的 Key、供应商和模型。</p>
        <code>Hermes → Model Gateway → {{ providerLabel }}</code>
        <ElAlert
          v-if="config?.restart_required"
          title="当前配置需要重启依赖服务后生效。"
          type="warning"
          show-icon
          :closable="false"
        />
        <ElAlert
          v-else
          title="已启用热更新，保存后无需重启 Hermes。"
          type="success"
          show-icon
          :closable="false"
        />
      </aside>
    </div>
  </section>
</template>

<style scoped>
.settings-page {
  max-width: 1180px;
}

.settings-layout {
  display: grid;
  grid-template-columns: minmax(620px, 820px) 300px;
  gap: 18px;
  align-items: start;
}

.form-surface {
  padding: 22px 24px;
}

.config-status {
  display: grid;
  grid-template-columns: 36px 1fr auto;
  gap: 12px;
  align-items: center;
  margin-bottom: 24px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--border);
  color: var(--success);
}

.config-status strong,
.config-status span {
  display: block;
}

.config-status span {
  margin-top: 4px;
  color: var(--text-secondary);
  font-size: 12px;
}

.two-columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.apply-panel {
  padding: 18px;
}

.apply-panel strong {
  display: block;
  margin-bottom: 8px;
}

.apply-panel p {
  margin: 0 0 14px;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.6;
}

.apply-panel code {
  display: block;
  margin-bottom: 14px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 7px;
  background: var(--bg-subtle);
  color: var(--text-primary);
  font-size: 12px;
  white-space: normal;
  word-break: break-all;
}
</style>
