const CHILD_NODE_IDS: Record<string, string> = {
  triage_agent: 'triage/triage_agent',
  supervisor_agent: 'investigation/supervisor_agent',
  investigator_agent: 'investigation/investigator_agent',
  begin_iteration: 'repair/begin_iteration',
  repair_supervisor_agent: 'repair/repair_supervisor_agent',
  fixer_agent: 'repair/fixer_agent',
  test_engineer_agent: 'repair/test_engineer_agent',
  aggregate_repair: 'repair/aggregate_repair',
  run_tests: 'validation/run_tests',
  reviewer_agent: 'validation/reviewer_agent',
  test_reviewer_agent: 'validation/test_reviewer_agent',
  aggregate_reviews: 'validation/aggregate_reviews',
  quality_gate: 'validation/quality_gate',
}

export function resolveWorkflowNodeId(runtimeName: string, namespace = ''): string {
  if (runtimeName.includes('/')) return runtimeName
  const dynamicAgentName = runtimeName.split(':')[0]
  if (dynamicAgentName && dynamicAgentName in CHILD_NODE_IDS) {
    return CHILD_NODE_IDS[dynamicAgentName] ?? runtimeName
  }
  if (namespace.includes('repair')) {
    return CHILD_NODE_IDS[runtimeName] ?? runtimeName
  }
  if (namespace.includes('validation')) {
    return CHILD_NODE_IDS[runtimeName] ?? runtimeName
  }
  if (namespace.includes('investigation') || namespace.includes('triage')) {
    return CHILD_NODE_IDS[runtimeName] ?? runtimeName
  }
  return CHILD_NODE_IDS[runtimeName] ?? runtimeName
}

export function splitStreamEvent(event: string): { mode: string; namespace: string } {
  const [mode, ...namespaceParts] = event.split('|')
  return { mode: mode ?? event, namespace: namespaceParts.join('|') }
}
