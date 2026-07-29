import { defineStore } from 'pinia'
import { ref } from 'vue'

import type { WorkflowDefinition } from '../entities/workflow/types'
import { platformApi } from '../shared/api/platform'
import { readableError } from '../shared/api/errors'

export const useWorkflowDefinitionStore = defineStore('workflow-definition', () => {
  const definition = ref<WorkflowDefinition | null>(null)
  const loading = ref(false)
  const error = ref('')

  async function load(force = false): Promise<void> {
    if (definition.value && !force) return
    loading.value = true
    error.value = ''
    try {
      definition.value = await platformApi.getWorkflowDefinition()
    } catch (caught) {
      error.value = readableError(caught)
    } finally {
      loading.value = false
    }
  }

  return { definition, loading, error, load }
})
