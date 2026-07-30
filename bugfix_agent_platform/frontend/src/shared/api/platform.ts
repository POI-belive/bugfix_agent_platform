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

const modelConfigSchema = z.object({
  provider: z.enum(['deepseek', 'openai', 'anthropic']),
  api_key_configured: z.boolean(),
  api_key_hint: z.string(),
  base_url: z.string(),
  model: z.string(),
  anthropic_version: z.string(),
  restart_required: z.boolean(),
  restart_command: z.string(),
})

const modelProvidersSchema = z.object({
  items: z.array(
    z.object({
      provider: z.enum(['deepseek', 'openai', 'anthropic']),
      label: z.string(),
      default_base_url: z.string(),
      default_model: z.string(),
    }),
  ),
})

export type ProjectItem = z.infer<typeof projectSchema>
export type PlatformHealth = z.infer<typeof healthSchema>
export type ArtifactList = z.infer<typeof artifactSchema>
export type ModelConfig = z.infer<typeof modelConfigSchema>
export type ModelProviderItem = z.infer<typeof modelProvidersSchema>['items'][number]

export interface ModelConfigUpdate {
  provider: ModelConfig['provider']
  api_key?: string
  base_url: string
  model: string
  anthropic_version: string
}

const PLATFORM_PREFIX = '/api/platform/api/v1'

async function requestJson<T>(
  path: string,
  schema?: z.ZodType<T>,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${PLATFORM_PREFIX}${path}`, {
    ...init,
    headers: { Accept: 'application/json', ...init?.headers },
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
  getModelConfig: () => requestJson('/model-config', modelConfigSchema),
  listModelProviders: () => requestJson('/model-providers', modelProvidersSchema),
  updateModelConfig: (payload: ModelConfigUpdate) =>
    requestJson('/model-config', modelConfigSchema, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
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
