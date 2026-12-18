import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, MotionConfig, motion } from 'motion/react'
import { Menu } from 'lucide-react'
import { Toaster, toast } from 'sonner'
import type { User } from 'oidc-client-ts'
import { ApiError, api, type Conversation, type Facts, type ForgetItem, type MemoryState, type Message } from './api'
import { finishSignInIfNeeded, signOut, userManager } from './auth'
import { ChatView, type Turn } from './ChatView'
import { Landing, Wordmark } from './Landing'
import { MemoryView } from './MemoryView'
import { Sidebar } from './Sidebar'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checking, setChecking] = useState(true)
  const [signInError, setSignInError] = useState('')

  useEffect(() => {
    // Phase 7 kept chats in the browser; they live on the server now.
    Object.keys(localStorage).filter((k) => k.startsWith('wildcatpath:history:')).forEach((k) => localStorage.removeItem(k))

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

  return (
    // reducedMotion="user": people who turn animations off in their OS get none here
    <MotionConfig reducedMotion="user">
      <Toaster position="bottom-center" toastOptions={{ className: 'toast' }} />
      {checking ? (
        <div className="boot" aria-busy="true" />
      ) : user ? (
        <Shell
          user={user}
          onExpired={() => {
            setSignInError('Your sign-in expired. Sign in again to keep asking.')
            userManager.removeUser()
          }}
        />
      ) : (
        <Landing error={signInError} />
      )}
    </MotionConfig>
  )
}

/** Saved messages (question, answer, question, answer...) as turns. */
function toTurns(messages: Message[]): Turn[] {
  const turns: Turn[] = []
  for (const m of messages) {
    if (m.role === 'student') turns.push({ key: m.created_at + turns.length, question: m.text, sources: [] })
    else if (turns.length) Object.assign(turns[turns.length - 1], { answer: m.text, sources: m.sources })
  }
  return turns
}

function Shell({ user, onExpired }: { user: User; onExpired: () => void }) {
  const token = user.access_token
  const [view, setView] = useState<'chat' | 'memory'>('chat')
  const [conversations, setConversations] = useState<Conversation[] | null>(null)
  const [activeId, setActiveId] = useState<string | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [loadingChat, setLoadingChat] = useState(false)
  const [chatError, setChatError] = useState('')
  const [draft, setDraft] = useState('')
  const [memory, setMemory] = useState<MemoryState | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const screen = useRef(0) // bumps on every chat switch, so late replies don't land in the wrong chat

  const fail = useCallback((e: unknown) => {
    const err = e instanceof ApiError ? e : new ApiError('Something went wrong. Try again.', 0)
    if (err.status === 401) onExpired()
    else toast.error(err.message)
    throw err
  }, [onExpired])

  const listLoaded = useRef(false)
  useEffect(() => {
    // Load once: the token renews every hour, but the list doesn't need reloading for that.
    if (listLoaded.current) return
    listLoaded.current = true
    api.conversations(token).then(setConversations).catch((e) => {
      setConversations([])
      fail(e)
    }).catch(() => {})
  }, [token, fail])

  function goTo(next: 'chat' | 'memory') {
    setView(next)
    setDrawerOpen(false)
  }

  function newChat() {
    screen.current++
    setActiveId(null)
    setTurns([])
    setChatError('')
    setLoadingChat(false)
    goTo('chat')
  }

  async function openChat(id: string) {
    goTo('chat')
    if (id === activeId) return
    const mine = ++screen.current
    setActiveId(id)
    setTurns([])
    setChatError('')
    setLoadingChat(true)
    try {
      const { messages } = await api.conversation(token, id)
      if (screen.current === mine) setTurns(toTurns(messages))
    } catch (e) {
      if (screen.current !== mine) return
      if (e instanceof ApiError && e.status === 404) {
        toast.error('That chat is gone. It may have expired.')
        setConversations((list) => list?.filter((c) => c.id !== id) ?? list)
        newChat()
      } else fail(e)
    } finally {
      if (screen.current === mine) setLoadingChat(false)
    }
  }

  async function ask(question: string) {
    const mine = screen.current
    const key = `t${Date.now()}`
    setChatError('')
    setDraft('')
    setTurns((t) => [...t, { key, question, sources: [], pending: true }])
    try {
      const reply = await api.ask(token, question, activeId)
      // The chat list: move this chat to the top (or add it, if new)
      const now = new Date().toISOString()
      setConversations((list) => {
        const rest = (list ?? []).filter((c) => c.id !== reply.conversation_id)
        const old = list?.find((c) => c.id === reply.conversation_id)
        return reply.saved
          ? [{ id: reply.conversation_id, title: old?.title ?? question, created_at: old?.created_at ?? now, updated_at: now }, ...rest]
          : list
      })
      if (Object.keys(reply.remembered).length) setMemory(null) // reload the memory page next time
      if (!reply.saved) toast.warning('This answer wasn’t saved to your chats.')
      if (screen.current !== mine) return
      if (reply.saved) setActiveId(reply.conversation_id)
      setTurns((t) => t.map((turn) => turn.key === key
        ? { ...turn, pending: false, answer: reply.answer, sources: reply.sources, remembered: reply.remembered as Facts }
        : turn))
    } catch (e) {
      if (screen.current !== mine) return
      setTurns((t) => t.filter((turn) => turn.key !== key))
      setDraft(question) // give the question back so it isn't lost
      const err = e instanceof ApiError ? e : new ApiError('Something went wrong. Try again.', 0)
      if (err.status === 401) return onExpired()
      setChatError(err.message)
    }
  }

  async function deleteChat(id: string) {
    await api.deleteConversation(token, id).catch(fail)
    setConversations((list) => list?.filter((c) => c.id !== id) ?? list)
    if (id === activeId) newChat()
    toast('Chat deleted')
  }

  // ---- memory page ----

  function openMemory() {
    goTo('memory')
    if (!memory) api.memory(token).then(setMemory).catch(fail).catch(() => {})
  }

  async function editMemory(change: { enabled?: boolean; set?: Facts; forget?: ForgetItem[] }) {
    const next = await api.editMemory(token, change).catch(fail)
    setMemory(next)
    return next
  }

  async function deleteMemory() {
    await api.deleteMemory(token).catch(fail)
    setMemory((m) => (m ? { ...m, memory: {} } : m))
    toast('WildcatPath forgot everything it knew about you')
  }

  async function deleteAllChats() {
    await api.deleteAllConversations(token).catch(fail)
    setConversations([])
    newChat()
    goTo('memory')
    toast('All chats deleted')
  }

  async function deleteEverything() {
    await api.deleteEverything(token).catch(fail)
    setConversations([])
    setMemory((m) => (m ? { ...m, memory: {}, enabled: true } : m))
    newChat()
    toast('All your data was deleted')
  }

  const name = (user.profile.given_name || user.profile.name || user.profile.email || '') as string
  const title = view === 'memory' ? 'What WildcatPath remembers'
    : conversations?.find((c) => c.id === activeId)?.title ?? 'New chat'

  return (
    <div className="chat">
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        view={view}
        name={name}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        onNewChat={newChat}
        onOpenChat={openChat}
        onDeleteChat={deleteChat}
        onOpenMemory={openMemory}
        onSignOut={() => signOut()}
      />
      <AnimatePresence>
        {drawerOpen && (
          <motion.div
            className="scrim"
            onClick={() => setDrawerOpen(false)}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          />
        )}
      </AnimatePresence>

      <main className="main">
        <header className="main-top">
          <button className="icon-button menu" onClick={() => setDrawerOpen(true)} aria-label="Open menu">
            <Menu size={20} />
          </button>
          <Wordmark />
          <span className="visually-hidden">{title}</span>
        </header>

        <AnimatePresence mode="wait" initial={false}>
          {view === 'chat' ? (
            <motion.div
              key="chat"
              className="view"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.15 }}
            >
              <ChatView
                turns={turns}
                loading={loadingChat}
                error={chatError}
                draft={draft}
                setDraft={setDraft}
                onAsk={ask}
                onOpenMemory={openMemory}
              />
            </motion.div>
          ) : (
            <motion.div
              key="memory"
              className="view scroll"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.15 }}
            >
              <MemoryView
                state={memory}
                onEdit={editMemory}
                onDeleteMemory={deleteMemory}
                onDeleteAllChats={deleteAllChats}
                onDeleteEverything={deleteEverything}
              />
            </motion.div>
          )}
        </AnimatePresence>
      </main>
    </div>
  )
}
