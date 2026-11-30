import { Link } from 'react-router-dom'
import type { Activity, ActivityType } from '../api/types'
import { formatDateTime, relativeDay } from '../lib/format'

const TYPE_LABEL: Record<ActivityType, string> = {
  created: 'Lead created',
  updated: 'Details updated',
  stage_changed: 'Stage changed',
  note: 'Note',
  assigned: 'Owner changed',
  follow_up: 'Follow-up',
  notification: 'Notification sent',
  duplicate: 'Repeat submission',
}

const TYPE_DOT: Record<ActivityType, string> = {
  created: 'bg-spruce',
  updated: 'bg-line-strong',
  stage_changed: 'bg-stage-qualified',
  note: 'bg-sheet border-2 border-spruce-600',
  assigned: 'bg-stage-contacted',
  follow_up: 'bg-marigold',
  notification: 'bg-stage-new',
  duplicate: 'bg-brick',
}

/** Compact one-line entry, used in the dashboard feed. */
export function ActivityLine({ activity, lead }: { activity: Activity; lead: { id: number; name: string } }) {
  return (
    <li className="flex gap-3 border-b border-line py-3 last:border-b-0 md:[&:nth-last-child(2)]:border-b-0">
      <span className={`mt-1.5 size-2.5 shrink-0 rounded-full ${TYPE_DOT[activity.type]}`} aria-hidden="true" />
      <span className="min-w-0 text-sm">
        <Link to={`/leads/${lead.id}`} className="font-medium hover:underline">{lead.name}</Link>
        <span className="text-muted">: {activity.message}</span>
        <span className="block text-xs text-faint">
          {relativeDay(activity.created_at)}
          {activity.actor_name ? `, by ${activity.actor_name}` : ''}
        </span>
      </span>
    </li>
  )
}

/** Full vertical timeline for the lead card. */
export function Timeline({ items }: { items: Activity[] }) {
  return (
    <ol className="relative">
      {items.map((a, index) => (
        <li key={a.id} className="relative grid grid-cols-[20px_1fr] gap-3 pb-5 last:pb-0">
          {index < items.length - 1 && (
            <span className="absolute left-[9px] top-4 h-full w-px bg-line" aria-hidden="true" />
          )}
          <span className={`relative z-10 mt-1 size-[11px] justify-self-center rounded-full ${TYPE_DOT[a.type]}`} aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-sm">
              <span className="font-medium">{TYPE_LABEL[a.type]}</span>
              <span className="text-faint">
                {' '}
                <time dateTime={a.created_at} title={formatDateTime(a.created_at)}>{formatDateTime(a.created_at)}</time>
                {a.actor_name ? `, ${a.actor_name}` : ''}
              </span>
            </p>
            {a.type === 'note' ? (
              <p className="mt-1.5 whitespace-pre-line rounded-lg bg-paper px-3 py-2 text-[15px] leading-relaxed">{a.message}</p>
            ) : (
              <p className="mt-0.5 text-sm text-muted">{a.message}</p>
            )}
            {a.type === 'duplicate' && isSubmitted(a.meta.submitted) && (
              <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 rounded-lg border border-line px-3 py-2 text-xs text-muted">
                {Object.entries(a.meta.submitted)
                  .filter(([, v]) => v)
                  .map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="capitalize">{k}</dt>
                      <dd className="truncate text-ink">{v}</dd>
                    </div>
                  ))}
              </dl>
            )}
          </div>
        </li>
      ))}
    </ol>
  )
}

function isSubmitted(value: unknown): value is Record<string, string> {
  return typeof value === 'object' && value !== null
}
