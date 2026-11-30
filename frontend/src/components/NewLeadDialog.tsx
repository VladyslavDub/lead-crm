import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { apiPost, errorMessage } from '../api/client'
import type { Lead } from '../api/types'
import { useMeta } from '../lib/MetaContext'
import { ErrorNote } from './ui'

interface Result {
  created: boolean
  lead: Lead
  filled_fields: string[]
}

export default function NewLeadDialog({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: () => void }) {
  const { sources } = useMeta()
  const dialog = useRef<HTMLDialogElement>(null)
  const [form, setForm] = useState({ name: '', email: '', phone: '', company: '', source: 'manual', notes: '' })
  const [error, setError] = useState<string | null>(null)
  const [duplicate, setDuplicate] = useState<Result | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (open) dialog.current?.showModal()
    else dialog.current?.close()
  }, [open])

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))

  function reset() {
    setForm({ name: '', email: '', phone: '', company: '', source: 'manual', notes: '' })
    setError(null)
    setDuplicate(null)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const result = await apiPost<Result>('/leads/', { ...form, channel: 'manual' })
      if (result.created) {
        reset()
        onCreated()
        onClose()
      } else {
        setDuplicate(result)
        onCreated()
      }
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialog}
      onClose={() => {
        reset()
        onClose()
      }}
      className="m-auto w-[min(560px,calc(100vw-32px))] rounded-2xl border border-line bg-sheet p-0 text-ink backdrop:bg-spruce/40"
    >
      <form onSubmit={submit} className="p-6">
        <h2 className="text-xl font-semibold">Add a lead</h2>
        <p className="mt-1 text-sm text-muted">
          If this email (or phone, when there is no email) is already in the CRM, no copy is made: the
          submission is added to the existing lead’s history.
        </p>
        <div className="mt-5 grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="label" htmlFor="nl-name">Name</label>
            <input id="nl-name" className="field" required value={form.name} onChange={set('name')} />
          </div>
          <div>
            <label className="label" htmlFor="nl-email">Email</label>
            <input id="nl-email" type="email" className="field" value={form.email} onChange={set('email')} />
          </div>
          <div>
            <label className="label" htmlFor="nl-phone">Phone</label>
            <input id="nl-phone" className="field" value={form.phone} onChange={set('phone')} />
          </div>
          <div>
            <label className="label" htmlFor="nl-company">Company</label>
            <input id="nl-company" className="field" value={form.company} onChange={set('company')} />
          </div>
          <div>
            <label className="label" htmlFor="nl-source">Source</label>
            <select id="nl-source" className="field" value={form.source} onChange={set('source')}>
              {sources.map((s) => (
                <option key={s.slug} value={s.slug}>{s.name}</option>
              ))}
            </select>
          </div>
          <div className="sm:col-span-2">
            <label className="label" htmlFor="nl-notes">What do they need?</label>
            <textarea id="nl-notes" rows={3} className="field" value={form.notes} onChange={set('notes')} />
          </div>
        </div>

        {error && <div className="mt-4"><ErrorNote>{error}</ErrorNote></div>}
        {duplicate && (
          <div className="mt-4 rounded-lg border border-marigold/50 bg-marigold-100 px-3 py-2.5 text-sm text-marigold-700">
            Already in the CRM as{' '}
            <Link to={`/leads/${duplicate.lead.id}`} className="font-semibold underline" onClick={onClose}>
              {duplicate.lead.name}
            </Link>
            . No duplicate was created; this submission was added to their history
            {duplicate.filled_fields.length > 0 && ` and empty fields were filled in (${duplicate.filled_fields.join(', ')})`}.
          </div>
        )}

        <div className="mt-6 flex justify-end gap-2">
          <button type="button" className="btn-quiet" onClick={onClose}>Cancel</button>
          <button className="btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Add lead'}</button>
        </div>
      </form>
    </dialog>
  )
}
