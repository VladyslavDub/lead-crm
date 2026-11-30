import type { ReactNode } from 'react'
import { contactState, initials, relativeDay } from '../lib/format'

const STAGE_COLORS: Record<string, string> = {
  new: 'var(--color-stage-new)',
  contacted: 'var(--color-stage-contacted)',
  qualified: 'var(--color-stage-qualified)',
  won: 'var(--color-stage-won)',
  lost: 'var(--color-stage-lost)',
}

export function stageColor(slug: string) {
  return STAGE_COLORS[slug] ?? 'var(--color-stage-contacted)'
}

export function StageBadge({ slug, name }: { slug: string; name: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm text-ink">
      <span className="size-2.5 rounded-full" style={{ background: stageColor(slug) }} aria-hidden="true" />
      {name}
    </span>
  )
}

export function Avatar({ name, size = 'md' }: { name: string; size?: 'sm' | 'md' | 'lg' }) {
  const sizes = { sm: 'size-6 text-[10px]', md: 'size-8 text-xs', lg: 'size-12 text-base' }
  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center rounded-full bg-spruce-100 font-semibold text-spruce ${sizes[size]}`}
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  )
}

/** Next-contact date colored by urgency: marigold for today/overdue. */
export function NextContact({ iso, closed = false }: { iso: string | null; closed?: boolean }) {
  if (!iso) return <span className="text-faint">Not set</span>
  const state = closed ? null : contactState(iso)
  if (state === 'overdue')
    return <span className="font-medium text-marigold-700">Overdue, {relativeDay(iso)}</span>
  if (state === 'today') return <span className="font-medium text-marigold-700">{relativeDay(iso)}</span>
  return <span className="text-muted">{relativeDay(iso)}</span>
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-10 text-sm text-muted" role="status">
      <span className="size-4 animate-spin rounded-full border-2 border-line-strong border-t-spruce" />
      {label}…
    </div>
  )
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="rounded-lg border border-brick/30 bg-brick-100 px-3 py-2 text-sm text-brick">
      {children}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-14 text-center">
      <p className="font-display text-lg font-semibold">{title}</p>
      {children && <div className="mx-auto mt-2 max-w-md text-sm text-muted">{children}</div>}
    </div>
  )
}

export function PageHeader({ title, children, intro }: { title: string; intro?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-3xl font-semibold md:text-[2.4rem] md:leading-tight">{title}</h1>
        {intro && <p className="mt-1 max-w-2xl text-muted">{intro}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  )
}

export function Pagination({
  page,
  count,
  pageSize,
  onPage,
}: {
  page: number
  count: number
  pageSize: number
  onPage: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(count / pageSize))
  if (count === 0) return null
  const from = (page - 1) * pageSize + 1
  const to = Math.min(page * pageSize, count)
  return (
    <nav className="flex items-center justify-between gap-4 px-4 py-3 text-sm text-muted" aria-label="Pagination">
      <span>
        {from}–{to} of {count}
      </span>
      <div className="flex items-center gap-2">
        <button className="btn-quiet" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </button>
        <span className="px-1">
          Page {page} of {pages}
        </span>
        <button className="btn-quiet" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </button>
      </div>
    </nav>
  )
}

const STATUS_STYLES: Record<string, string> = {
  success: 'bg-spruce-100 text-spruce',
  processed: 'bg-spruce-100 text-spruce',
  completed: 'bg-spruce-100 text-spruce',
  failed: 'bg-brick-100 text-brick',
  rejected: 'bg-brick-100 text-brick',
  retrying: 'bg-marigold-100 text-marigold-700',
  running: 'bg-marigold-100 text-marigold-700',
  processing: 'bg-marigold-100 text-marigold-700',
  pending: 'bg-paper text-muted',
  preview: 'bg-paper text-muted',
}

export function StatusPill({ status, children }: { status: string; children?: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLES[status] ?? 'bg-paper text-muted'}`}
    >
      {children ?? status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  )
}
