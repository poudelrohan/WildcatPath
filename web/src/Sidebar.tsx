import { AnimatePresence, motion } from 'motion/react'
import { BookUser, LogOut, Plus, Trash2, X } from 'lucide-react'
import type { Conversation } from './api'
import { Confirm } from './Confirm'
import { Wordmark } from './Landing'

type Props = {
  conversations: Conversation[] | null // null while loading
  activeId: string | null
  view: 'chat' | 'memory'
  name: string
  open: boolean // the drawer, on small screens
  onClose: () => void
  onNewChat: () => void
  onOpenChat: (id: string) => void
  onDeleteChat: (id: string) => Promise<void>
  onOpenMemory: () => void
  onSignOut: () => void
}

export function Sidebar(props: Props) {
  const { conversations, activeId, view } = props
  return (
    <aside className={`side ${props.open ? 'open' : ''}`} aria-label="Your chats">
      <div className="side-top">
        <Wordmark />
        <button className="icon-button side-close" onClick={props.onClose} aria-label="Close menu">
          <X size={18} />
        </button>
      </div>

      <button className="new-chat" onClick={props.onNewChat}>
        <Plus size={16} aria-hidden="true" /> New chat
      </button>

      <h2 className="side-heading">Chats</h2>
      {conversations === null ? (
        <ul className="side-list" aria-busy="true">
          {[0, 1, 2].map((i) => <li key={i} className="skeleton-row" />)}
        </ul>
      ) : conversations.length === 0 ? (
        <p className="side-empty">Your chats are saved here.</p>
      ) : (
        <ul className="side-list">
          <AnimatePresence initial={false}>
            {conversations.map((c) => (
              <motion.li
                key={c.id}
                layout="position"
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, height: 0, transition: { duration: 0.18 } }}
                transition={{ duration: 0.22, ease: 'easeOut' }}
                className={`chat-row ${view === 'chat' && c.id === activeId ? 'active' : ''}`}
              >
                <button
                  className="chat-open"
                  onClick={() => props.onOpenChat(c.id)}
                  aria-current={view === 'chat' && c.id === activeId ? 'page' : undefined}
                >
                  {c.title}
                </button>
                <Confirm
                  trigger={
                    <button className="icon-button chat-delete" aria-label={`Delete chat: ${c.title}`}>
                      <Trash2 size={15} />
                    </button>
                  }
                  title="Delete this chat?"
                  description={<>“{c.title}” will be deleted for good. What WildcatPath remembers about you stays.</>}
                  confirmLabel="Delete chat"
                  onConfirm={() => props.onDeleteChat(c.id)}
                />
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}

      <div className="side-bottom">
        <button
          className={`side-link ${view === 'memory' ? 'active' : ''}`}
          onClick={props.onOpenMemory}
          aria-current={view === 'memory' ? 'page' : undefined}
        >
          <BookUser size={16} aria-hidden="true" /> What WildcatPath remembers
        </button>
        <div className="side-user">
          <span>{props.name ? `Signed in as ${props.name}` : 'Signed in'}</span>
          <button className="icon-button" onClick={props.onSignOut} aria-label="Sign out" title="Sign out">
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </aside>
  )
}
