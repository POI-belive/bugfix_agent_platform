import { MarkerType, type Edge, type Node } from '@vue-flow/core'
import ELK from 'elkjs/lib/elk.bundled.js'

import type { NodeExecution, WorkflowDefinition } from '../../entities/workflow/types'

export interface CanvasNodeData extends Record<string, unknown> {
  definitionId: string
  label: string
  role: string
  kind: string
  description: string
  status: string
  latestExecution?: NodeExecution
  childCount?: number
}

const elk = new ELK()
const CHILD_WIDTH = 226
const CHILD_HEIGHT = 92
const ROOT_WIDTH = 238
const ROOT_HEIGHT = 94

export async function buildCanvasElements(
  definition: WorkflowDefinition,
  executions: NodeExecution[],
): Promise<{ nodes: Node<CanvasNodeData>[]; edges: Edge[] }> {
  const latestByNode = latestExecutions(executions)
  const childPositions = new Map<string, { x: number; y: number }>()
  const groupSizes = new Map<string, { width: number; height: number }>()

  for (const [parentId, parentDefinition] of Object.entries(definition.nodes)) {
    const childIds = parentDefinition.children ?? []
    if (childIds.length === 0) continue
    const childSet = new Set(childIds)
    const childEdges = definition.edges.filter(
      (edge) => childSet.has(edge.source) && childSet.has(edge.target) && !edge.hidden,
    )
    const internalDirection =
      parentId === 'repair' || parentId === 'validation' ? 'DOWN' : 'RIGHT'
    const layout = await elk.layout({
      id: `group-${parentId}`,
      layoutOptions: {
        'elk.algorithm': 'layered',
        'elk.direction': internalDirection,
        'elk.spacing.nodeNode': '26',
        'elk.layered.spacing.nodeNodeBetweenLayers': '34',
        'elk.edgeRouting': 'ORTHOGONAL',
      },
      children: childIds.map((id) => ({
        id,
        width: CHILD_WIDTH,
        height: CHILD_HEIGHT,
      })),
      edges: childEdges.map((edge) => ({
        id: edge.id,
        sources: [edge.source],
        targets: [edge.target],
      })),
    })
    const paddingX = 24
    const paddingTop = 72
    for (const child of layout.children ?? []) {
      childPositions.set(child.id, {
        x: (child.x ?? 0) + paddingX,
        y: (child.y ?? 0) + paddingTop,
      })
    }
    const layoutSize = layout as unknown as { width?: number; height?: number }
    groupSizes.set(parentId, {
      width: Math.max(286, (layoutSize.width ?? CHILD_WIDTH) + paddingX * 2),
      height: Math.max(190, (layoutSize.height ?? CHILD_HEIGHT) + paddingTop + 24),
    })
  }

  const rootIds = Object.entries(definition.nodes)
    .filter(([, node]) => !node.parent_id)
    .map(([id]) => id)
  const rootSet = new Set(rootIds)
  const parentEdges = definition.edges.filter(
    (edge) => rootSet.has(edge.source) && rootSet.has(edge.target) && !edge.hidden,
  )
  const rootLayout = await elk.layout({
    id: 'bugfix-root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': 'DOWN',
      'elk.spacing.nodeNode': '52',
      'elk.layered.spacing.nodeNodeBetweenLayers': '66',
      'elk.edgeRouting': 'ORTHOGONAL',
      'elk.layered.considerModelOrder.strategy': 'NODES_AND_EDGES',
    },
    children: rootIds.map((id) => ({
      id,
      width: groupSizes.get(id)?.width ?? ROOT_WIDTH,
      height: groupSizes.get(id)?.height ?? ROOT_HEIGHT,
    })),
    edges: parentEdges.map((edge) => ({
      id: edge.id,
      sources: [edge.source],
      targets: [edge.target],
    })),
  })
  const rootPositions = new Map(
    (rootLayout.children ?? []).map((node) => [node.id, { x: node.x ?? 0, y: node.y ?? 0 }]),
  )

  const nodes: Node<CanvasNodeData>[] = []
  for (const [id, nodeDefinition] of Object.entries(definition.nodes)) {
    const execution = latestByNode.get(id)
    const children = nodeDefinition.children ?? []
    const status = children.length
      ? aggregateStatus(id, children, latestByNode)
      : execution?.status ?? 'pending'
    const size = groupSizes.get(id)
    nodes.push({
      id,
      type: children.length ? 'workflowGroup' : 'workflowNode',
      ...(nodeDefinition.parent_id
        ? { parentNode: nodeDefinition.parent_id, extent: 'parent' as const }
        : {}),
      position: nodeDefinition.parent_id
        ? (childPositions.get(id) ?? { x: 24, y: 72 })
        : (rootPositions.get(id) ?? { x: 0, y: 0 }),
      ...(size ? { style: { width: `${size.width}px`, height: `${size.height}px` } } : {}),
      zIndex: children.length ? 0 : 2,
      data: {
        definitionId: id,
        label: nodeDefinition.label,
        role: nodeDefinition.role,
        kind: nodeDefinition.kind,
        description: nodeDefinition.description,
        status,
        ...(execution ? { latestExecution: execution } : {}),
        childCount: children.length,
      },
    })
  }

  const edges: Edge[] = definition.edges
    .filter((edge) => !edge.hidden)
    .map((edge) => {
      const stroke =
        edge.kind === 'failure' ? '#c43f4f' : edge.kind === 'loop' ? '#b76413' : '#91a0b2'
      return {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        ...(edge.label ? { label: edge.label } : {}),
        type: 'smoothstep',
        animated: isActiveEdge(edge.source, edge.target, latestByNode),
        style: {
          stroke,
          strokeWidth: 1.5,
          ...(edge.kind === 'loop' ? { strokeDasharray: '6 5' } : {}),
        },
        labelStyle: {
          fill: edge.kind === 'failure' ? '#c43f4f' : '#65758a',
          fontSize: 10,
          fontWeight: 650,
        },
        labelBgStyle: { fill: 'var(--bg-surface)', fillOpacity: 0.94 },
        markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16 },
      } satisfies Edge
    })

  return { nodes, edges }
}

function latestExecutions(executions: NodeExecution[]): Map<string, NodeExecution> {
  const output = new Map<string, NodeExecution>()
  for (const execution of executions) {
    output.set(execution.nodeId, execution)
  }
  return output
}

function aggregateStatus(
  parentId: string,
  children: string[],
  executions: Map<string, NodeExecution>,
): string {
  const statuses = [
    executions.get(parentId)?.status,
    ...children.map((child) => executions.get(child)?.status),
  ].filter(Boolean)
  if (statuses.includes('error')) return 'error'
  if (statuses.includes('interrupted')) return 'interrupted'
  if (statuses.includes('running')) return 'running'
  if (statuses.includes('completed')) return 'completed'
  return 'pending'
}

function isActiveEdge(
  source: string,
  target: string,
  executions: Map<string, NodeExecution>,
): boolean {
  return executions.get(source)?.status === 'completed' && executions.get(target)?.status === 'running'
}
