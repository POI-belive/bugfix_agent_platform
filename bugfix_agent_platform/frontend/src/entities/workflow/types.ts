export type WorkflowNodeKind =
  | 'platform'
  | 'subgraph'
  | 'supervisor_agent'
  | 'executor_agent'
  | 'reviewer_agent'
  | 'gate'
  | 'human'
  | 'terminal'

export interface WorkflowNodeDefinition {
  label: string
  kind: WorkflowNodeKind
  role: string
  description: string
  parent_id?: string
  agent_id?: string
  dynamic?: boolean
  children?: string[]
  input_keys: string[]
  output_keys: string[]
}

export interface WorkflowEdgeDefinition {
  id: string
  source: string
  target: string
  label?: string
  kind?: 'conditional' | 'loop' | 'failure'
  hidden?: boolean
}

export interface WorkflowDefinition {
  schema_version: number
  workflow_id: string
  graph_version: string
  label: string
  description: string
  nodes: Record<string, WorkflowNodeDefinition>
  edges: WorkflowEdgeDefinition[]
}

export type NodeRuntimeStatus =
  | 'pending'
  | 'running'
  | 'completed'
  | 'interrupted'
  | 'error'
  | 'skipped'

export interface NodeExecution {
  executionId: string
  nodeId: string
  runtimeName: string
  namespace: string
  status: NodeRuntimeStatus
  startedAt: string
  finishedAt?: string
  durationMs?: number
  iteration?: number
  attempt?: number
  input?: unknown
  output?: unknown
  error?: string
  progressEvents: Array<{
    at: string
    payload: unknown
  }>
}
