import { describe, expect, it } from 'vitest'

import {
  flattenInterrupts,
  normalizeThreadState,
} from '../src/entities/run/projection'
import { resolveWorkflowNodeId, splitStreamEvent } from '../src/entities/workflow/runtime-node'

describe('工作流运行投影', () => {
  it('把子图运行节点映射为全局唯一 UI 节点', () => {
    expect(resolveWorkflowNodeId('fixer_agent', 'repair:abc')).toBe('repair/fixer_agent')
    expect(resolveWorkflowNodeId('quality_gate', 'validation:abc')).toBe(
      'validation/quality_gate',
    )
  })

  it('解析带子图命名空间的流事件', () => {
    expect(splitStreamEvent('tasks|repair:abc')).toEqual({
      mode: 'tasks',
      namespace: 'repair:abc',
    })
  })

  it('把 Thread 上按任务分组的 Interrupt 展平', () => {
    const interrupt = { value: { kind: 'patch_approval' } }
    expect(flattenInterrupts({ human_approval: [interrupt] })).toEqual([interrupt])
  })

  it('当 State 接口为空时从 Thread 恢复 values 与人工 Interrupt', () => {
    const interrupt = { value: { kind: 'patch_approval' } }
    const normalized = normalizeThreadState(
      {
        thread_id: 'thread-1',
        created_at: '2026-07-29T00:00:00Z',
        updated_at: '2026-07-29T00:00:00Z',
        state_updated_at: '2026-07-29T00:00:00Z',
        metadata: {},
        status: 'interrupted',
        values: { bug_title: '历史 Bug', iteration: 2 },
        interrupts: { approval: [interrupt] },
      },
      {
        values: {},
        next: [],
        checkpoint: {
          thread_id: 'thread-1',
          checkpoint_ns: '',
          checkpoint_id: null,
          checkpoint_map: null,
        },
        metadata: {},
        created_at: null,
        parent_checkpoint: null,
        tasks: [],
      },
    )

    expect(normalized.values.bug_title).toBe('历史 Bug')
    expect(normalized.next).toEqual(['human_approval'])
    expect(normalized.tasks[0]?.interrupts).toEqual([interrupt])
  })
})
