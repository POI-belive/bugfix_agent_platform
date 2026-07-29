import type { ThreadState } from '@langchain/langgraph-sdk'
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import type {
  ActiveRunProjection,
  BugfixState,
  HumanInterruptPayload,
} from '../entities/run/types'
import { normalizeThreadState, stateInterrupts } from '../entities/run/projection'
import type { NodeExecution, NodeRuntimeStatus } from '../entities/workflow/types'
import {
  resolveWorkflowNodeId,
  splitStreamEvent,
} from '../entities/workflow/runtime-node'
import {
  langGraphClient,
  resumeBugfixRun,
} from '../shared/api/langgraph'
import { readableError } from '../shared/api/errors'

export const useActiveRunStore = defineStore('active-run', () => {
  const projection = ref<ActiveRunProjection>({
    thread: null,
    run: null,
    state: null,
    executions: [],
    streamStatus: 'idle',
    streamError: '',
  })
  const loading = ref(false)
  const actionPending = ref(false)
  let streamController: AbortController | null = null
  let refreshTimer: number | null = null

  const state = computed(() => projection.value.state?.values ?? {})
  const interrupts = computed(() => stateInterrupts(projection.value.state))
  const activeInterrupt = computed(() => {
    const interrupt = interrupts.value[0]
    return interrupt
      ? {
          ...interrupt,
          value:
            interrupt.value && typeof interrupt.value === 'object'
              ? (interrupt.value as HumanInterruptPayload)
              : ({ message: String(interrupt.value ?? '') } as HumanInterruptPayload),
        }
      : null
  })

  async function load(threadId: string, runId?: string): Promise<void> {
    stop()
    loading.value = true
    projection.value.streamError = ''
    try {
      const [thread, threadState, runs] = await Promise.all([
        langGraphClient.threads.get<BugfixState>(threadId),
        langGraphClient.threads.getState<BugfixState>(threadId, undefined, { subgraphs: true }),
        langGraphClient.runs.list(threadId, { limit: 20 }),
      ])
      const normalizedState = normalizeThreadState(thread, threadState)
      projection.value.thread = thread
      projection.value.state = normalizedState
      projection.value.run =
        runs.find((item) => item.run_id === runId) ??
        runs.sort((a, b) => b.created_at.localeCompare(a.created_at))[0] ??
        null
      rebuildFromState(normalizedState)
      const run = projection.value.run
      if (run && ['pending', 'running'].includes(run.status)) {
        void connectStream(threadId, run.run_id)
      } else {
        projection.value.streamStatus = 'closed'
      }
      startRefresh(threadId)
    } catch (caught) {
      projection.value.streamStatus = 'error'
      projection.value.streamError = readableError(caught)
    } finally {
      loading.value = false
    }
  }

  function rebuildFromState(threadState: ThreadState<BugfixState>): void {
    const now = threadState.created_at ?? new Date().toISOString()
    const taskNames = new Set(threadState.tasks.map((task) => task.name))
    for (const nodeName of threadState.next) {
      // State 的 next 与 tasks 通常描述同一待执行节点，避免生成两条重复时间线。
      if (taskNames.has(nodeName)) continue
      ensureExecution(nodeName, '', 'running', undefined, now)
    }
    for (const task of threadState.tasks) {
      const status: NodeRuntimeStatus = task.error
        ? 'error'
        : task.interrupts.length
          ? 'interrupted'
          : task.result !== undefined
            ? 'completed'
            : 'running'
      ensureExecution(
        task.name,
        task.checkpoint?.checkpoint_ns ?? '',
        status,
        (task as unknown as { input?: unknown }).input,
        now,
        task.id,
      )
      if (task.result !== undefined || task.error) {
        finishExecution(task.id, task.name, status, task.result, task.error ?? undefined, now)
      }
    }
    const writes = threadState.metadata?.writes
    if (writes && typeof writes === 'object' && !Array.isArray(writes)) {
      for (const [nodeName, output] of Object.entries(writes)) {
        if (nodeName.startsWith('__')) continue
        const execution =
          latestExecution(nodeName) ??
          ensureExecution(nodeName, '', 'completed', undefined, now)
        execution.output = output
        execution.finishedAt = now
      }
    }
  }

  async function connectStream(threadId: string, runId: string): Promise<void> {
    streamController?.abort()
    streamController = new AbortController()
    projection.value.streamStatus = 'connecting'
    projection.value.streamError = ''
    try {
      const stream = langGraphClient.runs.joinStream(threadId, runId, {
        signal: streamController.signal,
        cancelOnDisconnect: false,
        streamMode: ['tasks', 'updates', 'custom'],
      })
      projection.value.streamStatus = 'connected'
      for await (const chunk of stream) {
        consumeChunk(chunk.event, chunk.data)
      }
      projection.value.streamStatus = 'closed'
      await refresh(threadId)
    } catch (caught) {
      if (streamController?.signal.aborted) return
      const message = readableError(caught)
      if (message.toLowerCase().includes('aborted')) {
        projection.value.streamStatus = 'closed'
        projection.value.streamError = ''
        await refresh(threadId)
        return
      }
      projection.value.streamStatus = 'error'
      projection.value.streamError = message
    }
  }

  function consumeChunk(rawEvent: string, data: unknown): void {
    const { mode, namespace } = splitStreamEvent(rawEvent)
    const now = new Date().toISOString()
    if (mode === 'tasks' && data && typeof data === 'object') {
      const task = data as Record<string, unknown>
      const runtimeName = String(task.name ?? 'unknown')
      const id = String(task.id ?? `${runtimeName}-${Date.now()}`)
      if ('input' in task) {
        ensureExecution(runtimeName, namespace, 'running', task.input, now, id)
      } else if ('error' in task && task.error) {
        finishExecution(id, runtimeName, 'error', undefined, String(task.error), now)
      } else if ('result' in task) {
        finishExecution(id, runtimeName, 'completed', task.result, undefined, now)
      }
      if (Array.isArray(task.interrupts) && task.interrupts.length > 0) {
        finishExecution(id, runtimeName, 'interrupted', task.result, undefined, now)
      }
      return
    }
    if (mode === 'updates' && data && typeof data === 'object') {
      for (const [runtimeName, output] of Object.entries(data as Record<string, unknown>)) {
        const execution = latestExecution(runtimeName) ??
          ensureExecution(runtimeName, namespace, 'completed', undefined, now)
        execution.output = output
        execution.status = 'completed'
        execution.finishedAt = now
        execution.durationMs = duration(execution.startedAt, now)
      }
      return
    }
    if (mode === 'custom') {
      const payload = data as Record<string, unknown>
      const runtimeName = String(payload?.node_id ?? payload?.node ?? '')
      if (!runtimeName) return
      const execution =
        latestExecution(runtimeName) ??
        ensureExecution(runtimeName, namespace, 'running', undefined, now)
      execution.progressEvents.push({ at: now, payload: data })
    }
  }

  function ensureExecution(
    runtimeName: string,
    namespace: string,
    status: NodeRuntimeStatus,
    input: unknown,
    at: string,
    executionId?: string,
  ): NodeExecution {
    const existing = executionId
      ? projection.value.executions.find((item) => item.executionId === executionId)
      : latestExecution(runtimeName, true)
    if (existing) {
      existing.status = status
      if (input !== undefined) existing.input = input
      return existing
    }
    const created: NodeExecution = {
      executionId: executionId ?? `${runtimeName}-${Date.now()}-${Math.random()}`,
      nodeId: resolveWorkflowNodeId(runtimeName, namespace),
      runtimeName,
      namespace,
      status,
      startedAt: at,
      iteration: Number(state.value.iteration ?? 0),
      input,
      progressEvents: [],
    }
    projection.value.executions.push(created)
    return created
  }

  function finishExecution(
    executionId: string,
    runtimeName: string,
    status: NodeRuntimeStatus,
    output: unknown,
    error: string | undefined,
    at: string,
  ): void {
    const execution =
      projection.value.executions.find((item) => item.executionId === executionId) ??
      latestExecution(runtimeName) ??
      ensureExecution(runtimeName, '', status, undefined, at, executionId)
    execution.status = status
    execution.output = output
    if (error !== undefined) {
      execution.error = error
    } else {
      delete execution.error
    }
    execution.finishedAt = at
    execution.durationMs = duration(execution.startedAt, at)
  }

  function latestExecution(runtimeName: string, onlyOpen = false): NodeExecution | undefined {
    return [...projection.value.executions]
      .reverse()
      .find(
        (item) =>
          (item.runtimeName === runtimeName || item.nodeId === runtimeName) &&
          (!onlyOpen || ['running', 'interrupted'].includes(item.status)),
      )
  }

  async function refresh(threadId: string): Promise<void> {
    try {
      const [thread, threadState, runs] = await Promise.all([
        langGraphClient.threads.get<BugfixState>(threadId),
        langGraphClient.threads.getState<BugfixState>(threadId, undefined, { subgraphs: true }),
        langGraphClient.runs.list(threadId, { limit: 5 }),
      ])
      const normalizedState = normalizeThreadState(thread, threadState)
      projection.value.thread = thread
      projection.value.state = normalizedState
      projection.value.run =
        runs.sort((a, b) => b.created_at.localeCompare(a.created_at))[0] ?? null
      rebuildFromState(normalizedState)
    } catch (caught) {
      projection.value.streamError = readableError(caught)
    }
  }

  async function resume(response: unknown): Promise<void> {
    const threadId = projection.value.thread?.thread_id
    if (!threadId) return
    actionPending.value = true
    projection.value.streamError = ''
    try {
      const run = await resumeBugfixRun(threadId, response)
      projection.value.run = run
      await connectStream(threadId, run.run_id)
    } catch (caught) {
      projection.value.streamError = readableError(caught)
      throw caught
    } finally {
      actionPending.value = false
    }
  }

  async function cancel(): Promise<void> {
    const threadId = projection.value.thread?.thread_id
    const runId = projection.value.run?.run_id
    if (!threadId || !runId) return
    actionPending.value = true
    try {
      await langGraphClient.runs.cancel(threadId, runId, true, 'interrupt')
      await refresh(threadId)
    } finally {
      actionPending.value = false
    }
  }

  function startRefresh(threadId: string): void {
    if (refreshTimer !== null) window.clearInterval(refreshTimer)
    refreshTimer = window.setInterval(() => {
      void refresh(threadId)
    }, 4000)
  }

  function stop(): void {
    streamController?.abort()
    streamController = null
    if (refreshTimer !== null) window.clearInterval(refreshTimer)
    refreshTimer = null
  }

  function duration(start: string, end: string): number {
    return Math.max(0, new Date(end).getTime() - new Date(start).getTime())
  }

  return {
    projection,
    state,
    interrupts,
    activeInterrupt,
    loading,
    actionPending,
    load,
    refresh,
    resume,
    cancel,
    stop,
  }
})
