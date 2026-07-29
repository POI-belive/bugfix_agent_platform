import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import type { BugfixState, RunSummary } from '../entities/run/types'
import { toRunSummary } from '../entities/run/projection'
import { langGraphClient } from '../shared/api/langgraph'
import { readableError } from '../shared/api/errors'

export const useRunListStore = defineStore('run-list', () => {
  const items = ref<RunSummary[]>([])
  const loading = ref(false)
  const error = ref('')
  const query = ref('')
  const statusFilter = ref('')

  const filteredItems = computed(() => {
    const keyword = query.value.trim().toLowerCase()
    return items.value.filter((item) => {
      if (statusFilter.value && item.status !== statusFilter.value) return false
      if (!keyword) return true
      return `${item.title} ${item.project} ${item.threadId}`.toLowerCase().includes(keyword)
    })
  })

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      const threads = await langGraphClient.threads.search<BugfixState>({
        limit: 100,
        sortBy: 'updated_at',
        sortOrder: 'desc',
      })
      items.value = threads.map(toRunSummary)
    } catch (caught) {
      error.value = readableError(caught)
    } finally {
      loading.value = false
    }
  }

  return { items, filteredItems, loading, error, query, statusFilter, load }
})
