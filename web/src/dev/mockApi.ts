// Dev only: a fake API and sign-in, so the screens can be checked without AWS or a
// real Google sign-in. Never in production builds (main.tsx only imports it when
// import.meta.env.DEV). Turn on in the browser console, then reload:
//
//   sessionStorage.setItem('wildcatpath:mock', '1')
//
// Turn off: sessionStorage.removeItem('wildcatpath:mock'), or close the tab.
import { config } from '../config'

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))
const now = () => new Date().toISOString()
const day = (n: number) => new Date(Date.now() - n * 86400000).toISOString()

type Msg = { role: string; text: string; sources: unknown[]; created_at: string }
const chats: Record<string, { title: string; created_at: string; updated_at: string; messages: Msg[] }> = {
  '20261216T101500-aaaa1111': {
    title: 'How much is tuition?', created_at: day(2), updated_at: day(2),
    messages: [
      { role: 'student', text: 'How much is tuition?', sources: [], created_at: day(2) },
      {
        role: 'wildcatpath', created_at: day(2),
        text: 'Undergraduate tuition for 2026–27 is $7,268.00 per semester [1].\n\n* **On-campus total:** $13,802.00 per semester [1].\n* **Commuter total:** $8,107.00 per semester [1].',
        sources: [{ number: 1, url: 'https://www.cookman.edu/osas/tuition.html' }],
      },
    ],
  },
  '20261217T090000-bbbb2222': {
    title: 'When does add/drop end for spring 2027?', created_at: day(1), updated_at: day(1),
    messages: [
      { role: 'student', text: 'When does add/drop end for spring 2027?', sources: [], created_at: day(1) },
      {
        role: 'wildcatpath', created_at: day(1), text: 'Add/drop for Spring 2027 ends on January 13, 2027 [1].',
        sources: [{ number: 1, url: 'https://www.cookman.edu/registrar/_files/Official%202026-2027%20Academic%20Calendar_BCU.pdf' }],
      },
    ],
  },
}
let memory: Record<string, unknown> = {
  major: { value: 'Computer Science', said_at: day(1) },
  classification: { value: 'junior', said_at: day(1) },
  courses: {
    'CS 340': { name: 'Operating Systems', status: 'in_progress', said_at: day(1) },
    'MAT 231': { name: 'Calculus I', status: 'done', grade: 'B+', said_at: day(1) },
  },
  notes: [{ text: 'works part-time', said_at: day(1) }],
}
let enabled = true

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

async function handle(method: string, path: string, body: Record<string, unknown>): Promise<Response> {
  await wait(method === 'POST' ? 1400 : 300)
  if (method === 'POST' && path === '/chat') {
    const id = (body.conversation_id as string) || `${now().replace(/\D/g, '').slice(0, 8)}T${now().replace(/\D/g, '').slice(8, 14)}-${Math.random().toString(16).slice(2, 10)}`
    const question = String(body.question)
    const remembered = /i'?m a|i am/i.test(question) ? { classification: 'sophomore', major: 'Biology' } : {}
    const answer = 'Registration for Spring 2027 opens in November [1]. Meet with your advisor first; Biology majors also need lab sections [2].'
    const sources = [
      { number: 1, url: 'https://www.cookman.edu/registrar/calendars.html' },
      { number: 2, url: 'https://www.cookman.edu/academics/biology.html' },
    ]
    chats[id] ??= { title: question.slice(0, 80), created_at: now(), updated_at: now(), messages: [] }
    chats[id].updated_at = now()
    chats[id].messages.push({ role: 'student', text: question, sources: [], created_at: now() },
      { role: 'wildcatpath', text: answer, sources, created_at: now() })
    return json(200, { answer, sources, conversation_id: id, remembered, saved: true })
  }
  if (method === 'GET' && path === '/conversations') {
    return json(200, { conversations: Object.entries(chats).map(([id, c]) => ({ id, title: c.title, created_at: c.created_at, updated_at: c.updated_at })) })
  }
  const one = path.match(/^\/conversations\/(.+)$/)
  if (one && method === 'GET') {
    const c = chats[decodeURIComponent(one[1])]
    return c ? json(200, { conversation: { id: one[1], ...c }, messages: c.messages }) : json(404, { error: 'No such chat.' })
  }
  if (one && method === 'DELETE') {
    delete chats[decodeURIComponent(one[1])]
    return json(200, { deleted: 'chat' })
  }
  if (method === 'DELETE' && path === '/conversations') {
    for (const k of Object.keys(chats)) delete chats[k]
    return json(200, { deleted: 'all chats' })
  }
  if (method === 'GET' && path === '/memory') return json(200, { memory, enabled })
  if (method === 'PATCH' && path === '/memory') {
    if (typeof body.enabled === 'boolean') enabled = body.enabled
    for (const item of (body.forget as Record<string, string>[]) ?? []) {
      if (item.field) delete memory[item.field]
      if (item.course) delete (memory.courses as Record<string, unknown>)[item.course]
      if (item.note) memory.notes = (memory.notes as { text: string }[]).filter((n) => n.text !== item.note)
    }
    for (const [k, v] of Object.entries((body.set as Record<string, unknown>) ?? {})) {
      if (k === 'gpa' && (typeof v !== 'number' || v < 0 || v > 4)) continue
      if (k === 'courses') for (const c of v as { code: string }[]) (memory.courses as Record<string, unknown>)[c.code] = { ...c, said_at: now() }
      else if (k === 'notes') memory.notes = [...(memory.notes as unknown[]), ...(v as string[]).map((text) => ({ text, said_at: now() }))]
      else memory[k] = { value: v, said_at: now() }
    }
    return json(200, { memory, enabled })
  }
  if (method === 'DELETE' && path === '/memory') {
    memory = {}
    return json(200, { deleted: 'memory' })
  }
  if (method === 'DELETE' && path === '/me') {
    memory = {}
    for (const k of Object.keys(chats)) delete chats[k]
    return json(200, { deleted: 'everything' })
  }
  return json(404, { error: 'Not found.' })
}

export function installMockApi() {
  const key = `oidc.user:https://cognito-idp.${config.region}.amazonaws.com/${config.userPoolId}:${config.clientId}`
  sessionStorage.setItem(key, JSON.stringify({
    access_token: 'mock', token_type: 'Bearer', id_token: 'mock', scope: 'openid',
    profile: { sub: 'mock-user', given_name: 'Preview' }, expires_at: Math.floor(Date.now() / 1000) + 3600,
  }))
  const realFetch = window.fetch.bind(window)
  window.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    if (!url.startsWith(config.apiUrl)) return realFetch(input, init)
    const body = init?.body ? JSON.parse(String(init.body)) : {}
    return handle(init?.method ?? 'GET', url.slice(config.apiUrl.length), body)
  }
  console.info('WildcatPath: using the fake API (src/dev/mockApi.ts)')
}
