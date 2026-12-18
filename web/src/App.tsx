import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import type { User } from 'oidc-client-ts'
import { Answer } from './Answer'
import { askQuestion, ChatError } from './api'
import { finishSignInIfNeeded, signIn, signOut, userManager } from './auth'
import { clearHistory, loadHistory, saveHistory, type Entry } from './history'

const MAX_QUESTION_CHARS = 500 // same limit as the API (core/wildcatpath_core/chat.py)

const STARTERS = [
  'When is the last day to add a class this spring?',
  'How do I apply for financial aid?',
  'How much is tuition for a full-time undergraduate?',
  'How do I reach the IT help desk?',
]

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checking, setChecking] = useState(true)
  const [signInError, setSignInError] = useState('')

  useEffect(() => {
    finishSignInIfNeeded()
      .then((u) => setUser(u && !u.expired ? u : null))
      .catch((e: Error) => setSignInError(`Sign-in didn’t finish (${e.message}). Try again.`))
      .finally(() => setChecking(false))
    const onLoaded = (u: User) => setUser(u)
    const onGone = () => setUser(null)
    userManager.events.addUserLoaded(onLoaded)
    userManager.events.addUserUnloaded(onGone)
    userManager.events.addSilentRenewError(onGone)
    return () => {
      userManager.events.removeUserLoaded(onLoaded)
      userManager.events.removeUserUnloaded(onGone)
      userManager.events.removeSilentRenewError(onGone)
    }
  }, [])

  if (checking) return <div className="boot" aria-busy="true" />
  if (!user) return <Landing error={signInError} />
  return (
    <Chat
      user={user}
      onExpired={() => {
        setSignInError('Your sign-in expired. Sign in again to keep asking.')
        userManager.removeUser()
      }}
    />
  )
}

function Wordmark() {
  return (
    <span className="wordmark">
      <span className="wordmark-blaze" aria-hidden="true" />
      WildcatPath
    </span>
  )
}

function Landing({ error }: { error: string }) {
  const [busy, setBusy] = useState(false)
  return (
    <main className="landing">
      <header className="landing-top">
        <Wordmark />
      </header>
      <section className="landing-body">
        <h1>Questions about B-CU, answered from the university’s own pages.</h1>
        <p className="lede">
          Ask about deadlines, tuition, financial aid and campus services. Every answer links to the
          cookman.edu page it came from, so you can check it.
        </p>
        <div className="example" aria-hidden="true">
          <p className="example-q">When does add/drop end for Spring 2027?</p>
          <p className="example-a">
            Add/drop for Spring 2027 ends on January 13<span className="marker">1</span>.
          </p>
          <p className="example-src">
            <span className="marker">1</span> Official 2026–2027 Academic Calendar (PDF), cookman.edu
          </p>
        </div>
        <button className="primary" disabled={busy} onClick={() => { setBusy(true); signIn() }}>
          {busy ? 'Opening Google…' : 'Sign in with Google'}
        </button>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="fine">
          Any Google account works. You can ask 30 questions a day. Your questions stay in this
          browser; the server keeps only a daily count.
        </p>
      </section>
      <footer className="disclaimer">
        WildcatPath is a student project. It is not run by or affiliated with Bethune-Cookman
        University. Answers can be wrong or out of date: confirm anything important with the office
        the answer names.
      </footer>
    </main>
  )
}

function Chat({ user, onExpired }: { user: User; onExpired: () => void }) {
  const userId = user.profile.sub
  const [entries, setEntries] = useState<Entry[]>(() => loadHistory(userId))
  const [question, setQuestion] = useState('')
  const [pending, setPending] = useState('')
  const [error, setError] = useState('')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const thread = [...entries].reverse() // history is newest first; the thread reads top to bottom

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
  }, [entries.length, pending])

  async function ask(text: string) {
    const q = text.trim()
    if (!q || pending) return
    setError('')
    setPending(q)
    setQuestion('')
    try {
      const reply = await askQuestion(q, user.access_token)
      const entry: Entry = {
        id: crypto.randomUUID(),
        question: q,
        answer: reply.answer,
        sources: reply.sources,
        askedAt: new Date().toISOString(),
      }
      setEntries((prev) => saveHistory(userId, [entry, ...prev]))
    } catch (e) {
      const err = e instanceof ChatError ? e : new ChatError('Something went wrong. Try again.', 0)
      if (err.status === 401) return onExpired()
      setError(err.message)
      setQuestion(q) // give the question back so it isn't lost
    } finally {
      setPending('')
      inputRef.current?.focus()
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    ask(question)
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      ask(question)
    }
  }

  function jumpTo(id: string) {
    setDrawerOpen(false)
    document.getElementById(`q-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  function onClear() {
    if (!window.confirm('Delete your saved questions from this browser?')) return
    clearHistory(userId)
    setEntries([])
  }

  const name = (user.profile.given_name || user.profile.name || user.profile.email || '') as string

  return (
    <div className="chat">
      <aside className={`side ${drawerOpen ? 'open' : ''}`} aria-label="Your questions">
        <div className="side-top">
          <Wordmark />
          <button className="side-close ghost" onClick={() => setDrawerOpen(false)} aria-label="Close">
            ✕
          </button>
        </div>
        <h2 className="side-heading">Your questions</h2>
        {entries.length === 0 ? (
          <p className="side-empty">Questions you ask are saved here, in this browser only.</p>
        ) : (
          <ul className="side-list">
            {entries.map((e) => (
              <li key={e.id}>
                <button onClick={() => jumpTo(e.id)}>{e.question}</button>
              </li>
            ))}
          </ul>
        )}
        <div className="side-bottom">
          {entries.length > 0 && <button className="ghost" onClick={onClear}>Clear history</button>}
          <p className="side-user">Signed in{name ? ` as ${name}` : ''}</p>
          <button className="ghost" onClick={() => signOut()}>Sign out</button>
        </div>
      </aside>
      {drawerOpen && <div className="scrim" onClick={() => setDrawerOpen(false)} />}

      <main className="main">
        <header className="main-top">
          <button className="ghost menu" onClick={() => setDrawerOpen(true)} aria-label="Open your questions">
            ☰
          </button>
          <Wordmark />
        </header>

        <div className="thread" aria-live="polite">
          {thread.length === 0 && !pending && (
            <section className="empty">
              <h1>What do you want to know?</h1>
              <p>Answers come from cookman.edu pages, with links to each one. Try one of these:</p>
              <div className="starters">
                {STARTERS.map((s) => (
                  <button key={s} onClick={() => ask(s)}>{s}</button>
                ))}
              </div>
            </section>
          )}
          {thread.map((e) => (
            <article key={e.id} id={`q-${e.id}`} className="turn">
              <p className="question">{e.question}</p>
              <Answer text={e.answer} sources={e.sources} />
            </article>
          ))}
          {pending && (
            <article className="turn">
              <p className="question">{pending}</p>
              <p className="searching">Searching cookman.edu pages…</p>
            </article>
          )}
          <div ref={endRef} />
        </div>

        <form className="ask" onSubmit={onSubmit}>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="ask-row">
            <label htmlFor="question" className="visually-hidden">Your question</label>
            <textarea
              id="question"
              ref={inputRef}
              rows={1}
              value={question}
              maxLength={MAX_QUESTION_CHARS}
              placeholder="Ask a question about B-CU"
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={onKeyDown}
              disabled={!!pending}
            />
            <button className="primary" type="submit" disabled={!question.trim() || !!pending}>
              Ask
            </button>
          </div>
          <p className="fine">
            Not affiliated with Bethune-Cookman University. Check important details with the office
            named in the answer.
          </p>
        </form>
      </main>
    </div>
  )
}
