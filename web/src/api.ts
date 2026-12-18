// The WildcatPath API (ADR 0004, 0005). Every call needs the signed-in user's token.
// Errors come back as ApiError with a message ready to show.
import { config } from './config'

export type Source = { number: number; url: string }

export type ChatReply = {
  answer: string
  sources: Source[]
  conversation_id: string
  remembered: Facts // what this question taught WildcatPath about you
  saved: boolean
}

export type Conversation = { id: string; title: string; created_at: string; updated_at: string }
export type Message = { role: 'student' | 'wildcatpath'; text: string; sources: Source[]; created_at: string }

// What the server returns from GET /memory (core/wildcatpath_core/memory.py)
type Said<T> = { value: T; said_at: string }
export type Course = { name?: string; status?: 'done' | 'in_progress' | 'planned'; grade?: string; said_at: string }
export type Memory = {
  major?: Said<string>
  minor?: Said<string>
  classification?: Said<string>
  catalog_year?: Said<string>
  gpa?: Said<number>
  courses?: Record<string, Course>
  notes?: { text: string; said_at: string }[]
}
export type MemoryState = { memory: Memory; enabled: boolean }

// Facts as the chat returns them and PATCH /memory "set" takes them
export type Facts = {
  major?: string | null
  minor?: string | null
  classification?: string | null
  catalog_year?: string | null
  gpa?: number | null
  courses?: { code: string; name?: string; status?: string; grade?: string }[]
  notes?: string[]
}
export type ForgetItem = { field: string } | { course: string } | { note: string }

export class ApiError extends Error {
  readonly status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: string, path: string, token: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(config.apiUrl + path, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError("Couldn't reach WildcatPath. Check your connection and try again.", 0)
  }

  const data = await response.json().catch(() => ({}))
  if (response.ok) return data as T
  if (response.status === 401) throw new ApiError('Your sign-in expired. Please sign in again.', 401)
  if (response.status === 429 && !data.error) {
    throw new ApiError('Too many requests at once. Wait a few seconds and try again.', 429)
  }
  throw new ApiError(data.error || 'Something went wrong. Try again in a minute.', response.status)
}

export const api = {
  ask: (token: string, question: string, conversationId: string | null) =>
    request<ChatReply>('POST', '/chat', token, {
      question,
      ...(conversationId ? { conversation_id: conversationId } : {}),
    }),

  conversations: (token: string) =>
    request<{ conversations: Conversation[] }>('GET', '/conversations', token).then((r) => r.conversations),
  conversation: (token: string, id: string) =>
    request<{ conversation: Conversation; messages: Message[] }>('GET', `/conversations/${encodeURIComponent(id)}`, token),
  deleteConversation: (token: string, id: string) =>
    request('DELETE', `/conversations/${encodeURIComponent(id)}`, token),
  deleteAllConversations: (token: string) => request('DELETE', '/conversations', token),

  memory: (token: string) => request<MemoryState>('GET', '/memory', token),
  editMemory: (token: string, change: { enabled?: boolean; set?: Facts; forget?: ForgetItem[] }) =>
    request<MemoryState>('PATCH', '/memory', token, change),
  deleteMemory: (token: string) => request('DELETE', '/memory', token),
  deleteEverything: (token: string) => request('DELETE', '/me', token),
}
