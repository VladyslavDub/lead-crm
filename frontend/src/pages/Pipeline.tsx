import { useState } from 'react'
import { Link } from 'react-router-dom'
import { apiPatch, errorMessage, query } from '../api/client'
import type { Lead, PipelineColumn } from '../api/types'
import { ErrorNote, NextContact, PageHeader, Spinner, stageColor } from '../components/ui'
import { useMeta } from '../lib/MetaContext'
import { useApi } from '../lib/useApi'

export default function Pipeline() {
  const { team, sources } = useMeta()
  const [owner, setOwner] = useState('')
  const [source, setSource] = useState('')
  const { data, error, loading, setData, reload } = useApi<PipelineColumn[]>(`/pipeline/${query({ owner, source })}`)
  const [dragging, setDragging] = useState<Lead | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const [moveError, setMoveError] = useState<string | null>(null)

  async function move(lead: Lead, stage: string) {
    if (!data || lead.stage === stage) return
    const previous = data
    // Optimistic update: move the card right away, roll back on error.
    setData(
      data.map((col) => {
        if (col.stage.slug === lead.stage)
          return { ...col, count: col.count - 1, leads: col.leads.filter((l) => l.id !== lead.id) }
        if (col.stage.slug === stage)
          return { ...col, count: col.count + 1, leads: [{ ...lead, stage, stage_name: col.stage.name }, ...col.leads] }
        return col
      }),
    )
    try {
      await apiPatch(`/leads/${lead.id}/`, { stage })
      setMoveError(null)
      reload()
    } catch (e) {
      setData(previous)
      setMoveError(errorMessage(e))
    }
  }

  return (
    <>
      <PageHeader title="Pipeline" intro="Drag a card to another column to move the deal. The move is recorded in the lead’s history.">
        <select className="field w-auto" aria-label="Owner" value={owner} onChange={(e) => setOwner(e.target.value)}>
          <option value="">Everyone’s deals</option>
          <option value="me">My deals</option>
          <option value="none">Unassigned</option>
          {team.map((u) => <option key={u.id} value={u.id}>{u.display_name}</option>)}
        </select>
        <select className="field w-auto" aria-label="Source" value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">All sources</option>
          {sources.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
        </select>
      </PageHeader>

      {(error || moveError) && <div className="mb-4"><ErrorNote>{error ?? moveError}</ErrorNote></div>}
      {loading && !data ? (
        <Spinner />
      ) : (
        <div className="-mx-4 overflow-x-auto px-4 pb-4 sm:mx-0 sm:px-0">
          <div className="grid min-w-[1050px] grid-cols-5 gap-3">
            {data?.map((col) => (
              <section
                key={col.stage.slug}
                aria-label={col.stage.name}
                onDragOver={(e) => {
                  e.preventDefault()
                  setOver(col.stage.slug)
                }}
                onDragLeave={() => setOver((o) => (o === col.stage.slug ? null : o))}
                onDrop={(e) => {
                  e.preventDefault()
                  setOver(null)
                  if (dragging) move(dragging, col.stage.slug)
                  setDragging(null)
                }}
                className={`flex max-h-[calc(100vh-210px)] flex-col rounded-xl border transition-colors ${
                  over === col.stage.slug ? 'border-spruce-600 bg-spruce-100/60' : 'border-transparent bg-[#e3e8e2]'
                }`}
              >
                <header className="flex items-center justify-between px-3 pb-2 pt-3">
                  <h2 className="flex items-center gap-2 text-base font-semibold">
                    <span className="h-3.5 w-1.5 rounded-full" style={{ background: stageColor(col.stage.slug) }} aria-hidden="true" />
                    {col.stage.name}
                  </h2>
                  <span className="font-display text-lg font-semibold text-muted">{col.count}</span>
                </header>
                <ul className="flex flex-1 flex-col gap-2 overflow-y-auto px-2 pb-2">
                  {col.leads.map((lead) => (
                    <li
                      key={lead.id}
                      draggable
                      onDragStart={() => setDragging(lead)}
                      onDragEnd={() => setDragging(null)}
                      className={`cursor-grab rounded-lg border border-line bg-sheet px-3 py-2.5 active:cursor-grabbing ${
                        dragging?.id === lead.id ? 'opacity-40' : ''
                      }`}
                    >
                      <Link to={`/leads/${lead.id}`} className="block font-medium leading-snug hover:underline">
                        {lead.name}
                      </Link>
                      <p className="truncate text-sm text-muted">{lead.company || lead.email || lead.phone}</p>
                      <div className="mt-2 flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-xs">
                        <span className="text-faint">{lead.owner_name ?? 'Unassigned'}</span>
                        {lead.next_contact_at && !col.stage.is_won && !col.stage.is_lost && (
                          <NextContact iso={lead.next_contact_at} />
                        )}
                      </div>
                    </li>
                  ))}
                  {col.count > col.leads.length && (
                    <li className="px-2 py-1 text-center text-xs">
                      <Link to={`/leads?stage=${col.stage.slug}`} className="text-spruce-600 hover:underline">
                        Show all {col.count}
                      </Link>
                    </li>
                  )}
                  {col.count === 0 && <li className="px-2 py-6 text-center text-sm text-faint">Drop a card here</li>}
                </ul>
              </section>
            ))}
          </div>
        </div>
      )}
    </>
  )
}
