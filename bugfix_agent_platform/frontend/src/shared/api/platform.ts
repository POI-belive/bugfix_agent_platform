import { z } from 'zod'

import type { WorkflowDefinition } from '../../entities/workflow/types'
import { PlatformApiError } from './errors'

const projectSchema = z.object({
  id: z.string(),
  label: z.string(),
  relative_path: z.string(),
  language: z.literal('python'),
  description: z.string(),
  default_test_command: z.array(z.string()),
})

const projectsSchema = z.object({ items: z.array(projectSchema) })

const healthSchema = z.object({
  status: z.enum(['healthy', 'degraded']),
  services: z.array(
    z.object({
      id: z.string(),
      label: z.string(),
      status: z.enum(['healthy', 'unhealthy', 'disabled']),
      latency_ms: z.number().nullable().optional(),
      message: z.string(),
    }),
  ),
})

const artifactSchema = z.object({
  items: z.array(
    z.object({
      id: z.string(),
      label: z.string(),
      content_type: z.string(),
      size_bytes: z.number(),
    }),
  ),
})

export type ProjectItem = z.infer<typeof projectSchema>
export type PlatformHealth = z.infer<typeof healthSchema>
export type ArtifactList = z.infer<typeof artifactSchema>

const PLATFORM_PREFIX = '/api/platform/api/v1'

async function requestJson<T>(path: string, schema?: z.ZodType<T>): Promise<T> {
  const response = await fetch(`${PLATFORM_PREFIX}${path}`, {
    headers: { Accept: 'application/json' },
  })
  const payload: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const message =
      payload && typeof payload === 'object' && 'detail' in payload
        ? String((payload as { detail: unknown }).detail)
        : `平台接口请求失败（HTTP ${response.status}）`
    throw new PlatformApiError(message, response.status, payload)
  }
  return schema ? schema.parse(payload) : (payload as T)
}

export const platformApi = {
  listProjects: () => requestJson('/projects', projectsSchema),
  getWorkflowDefinition: () =>
    requestJson<WorkflowDefinition>('/workflows/bugfix/ui-definition'),
  getHealth: () => requestJson('/health', healthSchema),
  listArtifacts: (businessRunId: string) =>
    requestJson(`/runs/${encodeURIComponent(businessRunId)}/artifacts`, artifactSchema),
  getDiff: (businessRunId: string) =>
    requestJson<{ patch: string; truncated: boolean; size_chars: number }>(
      `/runs/${encodeURIComponent(businessRunId)}/diff`,
    ),
  async readArtifact(businessRunId: string, artifactId: string): Promise<string> {
    const response = await fetch(
      `${PLATFORM_PREFIX}/runs/${encodeURIComponent(businessRunId)}/artifacts/${encodeURIComponent(artifactId)}`,
    )
    if (!response.ok) {
      throw new PlatformApiError(`读取产物失败（HTTP ${response.status}）`, response.status)
    }
    return response.text()
  },
}
