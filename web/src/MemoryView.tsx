import { useEffect, useRef, useState, type FormEvent } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import * as Switch from '@radix-ui/react-switch'
import { Check, Pencil, X } from 'lucide-react'
import { toast } from 'sonner'
import type { Facts, ForgetItem, Memory, MemoryState } from './api'
import { Confirm } from './Confirm'
import { STATUS_LABELS, shortDate } from './facts'

type Field = 'major' | 'minor' | 'classification' | 'catalog_year' | 'gpa'

const FIELDS: { name: Field; label: string; hint: string }[] = [
  { name: 'major', label: 'Major', hint: 'For example Computer Science' },
  { name: 'minor', label: 'Minor', hint: 'For example Mathematics' },
  { name: 'classification', label: 'Year', hint: '' },
  { name: 'catalog_year', label: 'Catalog year', hint: 'Like 2026-2027' },
  { name: 'gpa', label: 'GPA', hint: 'A number from 0 to 4' },
]
const YEARS = ['freshman', 'sophomore', 'junior', 'senior', 'graduate']

type Props = {
  state: MemoryState | null // null while loading
  onEdit: (change: { enabled?: boolean; set?: Facts; forget?: ForgetItem[] }) => Promise<MemoryState>
  onDeleteMemory: () => Promise<void>
  onDeleteAllChats: () => Promise<void>
  onDeleteEverything: () => Promise<void>
}

const row = {
  initial: { opacity: 0, y: 4 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, height: 0, marginTop: 0, marginBottom: 0, paddingTop: 0, paddingBottom: 0 },
  transition: { duration: 0.2, ease: 'easeOut' as const },
}

export function MemoryView({ state, onEdit, onDeleteMemory, onDeleteAllChats, onDeleteEverything }: Props) {
  if (!state) {
    return (
      <div className="page" aria-busy="true">
        <div className="skeleton-line wide" />
        <div className="skeleton-line" />
      </div>
    )
  }
  const { memory, enabled } = state
  const courses = Object.entries(memory.courses ?? {}).sort(([a], [b]) => a.localeCompare(b))
  const notes = memory.notes ?? []
  const empty = !FIELDS.some((f) => memory[f.name]) && courses.length === 0 && notes.length === 0

  // Forget right away, with Undo: smoother than "are you sure?" for one small fact.
  async function forget(item: ForgetItem, label: string, undo: Facts) {
    await onEdit({ forget: [item] })
    toast(`Forgot ${label}`, {
      duration: 8000, // long enough to reach Undo
      action: { label: 'Undo', onClick: () => void onEdit({ set: undo }) },
    })
  }

  return (
    <motion.div
      className="page"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: 'easeOut' }}
    >
      <h1>What WildcatPath remembers</h1>
      <p className="page-lede">
        Things you’ve told WildcatPath about yourself in chats. It uses them to fit answers to you,
        like your major’s requirements or your catalog year. It can misread a message, so fix or
        forget anything that’s wrong.
      </p>

      <div className="switch-row">
        <div>
          <label htmlFor="memory-switch" className="switch-label">Remember new things I tell you</label>
          <p className="fine">
            {enabled
              ? 'On: facts from your messages are saved and used in answers.'
              : 'Off: nothing new is saved, and answers don’t use what’s below.'}
          </p>
        </div>
        <Switch.Root
          id="memory-switch"
          className="switch"
          checked={enabled}
          onCheckedChange={(on) => {
            onEdit({ enabled: on }).then(() => toast(on ? 'Memory is on' : 'Memory is off'))
          }}
        >
          <Switch.Thumb className="switch-thumb" />
        </Switch.Root>
      </div>

      {empty && (
        <p className="memory-empty">
          Nothing yet. Tell WildcatPath about yourself in a chat, like “I’m a sophomore in Biology”
          or “I got a B in MAT 231”, and it shows up here.
        </p>
      )}

      <section className="memory-section" aria-labelledby="about-heading">
        <h2 id="about-heading">About you</h2>
        <dl className="facts">
          {FIELDS.map((f) => (
            <FieldRow
              key={f.name}
              field={f}
              memory={memory}
              onSave={async (value) => {
                // The server drops a value it can't use and keeps the old one, so "saved"
                // means the field changed: a new value or a newer said_at.
                const before = memory[f.name]
                const after = (await onEdit({ set: { [f.name]: value } })).memory[f.name]
                return !!after && (!before || after.said_at !== before.said_at || after.value !== before.value)
              }}
              onForget={() => {
                const said = memory[f.name]
                return forget({ field: f.name }, `your ${f.label.toLowerCase()}`, { [f.name]: said?.value } as Facts)
              }}
            />
          ))}
        </dl>
      </section>

      <section className="memory-section" aria-labelledby="courses-heading">
        <h2 id="courses-heading">Courses</h2>
        {courses.length === 0 ? (
          <p className="fine">None yet. Mention them in a chat, like “I’m taking CS 340 this semester.”</p>
        ) : (
          <ul className="fact-list">
            <AnimatePresence initial={false}>
              {courses.map(([code, c]) => (
                <motion.li key={code} {...row} className="fact-item">
                  <div className="fact-main">
                    <span className="course-code">{code}</span>
                    {c.name && <span className="course-name">{c.name}</span>}
                  </div>
                  <div className="fact-meta">
                    {c.status && <span className={`tag tag-${c.status}`}>{STATUS_LABELS[c.status]}</span>}
                    {c.grade && <span className="grade">{c.grade}</span>}
                  </div>
                  <button
                    className="text-button"
                    onClick={() => forget({ course: code }, code, {
                      courses: [{ code, name: c.name, status: c.status, grade: c.grade }],
                    })}
                  >
                    Forget
                  </button>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        )}
      </section>

      <section className="memory-section" aria-labelledby="notes-heading">
        <h2 id="notes-heading">Notes</h2>
        {notes.length === 0 ? (
          <p className="fine">Anything else you mention about yourself, like “I work part-time.”</p>
        ) : (
          <ul className="fact-list">
            <AnimatePresence initial={false}>
              {notes.map((n) => (
                <motion.li key={n.text} {...row} className="fact-item">
                  <div className="fact-main">{n.text}</div>
                  <div className="fact-meta fine">{shortDate(n.said_at)}</div>
                  <button className="text-button" onClick={() => forget({ note: n.text }, 'that note', { notes: [n.text] })}>
                    Forget
                  </button>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        )}
      </section>

      <section className="memory-section danger-zone" aria-labelledby="delete-heading">
        <h2 id="delete-heading">Delete</h2>
        <DangerRow
          title="Forget everything above"
          text="Clears your memory. Your chats stay."
          confirmTitle="Forget everything WildcatPath remembers?"
          confirmText="Your major, year, courses and notes will be deleted. Your chats stay. This can’t be undone."
          label="Forget everything"
          onConfirm={onDeleteMemory}
        />
        <DangerRow
          title="Delete all chats"
          text="Deletes every saved chat. What WildcatPath remembers stays."
          confirmTitle="Delete all your chats?"
          confirmText="Every saved chat will be deleted. What WildcatPath remembers about you stays. This can’t be undone."
          label="Delete all chats"
          onConfirm={onDeleteAllChats}
        />
        <DangerRow
          title="Delete all my data"
          text="Deletes your memory and every chat."
          confirmTitle="Delete all your data?"
          confirmText="Your memory and every chat will be deleted. You can keep using WildcatPath; it starts fresh. This can’t be undone."
          label="Delete all my data"
          onConfirm={onDeleteEverything}
        />
      </section>
    </motion.div>
  )
}

function FieldRow({ field, memory, onSave, onForget }: {
  field: (typeof FIELDS)[number]
  memory: Memory
  onSave: (value: string | number) => Promise<boolean>
  onForget: () => Promise<void>
}) {
  const said = memory[field.name]
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const inputRef = useRef<HTMLInputElement & HTMLSelectElement>(null)

  useEffect(() => {
    if (editing) inputRef.current?.focus()
  }, [editing])

  function start() {
    setValue(said ? String(said.value) : field.name === 'classification' ? 'freshman' : '')
    setError('')
    setEditing(true)
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    const text = value.trim()
    if (!text) return setEditing(false)
    setBusy(true)
    const ok = await onSave(field.name === 'gpa' ? Number(text) : text).catch(() => false)
    setBusy(false)
    if (ok) setEditing(false)
    else setError(field.hint ? `That doesn’t look right. ${field.hint}.` : 'That doesn’t look right.')
  }

  return (
    <div className="fact-row">
      <dt>{field.label}</dt>
      <dd>
        {editing ? (
          <form className="fact-edit" onSubmit={save} onKeyDown={(e) => e.key === 'Escape' && setEditing(false)}>
            {field.name === 'classification' ? (
              <select ref={inputRef} value={value} onChange={(e) => setValue(e.target.value)} aria-label={field.label}>
                {YEARS.map((y) => <option key={y} value={y}>{y[0].toUpperCase() + y.slice(1)}</option>)}
              </select>
            ) : (
              <input
                ref={inputRef}
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder={field.hint}
                inputMode={field.name === 'gpa' ? 'decimal' : undefined}
                aria-label={field.label}
                aria-invalid={!!error}
                aria-describedby={error ? `${field.name}-error` : undefined}
              />
            )}
            <button className="icon-button" type="submit" disabled={busy} aria-label={`Save ${field.label}`}>
              <Check size={16} />
            </button>
            <button className="icon-button" type="button" onClick={() => setEditing(false)} aria-label="Cancel">
              <X size={16} />
            </button>
            {error && <p id={`${field.name}-error`} className="error field-error" role="alert">{error}</p>}
          </form>
        ) : (
          <>
            <span className={said ? 'fact-value' : 'fact-value unset'}>
              {said ? capitalize(String(said.value)) : 'Not set'}
            </span>
            <span className="fact-actions">
              <button className="icon-button" onClick={start} aria-label={`Edit ${field.label}`}>
                <Pencil size={14} />
              </button>
              {said && <button className="text-button" onClick={() => void onForget()}>Forget</button>}
            </span>
          </>
        )}
      </dd>
    </div>
  )
}

function DangerRow(props: {
  title: string
  text: string
  confirmTitle: string
  confirmText: string
  label: string
  onConfirm: () => Promise<void>
}) {
  return (
    <div className="danger-row">
      <div>
        <p className="danger-title">{props.title}</p>
        <p className="fine">{props.text}</p>
      </div>
      <Confirm
        trigger={<button className="outline-danger">{props.label}</button>}
        title={props.confirmTitle}
        description={props.confirmText}
        confirmLabel={props.label}
        onConfirm={props.onConfirm}
      />
    </div>
  )
}

function capitalize(text: string): string {
  return /^[a-z]/.test(text) ? text[0].toUpperCase() + text.slice(1) : text
}
