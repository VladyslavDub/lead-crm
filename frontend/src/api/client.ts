const API_URL = import.meta.env.VITE_API_URL ?? '/api'

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`))
  return match ? decodeURIComponent(match[1]) : null
}

export class ApiError extends Error {
  status: number
  data: unknown

  constructor(status: number, data: unknown) {
    super(`Request failed: ${status}`)
    this.status = status
    this.data = data
  }
}

/** A readable message from a DRF error body: "detail", or the first field error. */
export function errorMessage(error: unknown, fallback = 'Something went wrong. Try again.'): string {
  if (!(error instanceof ApiError)) return fallback
  const data = error.data as Record<string, unknown> | null
  if (!data) return fallback
  if (typeof data.detail === 'string') return data.detail
  for (const [field, value] of Object.entries(data)) {
    const text = Array.isArray(value) ? value[0] : value
    if (typeof text === 'string') return field === 'non_field_errors' ? text : `${field}: ${text}`
  }
  return fallback
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method ?? 'GET').toUpperCase()
  const headers: Record<string, string> = {}
  if (!(options.body instanceof FormData)) headers['Content-Type'] = 'application/json'
  if (method !== 'GET' && method !== 'HEAD') {
    const csrf = getCookie('csrftoken')
    if (csrf) headers['X-CSRFToken'] = csrf
  }

  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    credentials: 'include',
    headers: { ...headers, ...(options.headers as Record<string, string>) },
  })

  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(response.status, data)
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

const send = (method: string) => <T>(path: string, body?: unknown) =>
  apiRequest<T>(path, {
    method,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  })

export const apiGet = <T>(path: string) => apiRequest<T>(path)
export const apiPost = send('POST')
export const apiPatch = send('PATCH')
export const apiDelete = send('DELETE')

export function fetchCsrf() {
  return apiGet<unknown>('/auth/csrf/')
}

export function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}
