import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { ArrowUp, BookUser } from 'lucide-react'
import type { Facts, Source } from './api'
import { Answer } from './Answer'
import { describeFacts, hasFacts } from './facts'

const MAX_QUESTION_CHARS = 500 // same limit as the API (core/wildcatpath_core/chat.py)

const STARTERS = [
  'When is the last day to add a class this spring?',
  'How do I apply for financial aid?',
  'How much is tuition for a full-time undergraduate?',
  "I'm a sophomore in Biology. What should I know about registering?",
]

export type Turn = {
  key: string
  question: string
  answer?: string
  sources: Source[]
  remembered?: Facts // only on answers from this visit; the server doesn't keep it per message
  pending?: boolean
}

type Props = {
  turns: Turn[]
  loading: boolean // opening a saved chat
  error: string
  draft: string
  setDraft: (text: string) => void
  onAsk: (question: string) => void
  onOpenMemory: () => void
}

export function ChatView({ turns, loading, error, draft, setDraft, onAsk, onOpenMemory }: Props) {
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const pending = turns.some((t) => t.pending)
  const [focusKey, setFocusKey] = useState(0)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns.length, pending])

  useEffect(() => {
    if (!pending) inputRef.current?.focus()
  }, [pending, focusKey])

  function send(text: string) {
    const q = text.trim()
    if (!q || pending) return
    onAsk(q)
    setFocusKey((k) => k + 1)
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    send(draft)
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send(draft)
    }
  }

  return (
    <>
      <div className="thread" aria-live="polite" aria-busy={loading || pending}>
        {loading ? (
          <div className="thread-loading" aria-label="Opening chat">
            <div className="skeleton-line wide" />
            <div className="skeleton-line" />
            <div className="skeleton-line" />
          </div>
        ) : turns.length === 0 ? (
          <motion.section
            className="empty"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, ease: 'easeOut' }}
          >
            <h1>What do you want to know?</h1>
            <p>Answers come from cookman.edu pages, with links to each one. Try one of these:</p>
            <div className="starters">
              {STARTERS.map((s) => (
                <button key={s} onClick={() => send(s)}>{s}</button>
              ))}
            </div>
          </motion.section>
        ) : (
          turns.map((turn) => (
            <motion.article
              key={turn.key}
              className="turn"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25, ease: 'easeOut' }}
            >
              <p className="question">{turn.question}</p>
              <AnimatePresence mode="wait" initial={false}>
                {turn.pending ? (
                  <motion.div
                    key="thinking"
                    className="thinking"
                    exit={{ opacity: 0, transition: { duration: 0.12 } }}
                    aria-label="Searching cookman.edu pages"
                  >
                    <span className="thinking-label">Searching cookman.edu pages</span>
                    <span className="dots" aria-hidden="true"><i /><i /><i /></span>
                  </motion.div>
                ) : (
                  <motion.div
                    key="answer"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ duration: 0.3 }}
                  >
                    <Answer text={turn.answer ?? ''} sources={turn.sources} />
                    {hasFacts(turn.remembered) && (
                      <motion.p
                        className="remembered"
                        initial={{ opacity: 0, y: 4 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: 0.25, duration: 0.25 }}
                      >
                        <BookUser size={15} aria-hidden="true" />
                        <span>
                          Remembered: {describeFacts(turn.remembered!).join(', ')}.{' '}
                          <button className="link" onClick={onOpenMemory}>Review</button>
                        </span>
                      </motion.p>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.article>
          ))
        )}
        <div ref={endRef} />
      </div>

      <form className="ask" onSubmit={onSubmit}>
        <AnimatePresence>
          {error && (
            <motion.p
              className="error"
              role="alert"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
            >
              {error}
            </motion.p>
          )}
        </AnimatePresence>
        <div className="ask-row">
          <label htmlFor="question" className="visually-hidden">Your question</label>
          <textarea
            id="question"
            ref={inputRef}
            rows={1}
            value={draft}
            maxLength={MAX_QUESTION_CHARS}
            placeholder="Ask a question about B-CU"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKeyDown}
            disabled={pending || loading}
          />
          <motion.button
            className="send"
            type="submit"
            disabled={!draft.trim() || pending || loading}
            aria-label="Ask"
            whileTap={{ scale: 0.92 }}
          >
            <ArrowUp size={18} />
          </motion.button>
        </div>
        <p className="fine">
          Not affiliated with Bethune-Cookman University. Check important details with the office
          named in the answer.
        </p>
      </form>
    </>
  )
}
