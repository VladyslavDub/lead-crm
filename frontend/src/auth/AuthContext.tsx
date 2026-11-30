import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { ApiError, apiGet, apiPost, fetchCsrf } from '../api/client'
import type { User } from '../api/types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  demoLogin: (role: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetchCsrf()
      .then(() => apiGet<User>('/auth/me/'))
      .then(setUser)
      .catch((error) => {
        if (!(error instanceof ApiError)) console.error(error)
      })
      .finally(() => setLoading(false))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    setUser(await apiPost<User>('/auth/login/', { email, password }))
    await fetchCsrf() // Django rotates the CSRF token on login.
  }, [])

  const demoLogin = useCallback(async (role: string) => {
    setUser(await apiPost<User>('/auth/demo-login/', { role }))
    await fetchCsrf()
  }, [])

  const logout = useCallback(async () => {
    await apiPost('/auth/logout/')
    setUser(null)
    await fetchCsrf()
  }, [])

  return (
    <AuthContext.Provider value={{ user, loading, login, demoLogin, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
