import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { query } from '../api/client'
import type { Lead, Page } from '../api/types'
import { PlusIcon, SearchIcon } from '../components/Icons'
import NewLeadDialog from '../components/NewLeadDialog'
import { Empty, ErrorNote, NextContact, PageHeader, Pagination, Spinner, StageBadge } from '../components/ui'
import { formatDate } from '../lib/format'
import { useMeta } from '../lib/MetaContext'
import { useApi } from '../lib/useApi'

const PAGE_SIZE = 20
const SORTS = [
  { value: '-created_at', label: 'Newest first' },
  { value: 'created_at', label: 'Oldest first' },
  { value: 'next_contact_at', label: 'Next contact' },
  { value: 'name', label: 'Name A–Z' },
  { value: 'company', label: 'Company A–Z' },
  { value: '-updated_at', label: 'Recently updated' },
]

export default function Leads() {
  const { stages, sources, team } = useMeta()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('search') ?? '')
  const [dialogOpen, setDialogOpen] = useState(false)

  const page = Number(params.get('page') ?? 1)
  const filters = {
    search: params.get('search') ?? '',
    stage: params.get('stage') ?? '',
    source: params.get('source') ?? '',
    owner: params.get('owner') ?? '',
    needs_attention: params.get('needs_attention') ?? '',
    ordering: params.get('ordering') ?? '-created_at',
  }
  const { data, error, loading, reload } = useApi<Page<Lead>>(
    `/leads/${query({ ...filters, page, page_size: PAGE_SIZE })}`,
  )

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    if (!('page' in changes)) next.delete('page')
    setParams(next, { replace: true })
  }

  // Search as you type, with a short pause.
  useEffect(() => {
    if (search === filters.search) return
    const timer = setTimeout(() => update({ search }), 300)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search])

  const activeFilters = [filters.stage, filters.source, filters.owner, filters.needs_attention, filters.search].filter(Boolean).length

  return (
    <>
      <PageHeader title="Leads" intro="Everyone who has asked about your services, from every channel.">
        <button className="btn-primary" onClick={() => setDialogOpen(true)}>
          <PlusIcon /> Add lead
        </button>
      </PageHeader>

      <div className="mb-4 grid gap-2 md:grid-cols-[minmax(220px,1.6fr)_repeat(4,minmax(0,1fr))]">
        <label className="relative">
          <span className="sr-only">Search leads</span>
          <SearchIcon className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
          <input
            className="field pl-9"
            placeholder="Search name, email, phone, company"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <select className="field" aria-label="Stage" value={filters.stage} onChange={(e) => update({ stage: e.target.value })}>
          <option value="">All stages</option>
          {stages.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
        </select>
        <select className="field" aria-label="Source" value={filters.source} onChange={(e) => update({ source: e.target.value })}>
          <option value="">All sources</option>
          {sources.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
        </select>
        <select className="field" aria-label="Owner" value={filters.owner} onChange={(e) => update({ owner: e.target.value })}>
          <option value="">Any owner</option>
          <option value="me">Mine</option>
          <option value="none">Unassigned</option>
          {team.map((u) => <option key={u.id} value={u.id}>{u.display_name}</option>)}
        </select>
        <select className="field" aria-label="Sort" value={filters.ordering} onChange={(e) => update({ ordering: e.target.value })}>
          {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
        </select>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3 text-sm">
        <label className="inline-flex cursor-pointer items-center gap-2">
          <input
            type="checkbox"
            className="size-4 accent-spruce"
            checked={filters.needs_attention === 'true'}
            onChange={(e) => update({ needs_attention: e.target.checked ? 'true' : '' })}
          />
          Only leads due for contact today or overdue
        </label>
        {activeFilters > 0 && (
          <button
            className="text-spruce-600 underline-offset-2 hover:underline"
            onClick={() => {
              setSearch('')
              setParams({}, { replace: true })
            }}
          >
            Clear filters
          </button>
        )}
      </div>

      {error && <ErrorNote>{error}</ErrorNote>}
      <div className="panel overflow-hidden">
        {loading && !data ? (
          <div className="px-5"><Spinner /></div>
        ) : data && data.results.length === 0 ? (
          <Empty title={activeFilters ? 'No leads match these filters' : 'No leads yet'}>
            {activeFilters
              ? 'Try a different search or clear the filters.'
              : 'Add a lead, import a CSV or connect a form through the webhook.'}
          </Empty>
        ) : (
          <div className={`overflow-x-auto transition-opacity ${loading ? 'opacity-60' : ''}`}>
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead className="border-b border-line text-muted">
                <tr>
                  <th className="px-5 py-3 font-medium">Lead</th>
                  <th className="px-3 py-3 font-medium">Company</th>
                  <th className="px-3 py-3 font-medium">Source</th>
                  <th className="px-3 py-3 font-medium">Owner</th>
                  <th className="px-3 py-3 font-medium">Stage</th>
                  <th className="px-3 py-3 font-medium">Next contact</th>
                  <th className="px-5 py-3 text-right font-medium">Added</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data?.results.map((lead) => {
                  const closed = lead.stage === 'won' || lead.stage === 'lost'
                  return (
                    <tr
                      key={lead.id}
                      className="cursor-pointer hover:bg-paper/70"
                      onClick={() => navigate(`/leads/${lead.id}`)}
                    >
                      <td className="px-5 py-3">
                        <Link to={`/leads/${lead.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>
                          {lead.name}
                        </Link>
                        <span className="block text-muted">{lead.email || lead.phone}</span>
                      </td>
                      <td className="px-3 py-3">{lead.company || <span className="text-faint">None</span>}</td>
                      <td className="px-3 py-3 text-muted">{lead.source_name ?? 'Unknown'}</td>
                      <td className="px-3 py-3">{lead.owner_name ?? <span className="text-faint">Unassigned</span>}</td>
                      <td className="px-3 py-3"><StageBadge slug={lead.stage} name={lead.stage_name} /></td>
                      <td className="px-3 py-3"><NextContact iso={lead.next_contact_at} closed={closed} /></td>
                      <td className="px-5 py-3 text-right text-muted">{formatDate(lead.created_at)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        {data && (
          <div className="border-t border-line">
            <Pagination page={page} count={data.count} pageSize={PAGE_SIZE} onPage={(p) => update({ page: String(p) })} />
          </div>
        )}
      </div>

      <NewLeadDialog open={dialogOpen} onClose={() => setDialogOpen(false)} onCreated={reload} />
    </>
  )
}
