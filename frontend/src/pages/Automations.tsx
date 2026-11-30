import { useState } from 'react'
import { Link } from 'react-router-dom'
import { apiPatch, apiPost, errorMessage, query } from '../api/client'
import type { AutomationRule, Page, TaskLog } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Empty, ErrorNote, PageHeader, Pagination, Spinner, StatusPill } from '../components/ui'
import { formatDateTime } from '../lib/format'
import { useMeta } from '../lib/MetaContext'
import { useApi } from '../lib/useApi'

const PAGE_SIZE = 15

export default function Automations() {
  return (
    <>
      <PageHeader
        title="Automations"
        intro="Simple rules that run when a lead arrives or moves, and a log of every background job they started."
      />
      <Rules />
      <Jobs />
    </>
  )
}

function describe(rule: AutomationRule, stageName: (slug: string) => string, sourceName: (slug: string) => string) {
  const when =
    rule.trigger === 'lead_created'
      ? `When a new lead arrives${rule.source ? ` from ${sourceName(rule.source)}` : ''}`
      : `When a lead moves to ${rule.stage ? stageName(rule.stage) : 'any stage'}`
  const then =
    rule.action === 'send_email'
      ? `email ${rule.recipients || 'the lead’s owner'}`
      : `schedule a follow-up in ${rule.follow_up_days} day${rule.follow_up_days === 1 ? '' : 's'}`
  return `${when}, ${then}.`
}

function Rules() {
  const { user } = useAuth()
  const { stageBySlug, sources } = useMeta()
  const { data, error, setData } = useApi<AutomationRule[]>('/rules/')
  const [saveError, setSaveError] = useState<string | null>(null)

  async function toggle(rule: AutomationRule) {
    try {
      const updated = await apiPatch<AutomationRule>(`/rules/${rule.id}/`, { is_active: !rule.is_active })
      setData((rules) => rules?.map((r) => (r.id === rule.id ? updated : r)) ?? null)
      setSaveError(null)
    } catch (e) {
      setSaveError(errorMessage(e))
    }
  }

  const stageName = (slug: string) => stageBySlug[slug]?.name ?? slug
  const sourceName = (slug: string) => sources.find((s) => s.slug === slug)?.name ?? slug

  return (
    <section className="mb-10" aria-labelledby="rules">
      <h2 id="rules" className="mb-3 text-xl font-semibold">Rules</h2>
      {(error || saveError) && <div className="mb-3"><ErrorNote>{error ?? saveError}</ErrorNote></div>}
      {!data ? (
        <Spinner />
      ) : data.length === 0 ? (
        <div className="panel"><Empty title="No rules yet">Rules can be added in the admin panel.</Empty></div>
      ) : (
        <ul className="panel divide-y divide-line">
          {data.map((rule) => (
            <li key={rule.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{rule.name}</p>
                <p className="text-sm text-muted">{describe(rule, stageName, sourceName)}</p>
              </div>
              <label className={`inline-flex items-center gap-2 text-sm ${user?.is_admin ? 'cursor-pointer' : 'cursor-not-allowed opacity-70'}`}>
                <span className="text-muted">{rule.is_active ? 'On' : 'Off'}</span>
                <input
                  type="checkbox"
                  role="switch"
                  className="peer sr-only"
                  checked={rule.is_active}
                  disabled={!user?.is_admin}
                  onChange={() => toggle(rule)}
                />
                <span
                  aria-hidden="true"
                  className="relative h-6 w-10 rounded-full bg-line-strong transition-colors peer-checked:bg-spruce peer-focus-visible:outline-2 peer-focus-visible:outline-marigold after:absolute after:left-1 after:top-1 after:size-4 after:rounded-full after:bg-sheet after:transition-transform peer-checked:after:translate-x-4"
                />
              </label>
            </li>
          ))}
        </ul>
      )}
      {!user?.is_admin && <p className="mt-2 text-sm text-faint">Only admins can switch rules on or off.</p>}
    </section>
  )
}

function Jobs() {
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const { data, error, loading, reload } = useApi<Page<TaskLog>>(`/tasks/${query({ status, page, page_size: PAGE_SIZE })}`)
  const [retrying, setRetrying] = useState<number | null>(null)
  const [retryError, setRetryError] = useState<string | null>(null)

  async function retry(task: TaskLog) {
    setRetrying(task.id)
    try {
      await apiPost(`/tasks/${task.id}/retry/`)
      setRetryError(null)
      setTimeout(reload, 800)
    } catch (e) {
      setRetryError(errorMessage(e))
    } finally {
      setRetrying(null)
    }
  }

  return (
    <section aria-labelledby="jobs">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="jobs" className="text-xl font-semibold">Background jobs</h2>
          <p className="text-sm text-muted">
            Notifications and imports run in the background. A failing job is retried up to 3 times with growing pauses.
          </p>
        </div>
        <div className="flex gap-1 rounded-lg border border-line bg-sheet p-1 text-sm" role="tablist" aria-label="Job status">
          {[['', 'All'], ['success', 'Succeeded'], ['failed', 'Failed'], ['retrying', 'Retrying']].map(([value, label]) => (
            <button
              key={value}
              role="tab"
              aria-selected={status === value}
              onClick={() => {
                setStatus(value)
                setPage(1)
              }}
              className={`rounded-md px-3 py-1.5 ${status === value ? 'bg-spruce text-sheet' : 'text-muted hover:text-ink'}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {(error || retryError) && <div className="mb-3"><ErrorNote>{error ?? retryError}</ErrorNote></div>}
      <div className="panel overflow-hidden">
        {loading && !data ? (
          <div className="px-5"><Spinner /></div>
        ) : data?.results.length === 0 ? (
          <Empty title="No jobs here">Jobs appear when a lead arrives or a CSV import is confirmed.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="border-b border-line text-muted">
                <tr>
                  <th className="px-5 py-3 font-medium">Job</th>
                  <th className="px-3 py-3 font-medium">Lead</th>
                  <th className="px-3 py-3 font-medium">Status</th>
                  <th className="px-3 py-3 font-medium">Attempts</th>
                  <th className="px-3 py-3 font-medium">Took</th>
                  <th className="px-3 py-3 font-medium">Started</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data?.results.map((task) => (
                  <tr key={task.id} className="align-top">
                    <td className="px-5 py-3">
                      <span className="font-medium">{task.kind_display}</span>
                      <span className="block max-w-xs text-muted">
                        {task.error ? <span className="text-brick">{task.error}</span> : task.result || task.rule_name}
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      {task.lead ? (
                        <Link to={`/leads/${task.lead}`} className="hover:underline">{task.lead_name}</Link>
                      ) : (
                        <span className="text-muted">{String(task.payload.file_name ?? '')}</span>
                      )}
                    </td>
                    <td className="px-3 py-3"><StatusPill status={task.status} /></td>
                    <td className="px-3 py-3">{task.attempts} of {task.max_attempts}</td>
                    <td className="px-3 py-3 text-muted">{task.duration_ms !== null ? `${task.duration_ms} ms` : 'None'}</td>
                    <td className="px-3 py-3 text-muted">{formatDateTime(task.started_at ?? task.created_at)}</td>
                    <td className="px-5 py-3 text-right">
                      {task.status === 'failed' && (
                        <button className="btn-quiet" onClick={() => retry(task)} disabled={retrying === task.id}>
                          {retrying === task.id ? 'Retrying…' : 'Retry'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && (
          <div className="border-t border-line">
            <Pagination page={page} count={data.count} pageSize={PAGE_SIZE} onPage={setPage} />
          </div>
        )}
      </div>
    </section>
  )
}
