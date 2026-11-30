import { useCallback, useEffect, useRef, useState } from 'react'
import { apiGet, errorMessage } from '../api/client'

/** GET `path` (null = skip) and keep {data, error, loading}; `reload` re-fetches. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(path !== null)
  const latest = useRef(path)

  const load = useCallback(async () => {
    if (path === null) return
    latest.current = path
    setLoading(true)
    try {
      const result = await apiGet<T>(path)
      if (latest.current === path) {
        setData(result)
        setError(null)
      }
    } catch (e) {
      if (latest.current === path) setError(errorMessage(e))
    } finally {
      if (latest.current === path) setLoading(false)
    }
  }, [path])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load()
  }, [load])

  return { data, error, loading, reload: load, setData }
}
