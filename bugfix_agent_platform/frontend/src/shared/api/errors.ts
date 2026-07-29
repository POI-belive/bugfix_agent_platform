export class PlatformApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(message: string, status = 0, detail?: unknown) {
    super(message)
    this.name = 'PlatformApiError'
    this.status = status
    this.detail = detail
  }
}

export function readableError(error: unknown): string {
  if (error instanceof Error) {
    return error.message
  }
  if (typeof error === 'string') {
    return error
  }
  try {
    return JSON.stringify(error)
  } catch {
    return '发生了无法识别的错误'
  }
}
