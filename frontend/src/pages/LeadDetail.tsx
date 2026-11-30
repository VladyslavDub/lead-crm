import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { apiDelete, apiPatch, apiPost, errorMessage } from '../api/client'
import type { Activity, Lead } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { BackIcon, BuildingIcon, MailIcon, PhoneIcon } from '../components/Icons'
import { Timeline } from '../components/Timeline'
import { Avatar, ErrorNote, NextContact, Spinner, stageColor } from '../components/ui'
import { formatDateTime, toLocalInput } from '../lib/format'
import { useMeta } from '../lib/MetaContext'
import { useApi } from '../lib/useApi'

export default function LeadDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const lead = useApi<Lead>(`/leads/${id}/`)
  const history = useApi<Activity[]>(`/leads/${id}/activities/`)
  const [error, setError] = useState<string | null>(null)

  if (lead.loading && !lead.data) return <Spinner />
  if (lead.error || !lead.data)
    return (
      <ErrorNote>
        This lead does not exist or was deleted. <Link to="/leads" className="underline">Back to all leads</Link>
      </ErrorNote>
    )
  const data = lead.data

  async function save(changes: Partial<Lead>) {
    setError(null)
    try {
      lead.setData(await apiPatch<Lead>(`/leads/${id}/`, changes))
      history.reload()
      return true
    } catch (e) {
      setError(errorMessage(e))
      return false
    }
  }

  async function remove() {
    if (!window.confirm(`Delete ${data.name} and their whole history? This cannot be undone.`)) return
    try {
      await apiDelete(`/leads/${id}/`)
      navigate('/leads')
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <div>
      <Link to="/leads" className="mb-5 inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <BackIcon width={16} height={16} /> All leads
      </Link>

      <header className="mb-6 flex flex-wrap items-start gap-4">
        <Avatar name={data.name} size="lg" />
        <div className="min-w-0 flex-1">
          <h1 className="text-3xl font-semibold md:text-4xl">{data.name}</h1>
          <p className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-muted">
            {data.company && <span className="inline-flex items-center gap-1.5"><BuildingIcon width={16} />{data.company}</span>}
            {data.email && <a href={`mailto:${data.email}`} className="inline-flex items-center gap-1.5 hover:text-ink"><MailIcon width={16} />{data.email}</a>}
            {data.phone && <a href={`tel:${data.phone}`} className="inline-flex items-center gap-1.5 hover:text-ink"><PhoneIcon width={16} />{data.phone}</a>}
          </p>
        </div>
      </header>

      <StageTrack lead={data} onMove={(stage) => save({ stage })} />
      {error && <div className="mt-4"><ErrorNote>{error}</ErrorNote></div>}

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="grid content-start gap-6">
          <NextStep lead={data} onSave={save} />
          <AddNote leadId={data.id} onAdded={history.reload} />
          <Details lead={data} onSave={save} />
          {user?.is_admin && (
            <button className="btn-danger justify-self-start" onClick={remove}>Delete lead</button>
          )}
        </div>

        <section className="panel px-5 py-5" aria-labelledby="history">
          <h2 id="history" className="mb-5 text-lg font-semibold">History</h2>
          {history.data ? <Timeline items={history.data} /> : <Spinner />}
        </section>
      </div>
    </div>
  )
}

/** The pipeline as a row of steps; click a step to move the lead there. */
function StageTrack({ lead, onMove }: { lead: Lead; onMove: (stage: string) => void }) {
  const { stages } = useMeta()
  const open = stages.filter((s) => !s.is_won && !s.is_lost)
  const closed = stages.filter((s) => s.is_won || s.is_lost)
  const currentIndex = open.findIndex((s) => s.slug === lead.stage)
  const isClosed = closed.some((s) => s.slug === lead.stage)

  return (
    <div className="flex flex-wrap items-stretch gap-2" role="group" aria-label="Move to stage">
      <ol className="flex flex-1 overflow-hidden rounded-xl border border-line bg-sheet">
        {open.map((stage, i) => {
          const reached = isClosed || i <= currentIndex
          const current = stage.slug === lead.stage
          return (
            <li key={stage.slug} className="flex-1">
              <button
                onClick={() => !current && onMove(stage.slug)}
                aria-current={current ? 'step' : undefined}
                className={`relative h-full w-full px-3 py-3 text-left text-sm transition-colors ${
                  current ? 'bg-spruce font-medium text-sheet' : reached ? 'bg-spruce-100 text-spruce hover:bg-spruce-100/70' : 'text-muted hover:bg-paper'
                }`}
              >
                <span className="block text-xs opacity-70">Step {i + 1}</span>
                {stage.name}
              </button>
            </li>
          )
        })}
      </ol>
      <div className="flex gap-2">
        {closed.map((stage) => {
          const current = stage.slug === lead.stage
          return (
            <button
              key={stage.slug}
              onClick={() => !current && onMove(stage.slug)}
              aria-pressed={current}
              className={`rounded-xl border px-4 text-sm font-medium transition-colors ${
                current ? 'border-transparent text-sheet' : 'border-line bg-sheet text-ink hover:border-line-strong'
              }`}
              style={current ? { background: stageColor(stage.slug) } : undefined}
            >
              {current ? stage.name : `Mark ${stage.name.toLowerCase()}`}
            </button>
          )
        })}
      </div>
    </div>
  )
}

function NextStep({ lead, onSave }: { lead: Lead; onSave: (c: Partial<Lead>) => Promise<boolean> }) {
  const { team } = useMeta()
  const [when, setWhen] = useState(toLocalInput(lead.next_contact_at))
  const closed = lead.stage === 'won' || lead.stage === 'lost'

  return (
    <section className="panel px-5 py-5" aria-labelledby="next-step">
      <h2 id="next-step" className="text-lg font-semibold">Next step</h2>
      <p className="mt-1 text-sm">
        Next contact: <NextContact iso={lead.next_contact_at} closed={closed} />
      </p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="owner">Owner</label>
          <select
            id="owner"
            className="field"
            value={lead.owner ?? ''}
            onChange={(e) => onSave({ owner: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">Unassigned</option>
            {team.map((u) => <option key={u.id} value={u.id}>{u.display_name}</option>)}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="next-contact">Contact again on</label>
          <div className="flex gap-2">
            <input id="next-contact" type="datetime-local" className="field" value={when} onChange={(e) => setWhen(e.target.value)} />
            <button
              className="btn-quiet"
              disabled={when === toLocalInput(lead.next_contact_at)}
              onClick={() => onSave({ next_contact_at: when ? new Date(when).toISOString() : null })}
            >
              Set
            </button>
          </div>
        </div>
      </div>
    </section>
  )
}

function AddNote({ leadId, onAdded }: { leadId: number; onAdded: () => void }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    try {
      await apiPost(`/leads/${leadId}/notes/`, { text })
      setText('')
      setError(null)
      onAdded()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="panel px-5 py-5">
      <label htmlFor="note" className="text-lg font-semibold font-display">Add a note</label>
      <textarea
        id="note"
        rows={3}
        className="field mt-3"
        placeholder="What happened on the call, what they asked for, what was agreed"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      {error && <div className="mt-2"><ErrorNote>{error}</ErrorNote></div>}
      <div className="mt-3 flex justify-end">
        <button className="btn-primary" disabled={busy || !text.trim()}>{busy ? 'Saving…' : 'Save note'}</button>
      </div>
    </form>
  )
}

function Details({ lead, onSave }: { lead: Lead; onSave: (c: Partial<Lead>) => Promise<boolean> }) {
  const { sources } = useMeta()
  const initial = {
    name: lead.name,
    email: lead.email,
    phone: lead.phone,
    company: lead.company,
    source: lead.source ?? '',
    notes: lead.notes,
  }
  const [form, setForm] = useState(initial)
  const [saved, setSaved] = useState(false)
  const dirty = JSON.stringify(form) !== JSON.stringify(initial)

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => {
    setSaved(false)
    setForm((f) => ({ ...f, [key]: e.target.value }))
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (await onSave({ ...form, source: form.source || null })) setSaved(true)
  }

  return (
    <form onSubmit={submit} className="panel px-5 py-5">
      <h2 className="text-lg font-semibold">Contact details</h2>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label className="label" htmlFor="d-name">Name</label>
          <input id="d-name" className="field" required value={form.name} onChange={set('name')} />
        </div>
        <div>
          <label className="label" htmlFor="d-email">Email</label>
          <input id="d-email" type="email" className="field" value={form.email} onChange={set('email')} />
        </div>
        <div>
          <label className="label" htmlFor="d-phone">Phone</label>
          <input id="d-phone" className="field" value={form.phone} onChange={set('phone')} />
        </div>
        <div>
          <label className="label" htmlFor="d-company">Company</label>
          <input id="d-company" className="field" value={form.company} onChange={set('company')} />
        </div>
        <div>
          <label className="label" htmlFor="d-source">Source</label>
          <select id="d-source" className="field" value={form.source} onChange={set('source')}>
            <option value="">Unknown</option>
            {sources.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
          </select>
        </div>
        <div className="sm:col-span-2">
          <label className="label" htmlFor="d-notes">Request</label>
          <textarea id="d-notes" rows={3} className="field" value={form.notes} onChange={set('notes')} />
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between gap-3 text-sm text-faint">
        <span>Added {formatDateTime(lead.created_at)}</span>
        <span className="flex items-center gap-3">
          {saved && !dirty && <span className="text-spruce-600">Changes saved</span>}
          <button className="btn-primary" disabled={!dirty}>Save changes</button>
        </span>
      </div>
    </form>
  )
}
