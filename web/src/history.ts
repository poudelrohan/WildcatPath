// Chat history, kept only in this browser (ADR 0004: the server stores no question text).
// One list per signed-in person, newest first, at most MAX_ENTRIES.
import type { Source } from './api'

export type Entry = {
  id: string
  question: string
  answer: string
  sources: Source[]
  askedAt: string // ISO time
}

const MAX_ENTRIES = 50

const keyFor = (userId: string) => `wildcatpath:history:${userId}`

export function loadHistory(userId: string): Entry[] {
  try {
    const saved = JSON.parse(localStorage.getItem(keyFor(userId)) || '[]')
    return Array.isArray(saved) ? saved : []
  } catch {
    return []
  }
}

export function saveHistory(userId: string, entries: Entry[]): Entry[] {
  const kept = entries.slice(0, MAX_ENTRIES)
  localStorage.setItem(keyFor(userId), JSON.stringify(kept))
  return kept
}

export function clearHistory(userId: string): void {
  localStorage.removeItem(keyFor(userId))
}
