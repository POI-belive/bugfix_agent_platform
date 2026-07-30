import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { readableError } from '../shared/api/errors'
import {
  platformApi,
  type ModelConfig,
  type ModelConfigUpdate,
  type ModelProviderItem,
} from '../shared/api/platform'

export const useModelConfigStore = defineStore('model-config', () => {
  const config = ref<ModelConfig | null>(null)
  const providers = ref<ModelProviderItem[]>([])
  const loading = ref(false)
  const saving = ref(false)
  const error = ref('')

  const configured = computed(() => Boolean(config.value?.api_key_configured))

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      config.value = await platformApi.getModelConfig()
    } catch (caught) {
      error.value = readableError(caught)
    } finally {
      loading.value = false
    }
  }

  async function loadProviders(): Promise<void> {
    const response = await platformApi.listModelProviders()
    providers.value = response.items
  }

  async function loadAll(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      const [providerResponse, configResponse] = await Promise.all([
        platformApi.listModelProviders(),
        platformApi.getModelConfig(),
      ])
      providers.value = providerResponse.items
      config.value = configResponse
    } catch (caught) {
      error.value = readableError(caught)
    } finally {
      loading.value = false
    }
  }

  async function save(payload: ModelConfigUpdate): Promise<ModelConfig | null> {
    saving.value = true
    error.value = ''
    try {
      const response = await platformApi.updateModelConfig(payload)
      // 保存接口返回的是最新公开配置，直接写入全局状态，避免侧边栏等待路由切换后才刷新。
      config.value = response
      return response
    } catch (caught) {
      error.value = readableError(caught)
      return null
    } finally {
      saving.value = false
    }
  }

  return {
    config,
    providers,
    loading,
    saving,
    error,
    configured,
    load,
    loadProviders,
    loadAll,
    save,
  }
})
