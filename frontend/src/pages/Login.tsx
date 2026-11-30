import { useEffect, useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { apiGet, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { Logo } from '../components/Layout'
import { ErrorNote } from '../components/ui'

const DEMO_ROLES: Record<string, { label: string; note: string }> = {
  manager: { label: 'Sales manager', note: 'Works leads, moves deals, adds notes' },
  admin: { label: 'Admin', note: 'Also edits pipeline stages and rules' },
}

export default function Login() {
  const { user, login, demoLogin } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [demo, setDemo] = useState<string[]>([])

  useEffect(() => {
    apiGet<{ enabled: boolean; roles: string[] }>('/auth/demo-login/')
      .then((r) => setDemo(r.enabled ? r.roles : []))
      .catch(() => setDemo([]))
  }, [])

  if (user) return <Navigate to="/" replace />

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (e) {
      setError(errorMessage(e, 'Could not sign in. Check the email and password.'))
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    run(() => login(email, password))
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden bg-spruce px-14 py-12 text-sheet lg:flex lg:flex-col">
        <Logo light />
        <div className="my-auto max-w-lg">
          <h1 className="text-[3.4rem] font-semibold leading-[1.02]">
            Every lead in one place, answered on time.
          </h1>
          <p className="mt-6 max-w-md text-lg text-sheet/75">
            Website forms, API calls, webhooks and spreadsheets land in a single pipeline. Duplicates are
            caught, the team is notified in the background, and every lead keeps its full history.
          </p>
        </div>
        <FlowIllustration />
      </section>

      <section className="flex items-center justify-center px-5 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-10 lg:hidden">
            <Logo />
          </div>
          <h2 className="text-2xl font-semibold">Sign in</h2>

          {demo.length > 0 && (
            <div className="mt-6">
              <p className="text-sm text-muted">Try the demo without an account:</p>
              <div className="mt-3 grid gap-2">
                {demo.map((role) => (
                  <button
                    key={role}
                    className="group flex items-center justify-between rounded-xl border border-line-strong bg-sheet px-4 py-3 text-left transition-colors hover:border-spruce"
                    onClick={() => run(() => demoLogin(role))}
                    disabled={busy}
                  >
                    <span>
                      <span className="block font-medium">{DEMO_ROLES[role]?.label ?? role}</span>
                      <span className="block text-sm text-muted">{DEMO_ROLES[role]?.note}</span>
                    </span>
                    <span className="text-sm font-medium text-spruce-600 group-hover:text-spruce">Open</span>
                  </button>
                ))}
              </div>
              <div className="my-7 flex items-center gap-3 text-xs text-faint">
                <span className="h-px flex-1 bg-line" /> or with email <span className="h-px flex-1 bg-line" />
              </div>
            </div>
          )}

          <form onSubmit={submit} className={`grid gap-4 ${demo.length ? '' : 'mt-6'}`}>
            <div>
              <label className="label" htmlFor="email">Email</label>
              <input id="email" type="email" className="field" autoComplete="email" required
                value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="password">Password</label>
              <input id="password" type="password" className="field" autoComplete="current-password" required
                value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            {error && <ErrorNote>{error}</ErrorNote>}
            <button className="btn-primary mt-1 py-2.5" disabled={busy}>
              {busy ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </div>
      </section>
    </div>
  )
}

/** Channels flowing into one pipeline line: the product's idea in one picture. */
function FlowIllustration() {
  const channels = ['Website form', 'Webhook', 'REST API', 'CSV import']
  return (
    <svg viewBox="0 0 520 170" className="w-full max-w-xl text-sheet" role="img" aria-label="Four lead channels merging into one pipeline">
      {channels.map((label, i) => {
        const y = 22 + i * 40
        return (
          <g key={label}>
            <text x="0" y={y + 4} fill="currentColor" opacity="0.7" fontSize="13" fontFamily="Instrument Sans">{label}</text>
            <path d={`M110 ${y} C 200 ${y}, 200 85, 290 85`} stroke="currentColor" strokeOpacity="0.35" strokeWidth="1.5" fill="none" />
            <circle cx="110" cy={y} r="3" fill="currentColor" opacity="0.6" />
          </g>
        )
      })}
      <path d="M290 85 H 505" stroke="#E3A030" strokeWidth="3" strokeLinecap="round" />
      {['New', 'Contacted', 'Qualified', 'Won'].map((stage, i) => (
        <g key={stage}>
          <circle cx={310 + i * 62} cy="85" r="6" fill="#16352E" stroke="#E3A030" strokeWidth="2.5" />
          <text x={310 + i * 62} y="112" textAnchor="middle" fill="currentColor" opacity="0.75" fontSize="12" fontFamily="Instrument Sans">{stage}</text>
        </g>
      ))}
    </svg>
  )
}
