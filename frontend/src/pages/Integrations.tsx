import { useState } from 'react'
import { Link } from 'react-router-dom'
import { apiPost, errorMessage, query } from '../api/client'
import type { Page, SampleWebhookResult, WebhookEvent } from '../api/types'
import { ErrorNote, PageHeader, Pagination, Spinner, StatusPill } from '../components/ui'
import { formatDateTime } from '../lib/format'
import { useApi } from '../lib/useApi'

const PAGE_SIZE = 12

const ACTIONS = [
  {
    mode: 'new',
    label: 'Send a new form submission',
    explains: 'A signed request with a fresh key creates a lead and starts the notification job.',
  },
  {
    mode: 'duplicate',
    label: 'Same person submits again',
    explains: 'Same email, new key: no second lead, the submission goes to the existing lead’s history.',
  },
  {
    mode: 'replay',
    label: 'Resend the same request',
    explains: 'Same Idempotency-Key, as when a sender retries after a timeout: the stored answer is returned and nothing changes.',
  },
] as const

export default function Integrations() {
  const [page, setPage] = useState(1)
  const events = useApi<Page<WebhookEvent>>(`/webhooks/events/${query({ page, page_size: PAGE_SIZE })}`)
  const [result, setResult] = useState<SampleWebhookResult | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const endpoint = `${window.location.origin}/api/webhooks/leads/`

  async function send(mode: string) {
    setBusy(mode)
    setError(null)
    try {
      setResult(await apiPost<SampleWebhookResult>('/webhooks/sample/', { mode }))
      setPage(1)
      events.reload()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <PageHeader
        title="Integrations"
        intro="Website forms and other services send leads here through a signed webhook. Every call is logged."
      />

      <div className="grid gap-6 xl:grid-cols-[1fr_1.1fr]">
        <section className="panel px-5 py-5" aria-labelledby="contract">
          <h2 id="contract" className="text-lg font-semibold">Connect a form</h2>
          <p className="mt-1 text-sm text-muted">Send a POST request with a JSON body to</p>
          <code className="mt-2 block overflow-x-auto rounded-lg bg-spruce px-3 py-2 text-sm text-sheet">{endpoint}</code>
          <dl className="mt-4 grid gap-3 text-sm">
            <div>
              <dt className="font-medium">X-Webhook-Timestamp</dt>
              <dd className="text-muted">Current Unix time. Requests older than 5 minutes are refused, so a captured request cannot be replayed later.</dd>
            </div>
            <div>
              <dt className="font-medium">X-Webhook-Signature</dt>
              <dd className="text-muted">
                <code>sha256=</code> + HMAC-SHA256 of <code>timestamp.body</code> with the shared secret. Without a valid signature nothing is stored.
              </dd>
            </div>
            <div>
              <dt className="font-medium">Idempotency-Key</dt>
              <dd className="text-muted">A unique id per submission. Retrying with the same key never creates a second lead.</dd>
            </div>
            <div>
              <dt className="font-medium">Body</dt>
              <dd className="text-muted">
                <code>name</code> plus <code>email</code> or <code>phone</code>; optional <code>company</code>, <code>message</code>, <code>source</code>.
              </dd>
            </div>
          </dl>
        </section>

        <section className="panel px-5 py-5" aria-labelledby="try">
          <h2 id="try" className="text-lg font-semibold">Try it</h2>
          <p className="mt-1 text-sm text-muted">The server signs a test submission with fictional data and sends it through the real webhook code.</p>
          <div className="mt-4 grid gap-2">
            {ACTIONS.map((action) => (
              <button
                key={action.mode}
                onClick={() => send(action.mode)}
                disabled={busy !== null}
                className="rounded-xl border border-line-strong px-4 py-3 text-left transition-colors hover:border-spruce disabled:opacity-60"
              >
                <span className="block font-medium">{busy === action.mode ? 'Sending…' : action.label}</span>
                <span className="block text-sm text-muted">{action.explains}</span>
              </button>
            ))}
          </div>
          {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
          {result && <ResultView result={result} />}
        </section>
      </div>

      <section className="mt-8" aria-labelledby="log">
        <h2 id="log" className="mb-3 text-xl font-semibold">Incoming calls</h2>
        <div className="panel overflow-hidden">
          {!events.data ? (
            <div className="px-5"><Spinner /></div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="border-b border-line text-muted">
                  <tr>
                    <th className="px-5 py-3 font-medium">Received</th>
                    <th className="px-3 py-3 font-medium">Sender</th>
                    <th className="px-3 py-3 font-medium">Result</th>
                    <th className="px-3 py-3 font-medium">Lead</th>
                    <th className="px-5 py-3 font-medium">Idempotency-Key</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {events.data.results.map((event) => (
                    <tr key={event.id}>
                      <td className="px-5 py-3 text-muted">{formatDateTime(event.created_at)}</td>
                      <td className="px-3 py-3">{event.provider}</td>
                      <td className="px-3 py-3">
                        <StatusPill status={event.status}>
                          {event.response_status} {event.status === 'processed' ? (event.is_duplicate_lead ? 'duplicate' : 'created') : event.status}
                        </StatusPill>
                        {event.error && <span className="ml-2 text-brick">{event.error}</span>}
                      </td>
                      <td className="px-3 py-3">
                        {event.lead ? <Link to={`/leads/${event.lead}`} className="hover:underline">{event.lead_name}</Link> : <span className="text-faint">None</span>}
                      </td>
                      <td className="max-w-[220px] truncate px-5 py-3 text-muted">{event.idempotency_key ?? 'Not accepted'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {events.data && (
            <div className="border-t border-line">
              <Pagination page={page} count={events.data.count} pageSize={PAGE_SIZE} onPage={setPage} />
            </div>
          )}
        </div>
      </section>
    </>
  )
}

function ResultView({ result }: { result: SampleWebhookResult }) {
  const { status, body, headers } = result.response
  const leadId = typeof body.lead_id === 'number' ? body.lead_id : null
  const outcome =
    headers['Idempotent-Replayed'] === 'true'
      ? 'Replayed: the stored answer was returned, nothing new was created.'
      : body.status === 'duplicate'
        ? 'Duplicate: no new lead, the submission was added to the existing lead’s history.'
        : body.status === 'created'
          ? 'Created: a new lead is in the CRM and the notification job is queued.'
          : 'Rejected.'
  return (
    <div className="mt-4 rounded-xl border border-line bg-paper px-4 py-3 text-sm">
      <p>
        <span className="font-display text-lg font-semibold">{status}</span> <span className="text-muted">{outcome}</span>
      </p>
      <p className="mt-1 text-muted">
        {String(result.request.body.name)}, {String(result.request.body.email)}
        {leadId && (
          <>
            {' '}
            <Link to={`/leads/${leadId}`} className="font-medium text-spruce-600 hover:underline">Open lead</Link>
          </>
        )}
      </p>
      <p className="mt-1 truncate text-xs text-faint">Idempotency-Key: {result.request.headers['Idempotency-Key']}</p>
    </div>
  )
}
