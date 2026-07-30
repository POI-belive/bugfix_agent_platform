import type { Interrupt, Run, Thread, ThreadState } from '@langchain/langgraph-sdk'

import type { NodeExecution } from '../workflow/types'

export interface BugfixState extends Record<string, unknown> {
  project_path?: string
  bug_title?: string
  bug_description?: string
  reproduction_steps?: string[]
  expected_behavior?: string
  actual_behavior?: string
  test_command?: string[]
  run_id?: string
  iteration?: number
  max_iterations?: number
  final_status?: string
  validation_passed?: boolean
  validation_outcome?: string
  validation_feedback?: string
  quality_gate_report?: Record<string, unknown>
  test_report?: Record<string, unknown>
  review?: Record<string, unknown>
  review_results?: unknown[]
  repair?: Record<string, unknown>
  code_repair?: Record<string, unknown>
  test_repair?: Record<string, unknown>
  investigation_plan?: Record<string, unknown>
  investigation_results?: unknown[]
  triage?: Record<string, unknown>
  approval?: Record<string, unknown>
  artifact_refs?: unknown[]
  platform_errors?: unknown[]
}

export interface CreateBugfixRunInput {
  project_path: string
  bug_title?: string
  bug_description?: string
  reproduction_steps?: string[]
  expected_behavior?: string
  actual_behavior?: string
  risk_override: boolean
  test_command: string[]
}

export interface RunSummary {
  threadId: string
  title: string
  project: string
  status: Thread['status']
  finalStatus?: string | undefined
  iteration: number
  updatedAt: string
  interrupts: Interrupt[]
}

export interface ActiveRunProjection {
  thread: Thread<BugfixState> | null
  run: Run | null
  state: ThreadState<BugfixState> | null
  executions: NodeExecution[]
  streamStatus: 'idle' | 'connecting' | 'connected' | 'closed' | 'error'
  streamError: string
}

export interface HumanInterruptPayload extends Record<string, unknown> {
  kind?: 'bug_information_required' | 'patch_approval' | 'patch_approval_correction_required'
  message?: string
}
