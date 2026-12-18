// "Are you sure?" for anything that deletes. Radix handles focus, Escape and
// screen readers; the open/close animation is CSS on its data-state attribute.
import { useState, type ReactNode } from 'react'
import * as AlertDialog from '@radix-ui/react-alert-dialog'

type Props = {
  trigger: ReactNode // the button that opens the dialog
  title: string
  description: ReactNode
  confirmLabel: string // says exactly what happens: "Delete chat"
  onConfirm: () => Promise<unknown>
}

export function Confirm({ trigger, title, description, confirmLabel, onConfirm }: Props) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)

  async function confirm(e: React.MouseEvent) {
    e.preventDefault() // keep the dialog open until the request finishes
    setBusy(true)
    try {
      await onConfirm()
      setOpen(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AlertDialog.Root open={open} onOpenChange={(next) => !busy && setOpen(next)}>
      <AlertDialog.Trigger asChild>{trigger}</AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="dialog-overlay" />
        <AlertDialog.Content className="dialog">
          <AlertDialog.Title className="dialog-title">{title}</AlertDialog.Title>
          <AlertDialog.Description className="dialog-text">{description}</AlertDialog.Description>
          <div className="dialog-actions">
            <AlertDialog.Cancel asChild>
              <button className="quiet" disabled={busy}>Cancel</button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <button className="danger" onClick={confirm} disabled={busy}>
                {busy ? 'Working…' : confirmLabel}
              </button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
