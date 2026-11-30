import { Link } from 'react-router-dom'
import type { Dashboard } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Avatar, Empty, ErrorNote, NextContact, Spinner, StageBadge, stageColor } from '../components/ui'
import { ActivityLine } from '../components/Timeline'
import { plural } from '../lib/format'
import { useApi } from '../lib/useApi'

export default function Today() {
  const { user } = useAuth()
  const { data, error, loading } = useApi<Dashboard>('/dashboard/')

  if (loading && !data) return <Spinner />
  if (error || !data) return <ErrorNote>{error ?? 'Could not load the dashboard.'}</ErrorNote>
  const { totals } = data
  const firstName = user?.first_name || user?.display_name

  return (
    <div className="animate-[rise_.5s_ease-out]">
      <header className="mb-8 max-w-3xl">
        <p className="text-muted">Good to see you, {firstName}.</p>
        <h1 className="mt-2 text-[2.6rem] font-semibold leading-[1.05] md:text-[3.4rem]">
          {totals.needs_attention === 0 ? (
            <>Nothing is waiting on you today.</>
          ) : (
            <>
              <span className="decoration-marigold decoration-[6px] underline-offset-[10px] [text-decoration-line:underline]">
                {plural(totals.needs_attention, 'lead')}
              </span>{' '}
              {totals.needs_attention === 1 ? 'is' : 'are'} waiting for a reply today.
            </>
          )}
        </h1>
      </header>

      <div className="grid gap-6 xl:grid-cols-[1.45fr_1fr]">
        <section className="panel" aria-labelledby="attention">
          <div className="flex items-baseline justify-between px-5 pb-2 pt-5">
            <h2 id="attention" className="text-lg font-semibold">Follow up now</h2>
            <Link to="/leads?needs_attention=true" className="text-sm font-medium text-spruce-600 hover:underline">
              Open full list
            </Link>
          </div>
          {data.needs_attention.length === 0 ? (
            <Empty title="All caught up">New follow-ups appear here when their next-contact date arrives.</Empty>
          ) : (
            <ul className="divide-y divide-line">
              {data.needs_attention.map((lead) => (
                <li key={lead.id}>
                  <Link
                    to={`/leads/${lead.id}`}
                    className="grid grid-cols-[auto_1fr_auto] items-center gap-x-4 px-5 py-3.5 hover:bg-paper/70"
                  >
                    <Avatar name={lead.name} />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{lead.name}</span>
                      <span className="block truncate text-sm text-muted">
                        {lead.company || lead.email || lead.phone}
                      </span>
                    </span>
                    <span className="text-right text-sm">
                      <NextContact iso={lead.next_contact_at} />
                      <span className="mt-0.5 block">
                        <StageBadge slug={lead.stage} name={lead.stage_name} />
                      </span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <div className="grid content-start gap-6">
          <PipelineStrip data={data} />
          <section className="panel px-5 py-5" aria-labelledby="sources">
            <h2 id="sources" className="text-lg font-semibold">Where leads come from</h2>
            <ul className="mt-4 grid gap-2.5">
              {data.by_source.map((s) => (
                <li key={s.slug} className="grid grid-cols-[110px_1fr_32px] items-center gap-3 text-sm">
                  <span className="truncate text-muted">{s.name}</span>
                  <span className="h-2 rounded-full bg-paper">
                    <span
                      className="block h-2 rounded-full bg-spruce-600"
                      style={{ width: `${(s.count / Math.max(...data.by_source.map((x) => x.count))) * 100}%` }}
                    />
                  </span>
                  <span className="text-right font-medium">{s.count}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>

      <section className="mt-6 panel" aria-labelledby="activity">
        <div className="flex items-baseline justify-between px-5 pb-1 pt-5">
          <h2 id="activity" className="text-lg font-semibold">Latest activity</h2>
          {totals.failed_tasks > 0 && (
            <Link to="/automations" className="text-sm font-medium text-brick hover:underline">
              {plural(totals.failed_tasks, 'background job')} failed
            </Link>
          )}
        </div>
        <ul className="grid gap-x-10 px-5 pb-3 md:grid-cols-2">
          {data.recent_activity.map((a) => (
            <ActivityLine key={a.id} activity={a} lead={{ id: a.lead_id, name: a.lead_name }} />
          ))}
        </ul>
      </section>
    </div>
  )
}

function PipelineStrip({ data }: { data: Dashboard }) {
  const { totals, by_stage } = data
  const total = Math.max(1, by_stage.reduce((sum, s) => sum + s.count, 0))
  return (
    <section className="panel px-5 py-5" aria-labelledby="pipeline-strip">
      <div className="flex items-baseline justify-between">
        <h2 id="pipeline-strip" className="text-lg font-semibold">Pipeline</h2>
        <Link to="/pipeline" className="text-sm font-medium text-spruce-600 hover:underline">Open board</Link>
      </div>
      <div className="mt-4 flex h-3 overflow-hidden rounded-full" aria-hidden="true">
        {by_stage.map((s) => (
          <span key={s.slug} style={{ width: `${(s.count / total) * 100}%`, background: stageColor(s.slug) }} />
        ))}
      </div>
      <dl className="mt-4 grid grid-cols-5 gap-2">
        {by_stage.map((s) => (
          <div key={s.slug}>
            <dt className="truncate text-xs text-muted">{s.name}</dt>
            <dd className="font-display text-2xl font-semibold">{s.count}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 border-t border-line pt-3 text-sm text-muted">
        <span className="font-medium text-ink">{totals.conversion_rate}%</span> of closed deals won,{' '}
        <span className="font-medium text-ink">{totals.new_this_week}</span> new leads this week.
      </p>
    </section>
  )
}
