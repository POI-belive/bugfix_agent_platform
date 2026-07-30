import { Client, type Run, type Thread } from '@langchain/langgraph-sdk'

import type { BugfixState, CreateBugfixRunInput } from '../../entities/run/types'

export const langGraphClient = new Client<BugfixState>({
  // SDK 内部使用 URL 构造器，浏览器环境必须传入绝对地址。
  apiUrl: new URL('/api', window.location.origin).toString(),
})

let assistantIdPromise: Promise<string> | null = null

export async function resolveBugfixAssistantId(): Promise<string> {
  if (!assistantIdPromise) {
    assistantIdPromise = langGraphClient.assistants
      .search({ graphId: 'bugfix', limit: 1 })
      .then((result) => result[0]?.assistant_id ?? 'bugfix')
      .catch(() => 'bugfix')
  }
  return assistantIdPromise
}

export async function createBugfixRun(
  input: CreateBugfixRunInput,
): Promise<{ thread: Thread<BugfixState>; run: Run }> {
  const assistantId = await resolveBugfixAssistantId()
  const displayTitle = input.bug_title?.trim() || '待推断的应用问题'
  const thread = await langGraphClient.threads.create({
    graphId: 'bugfix',
    metadata: {
      workflow_id: 'bugfix',
      bug_title: displayTitle,
      project_path: input.project_path,
    },
  })
  const run = await langGraphClient.runs.create(thread.thread_id, assistantId, {
    input: { ...input },
    metadata: {
      workflow_id: 'bugfix',
      bug_title: displayTitle,
      project_path: input.project_path,
    },
    onDisconnect: 'continue',
    streamMode: ['tasks', 'updates', 'custom'],
    streamSubgraphs: true,
    streamResumable: true,
  })
  return { thread, run }
}

export async function resumeBugfixRun(
  threadId: string,
  response: unknown,
): Promise<Run> {
  const assistantId = await resolveBugfixAssistantId()
  return langGraphClient.runs.create(threadId, assistantId, {
    command: { resume: response },
    onDisconnect: 'continue',
    streamMode: ['tasks', 'updates', 'custom'],
    streamSubgraphs: true,
    streamResumable: true,
  })
}
