import type { Interrupt, Thread, ThreadState, ThreadTask } from '@langchain/langgraph-sdk'

import type { BugfixState, RunSummary } from './types'

export function flattenInterrupts(
  interrupts: Thread<BugfixState>['interrupts'] | undefined,
): Interrupt[] {
  if (!interrupts) return []
  return Object.values(interrupts).flat()
}

export function toRunSummary(thread: Thread<BugfixState>): RunSummary {
  const values = thread.values ?? {}
  return {
    threadId: thread.thread_id,
    title:
      String(values.bug_title ?? thread.metadata?.bug_title ?? '').trim() ||
      '未命名 Bug 修复',
    project: String(values.project_path ?? thread.metadata?.project_path ?? '未知项目'),
    status: thread.status,
    ...(values.final_status && values.final_status !== 'running'
      ? { finalStatus: String(values.final_status) }
      : {}),
    iteration: Number(values.iteration ?? 0),
    updatedAt: thread.state_updated_at ?? thread.updated_at,
    interrupts: flattenInterrupts(thread.interrupts),
  }
}

export function stateInterrupts(state: ThreadState<BugfixState> | null): Interrupt[] {
  if (!state) return []
  return state.tasks.flatMap((task) => task.interrupts ?? [])
}

export function normalizeThreadState(
  thread: Thread<BugfixState>,
  threadState: ThreadState<BugfixState>,
): ThreadState<BugfixState> {
  const stateValues = isRecord(threadState.values) ? threadState.values : {}
  const threadValues = isRecord(thread.values) ? thread.values : {}
  const values =
    Object.keys(stateValues).length > 0 ? stateValues : (threadValues as BugfixState)
  const interruptTasks =
    threadState.tasks.length > 0
      ? threadState.tasks
      : buildInterruptTasks(thread.interrupts)
  return {
    ...threadState,
    values,
    next:
      threadState.next.length > 0
        ? threadState.next
        : interruptTasks.map((task) => task.name),
    tasks: interruptTasks,
  }
}

function buildInterruptTasks(
  groupedInterrupts: Thread<BugfixState>['interrupts'],
): Array<ThreadTask<BugfixState>> {
  return Object.entries(groupedInterrupts ?? {}).map(([taskId, interrupts]) => ({
    id: taskId,
    name: interruptNodeName(interrupts),
    error: null,
    interrupts,
    checkpoint: null,
    state: null,
  }))
}

function interruptNodeName(interrupts: Interrupt[]): string {
  const value = interrupts[0]?.value
  const kind = isRecord(value) ? value.kind : undefined
  return kind === 'bug_information_required'
    ? 'request_more_information'
    : 'human_approval'
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}
