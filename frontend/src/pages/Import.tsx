import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { apiGet, apiPost, errorMessage } from '../api/client'
import type { ImportRow, ImportRowStatus, LeadImport, Page } from '../api/types'
import { ImportIcon } from '../components/Icons'
import { ErrorNote, PageHeader, StatusPill } from '../components/ui'
import { formatDateTime, plural } from '../lib/format'
import { useMeta } from '../lib/MetaContext'
import { useApi } from '../lib/useApi'

const SAMPLE_CSV = `name,email,phone,company,notes
Hannah Whitfield,hannah.whitfield@example.com,+1 555 0144 2210,Copperline Auto,Wants a quote for a booking widget
Marcus Bell,marcus.bell@example.com,,Atlas Travel,Met at the trade fair
Hannah W.,HANNAH.WHITFIELD@example.com,,,Second form from the same person
Priya Nair,,+1 555 0187 4402,Lumen Clinic,Call in the afternoon
,no-name@example.com,,,Row without a name
Tom Reyes,tom.reyes@example,,Pixel & Pine,Typo in the email
`

const ROW_LABEL: Record<ImportRowStatus, string> = {
  new: 'Will be added',
  duplicate_existing: 'Already in the CRM',
  duplicate_in_file: 'Repeated in this file',
  error: 'Has errors',
}
const ROW_STYLE: Record<ImportRowStatus, string> = {
  new: 'bg-spruce-100 text-spruce',
  duplicate_existing: 'bg-marigold-100 text-marigold-700',
  duplicate_in_file: 'bg-marigold-100 text-marigold-700',
  error: 'bg-brick-100 text-brick',
}

type Filter = 'all' | 'new' | 'duplicates' | 'error'

export default function Import() {
  const { sources } = useMeta()
  const [source, setSource] = useState('csv')
  const [preview, setPreview] = useState<LeadImport | null>(null)
  const [filter, setFilter] = useState<Filter>('all')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const history = useApi<Page<LeadImport>>('/imports/?page_size=8')
  const reloadHistory = history.reload

  // Poll while the background import is running.
  useEffect(() => {
    if (preview?.status !== 'processing') return
    const timer = setInterval(async () => {
      const fresh = await apiGet<LeadImport>(`/imports/${preview.id}/`)
      setPreview(fresh)
      if (fresh.status !== 'processing') reloadHistory()
    }, 1000)
    return () => clearInterval(timer)
  }, [preview?.status, preview?.id, reloadHistory])

  async function upload(file: File | undefined) {
    if (!file) return
    setBusy(true)
    setError(null)
    setFilter('all')
    const body = new FormData()
    body.append('file', file)
    body.append('source', source)
    try {
      setPreview(await apiPost<LeadImport>('/imports/', body))
    } catch (e) {
      setPreview(null)
      setError(errorMessage(e))
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  async function confirm() {
    if (!preview) return
    setBusy(true)
    try {
      const started = await apiPost<LeadImport>(`/imports/${preview.id}/confirm/`)
      setPreview({ ...preview, ...started })
      if (started.status !== 'processing') history.reload()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  function downloadSample() {
    const url = URL.createObjectURL(new Blob([SAMPLE_CSV], { type: 'text/csv' }))
    const link = Object.assign(document.createElement('a'), { href: url, download: 'sample-leads.csv' })
    link.click()
    URL.revokeObjectURL(url)
  }

  const rows = (preview?.rows ?? []).filter((r) =>
    filter === 'all' ? true : filter === 'duplicates' ? r.status.startsWith('duplicate') : r.status === filter,
  )

  return (
    <>
      <PageHeader
        title="Import from CSV"
        intro="Upload a spreadsheet, check what will happen to each row, then confirm. Nothing is saved until you confirm."
      />

      {!preview || preview.status === 'completed' || preview.status === 'failed' ? (
        <>
          {preview && <ImportResult result={preview} onDone={() => setPreview(null)} />}
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragOver(false)
              upload(e.dataTransfer.files[0])
            }}
            className={`rounded-2xl border-2 border-dashed px-6 py-12 text-center transition-colors ${
              dragOver ? 'border-spruce-600 bg-spruce-100/50' : 'border-line-strong bg-sheet'
            } ${preview ? 'mt-6' : ''}`}
          >
            <ImportIcon width={32} height={32} className="mx-auto text-spruce-600" />
            <p className="mt-3 font-display text-xl font-semibold">Drop a CSV file here</p>
            <p className="mt-1 text-sm text-muted">
              Columns: name (required), email, phone, company, notes. Each row needs an email or a phone.
            </p>
            <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
              <button className="btn-primary" onClick={() => input.current?.click()} disabled={busy}>
                {busy ? 'Checking the file…' : 'Choose file'}
              </button>
              <label className="flex items-center gap-2 text-sm text-muted">
                Source
                <select className="field w-auto" value={source} onChange={(e) => setSource(e.target.value)}>
                  {sources.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
                </select>
              </label>
            </div>
            <button className="mt-4 text-sm text-spruce-600 underline-offset-2 hover:underline" onClick={downloadSample}>
              Download a sample file with duplicates and errors
            </button>
            <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => upload(e.target.files?.[0])} />
          </div>
        </>
      ) : (
        <section className="panel overflow-hidden" aria-labelledby="preview-title">
          <div className="flex flex-wrap items-start justify-between gap-4 px-5 py-5">
            <div>
              <h2 id="preview-title" className="text-xl font-semibold">{preview.file_name}</h2>
              <p className="mt-1 text-sm text-muted">
                {plural(preview.total_rows, 'row')} checked. Duplicates are matched by email, or by phone when a
                row has no email; they are not imported again but noted in the existing lead’s history.
              </p>
              {preview.error && <p className="mt-1 text-sm text-marigold-700">{preview.error}</p>}
            </div>
            <div className="flex gap-2">
              <button className="btn-quiet" onClick={() => setPreview(null)} disabled={preview.status === 'processing'}>
                Cancel
              </button>
              <button className="btn-primary" onClick={confirm} disabled={busy || preview.status === 'processing' || preview.new_count === 0}>
                {preview.status === 'processing' ? 'Importing…' : `Import ${plural(preview.new_count, 'new lead')}`}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 border-y border-line md:grid-cols-4" role="tablist" aria-label="Filter rows">
            {(
              [
                ['all', 'All rows', preview.total_rows, 'text-ink'],
                ['new', 'New', preview.new_count, 'text-spruce'],
                ['duplicates', 'Duplicates, skipped', preview.duplicate_count, 'text-marigold-700'],
                ['error', 'Errors, skipped', preview.error_count, 'text-brick'],
              ] as const
            ).map(([key, label, count, color]) => (
              <button
                key={key}
                role="tab"
                aria-selected={filter === key}
                onClick={() => setFilter(key)}
                className={`border-line px-5 py-3 text-left transition-colors md:border-r md:last:border-r-0 ${
                  filter === key ? 'bg-paper' : 'hover:bg-paper/50'
                }`}
              >
                <span className={`block font-display text-2xl font-semibold ${color}`}>{count}</span>
                <span className="text-sm text-muted">{label}</span>
              </button>
            ))}
          </div>

          <div className="max-h-[480px] overflow-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="sticky top-0 bg-sheet text-muted shadow-[0_1px_0_var(--color-line)]">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Row</th>
                  <th className="px-3 py-2.5 font-medium">Name</th>
                  <th className="px-3 py-2.5 font-medium">Email / phone</th>
                  <th className="px-3 py-2.5 font-medium">Company</th>
                  <th className="px-5 py-2.5 font-medium">What will happen</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((row) => <PreviewRow key={row.row} row={row} />)}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {error && <div className="mt-4"><ErrorNote>{error}</ErrorNote></div>}

      {history.data && history.data.results.length > 0 && (
        <section className="mt-10" aria-labelledby="past">
          <h2 id="past" className="mb-3 text-lg font-semibold">Recent imports</h2>
          <ul className="panel divide-y divide-line">
            {history.data.results.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
                <span>
                  <span className="font-medium">{item.file_name}</span>
                  <span className="block text-muted">
                    {formatDateTime(item.created_at)}{item.uploaded_by_name ? `, by ${item.uploaded_by_name}` : ''}
                  </span>
                </span>
                <span className="flex items-center gap-3 text-muted">
                  {item.status === 'completed' && `${item.created_count} added, ${item.skipped_count} duplicates`}
                  <StatusPill status={item.status} />
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

function PreviewRow({ row }: { row: ImportRow }) {
  return (
    <tr className={row.status === 'error' ? 'bg-brick-100/30' : ''}>
      <td className="px-5 py-2.5 text-muted">{row.row}</td>
      <td className="px-3 py-2.5 font-medium">{row.data.name || <span className="text-faint">Empty</span>}</td>
      <td className="px-3 py-2.5">{row.data.email || row.data.phone || <span className="text-faint">Empty</span>}</td>
      <td className="px-3 py-2.5 text-muted">{row.data.company}</td>
      <td className="px-5 py-2.5">
        <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${ROW_STYLE[row.status]}`}>
          {ROW_LABEL[row.status]}
        </span>
        {row.status === 'duplicate_existing' && row.existing_lead_id && (
          <span className="ml-2 text-muted">
            as <Link to={`/leads/${row.existing_lead_id}`} className="text-spruce-600 hover:underline">{row.existing_lead_name}</Link>
          </span>
        )}
        {row.status === 'duplicate_in_file' && <span className="ml-2 text-muted">first seen in row {row.first_row}</span>}
        {row.errors.length > 0 && <span className="ml-2 text-brick">{row.errors.join(' ')}</span>}
      </td>
    </tr>
  )
}

function ImportResult({ result, onDone }: { result: LeadImport; onDone: () => void }) {
  const ok = result.status === 'completed'
  return (
    <div className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-5 py-4 ${ok ? 'border-spruce-600/30 bg-spruce-100' : 'border-brick/30 bg-brick-100'}`}>
      <p className={ok ? 'text-spruce' : 'text-brick'}>
        {ok
          ? `Imported ${result.file_name}: ${plural(result.created_count, 'lead')} added, ${plural(result.skipped_count, 'duplicate')} added to existing leads’ history.`
          : `The import failed: ${result.error}`}
      </p>
      <div className="flex gap-2">
        {ok && <Link to="/leads?ordering=-created_at" className="btn-quiet">View leads</Link>}
        <button className="btn-quiet" onClick={onDone}>Dismiss</button>
      </div>
    </div>
  )
}
