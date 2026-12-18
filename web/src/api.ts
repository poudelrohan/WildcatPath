// The chat API (POST /chat, Phase 6). Errors come back as friendly messages.
import { config } from './config'

export type Source = { number: number; url: string }
export type ChatReply = { answer: string; sources: Source[] }

export class ChatError extends Error {
  readonly status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export async function askQuestion(question: string, accessToken: string): Promise<ChatReply> {
  let response: Response
  try {
    response = await fetch(config.chatUrl, {
      method: 'POST',
      headers: { Authorization: `Bearer ${accessToken}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
  } catch {
    throw new ChatError("Couldn't reach WildcatPath. Check your connection and try again.", 0)
  }

  const body = await response.json().catch(() => ({}))
  if (response.ok) return body as ChatReply
  if (response.status === 401) throw new ChatError('Your sign-in expired. Please sign in again.', 401)
  if (response.status === 429 && !body.error) {
    throw new ChatError('Too many questions at once. Wait a few seconds and try again.', 429)
  }
  throw new ChatError(body.error || 'Something went wrong. Try again in a minute.', response.status)
}
