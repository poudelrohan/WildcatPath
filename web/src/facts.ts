// Facts and memory in plain words, for the "Remembered" note and the memory page.
import type { Facts } from './api'

export const STATUS_LABELS: Record<string, string> = {
  done: 'Done',
  in_progress: 'Taking now',
  planned: 'Planned',
}

/** "Computer Science major", "junior", "CS 340 (taking now)"... for a chat answer's note. */
export function describeFacts(facts: Facts): string[] {
  const out: string[] = []
  const gone = (name: string) => out.push(`no ${name}`)
  if (facts.major) out.push(`${facts.major} major`)
  else if (facts.major === null) gone('major')
  if (facts.minor) out.push(`${facts.minor} minor`)
  else if (facts.minor === null) gone('minor')
  if (facts.classification) out.push(facts.classification)
  if (facts.catalog_year) out.push(`${facts.catalog_year} catalog`)
  if (typeof facts.gpa === 'number') out.push(`GPA ${facts.gpa}`)
  for (const c of facts.courses ?? []) {
    const status = c.status ? STATUS_LABELS[c.status]?.toLowerCase() : ''
    const detail = [status, c.grade && `grade ${c.grade}`].filter(Boolean).join(', ')
    out.push(detail ? `${c.code} (${detail})` : c.code)
  }
  for (const note of facts.notes ?? []) out.push(note)
  return out
}

export function hasFacts(facts: Facts | undefined): boolean {
  return !!facts && Object.keys(facts).length > 0
}

/** "Dec 18" this year, "Dec 18, 2025" otherwise. */
export function shortDate(iso: string): string {
  const date = new Date(iso)
  const sameYear = date.getFullYear() === new Date().getFullYear()
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', ...(sameYear ? {} : { year: 'numeric' }) })
}
