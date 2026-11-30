const dateFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' })
const dateTimeFormat = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})
const timeFormat = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' })

export const formatDate = (iso: string) => dateFormat.format(new Date(iso))
export const formatDateTime = (iso: string) => dateTimeFormat.format(new Date(iso))

function startOfDay(date: Date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate())
}

/** "today 14:30", "yesterday 09:10", "in 3 days", "4 days ago". */
export function relativeDay(iso: string): string {
  const date = new Date(iso)
  const days = Math.round((startOfDay(date).getTime() - startOfDay(new Date()).getTime()) / 86_400_000)
  if (days === 0) return `today ${timeFormat.format(date)}`
  if (days === -1) return `yesterday ${timeFormat.format(date)}`
  if (days === 1) return `tomorrow ${timeFormat.format(date)}`
  if (days < 0) return `${-days} days ago`
  return `in ${days} days`
}

/** Next-contact state of an open lead: overdue, today or upcoming. */
export function contactState(iso: string | null): 'overdue' | 'today' | 'upcoming' | null {
  if (!iso) return null
  const date = new Date(iso)
  const today = startOfDay(new Date()).getTime()
  const day = startOfDay(date).getTime()
  if (day < today) return 'overdue'
  if (day === today) return date.getTime() < Date.now() ? 'overdue' : 'today'
  return 'upcoming'
}

export function toLocalInput(iso: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function plural(count: number, one: string, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`
}

export function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')
}
