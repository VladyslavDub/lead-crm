import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { BoltIcon, CloseIcon, ImportIcon, LeadsIcon, MenuIcon, PipelineIcon, PlugIcon, TodayIcon } from './Icons'
import { Avatar } from './ui'

const NAV = [
  { to: '/', label: 'Today', icon: TodayIcon, end: true },
  { to: '/leads', label: 'Leads', icon: LeadsIcon },
  { to: '/pipeline', label: 'Pipeline', icon: PipelineIcon },
  { to: '/import', label: 'Import CSV', icon: ImportIcon },
  { to: '/automations', label: 'Automations', icon: BoltIcon },
  { to: '/integrations', label: 'Integrations', icon: PlugIcon },
]

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className={`flex items-center gap-2.5 font-display text-xl font-semibold ${light ? 'text-sheet' : 'text-spruce'}`}>
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill={light ? '#EEF1EC' : '#16352E'} />
        <path d="M8 22h16" stroke="#E3A030" strokeWidth="3" strokeLinecap="round" />
        <path d="M8 10v12" stroke={light ? '#16352E' : '#EEF1EC'} strokeWidth="3" strokeLinecap="round" />
      </svg>
      Leadline
    </span>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const [lastPath, setLastPath] = useState(location.pathname)
  if (lastPath !== location.pathname) {
    // Close the mobile menu after navigation.
    setLastPath(location.pathname)
    setOpen(false)
  }

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[236px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 btn-primary">
        Skip to content
      </a>
      <div className="flex items-center justify-between border-b border-line bg-spruce px-4 py-3 lg:hidden">
        <Logo light />
        <button className="text-sheet" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-label="Menu">
          {open ? <CloseIcon /> : <MenuIcon />}
        </button>
      </div>

      <aside
        className={`${open ? 'flex' : 'hidden'} flex-col bg-spruce px-4 pb-5 pt-6 text-sheet lg:sticky lg:top-0 lg:flex lg:h-screen`}
      >
        <div className="mb-8 hidden px-2 lg:block">
          <Logo light />
        </div>
        <nav className="flex flex-col gap-0.5" aria-label="Main">
          {NAV.map(({ to, label, icon: NavIcon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-[15px] transition-colors ${
                  isActive ? 'bg-sheet/12 font-medium text-sheet' : 'text-sheet/70 hover:bg-sheet/6 hover:text-sheet'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <NavIcon className={isActive ? 'text-marigold' : ''} />
                  {label}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        {user && (
          <div className="mt-auto flex items-center gap-3 border-t border-sheet/15 px-2 pt-4">
            <Avatar name={user.display_name} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{user.display_name}</p>
              <p className="text-xs text-sheet/60">{user.is_admin ? 'Admin' : 'Manager'}</p>
            </div>
            <button className="text-xs text-sheet/70 underline-offset-2 hover:text-sheet hover:underline" onClick={logout}>
              Log out
            </button>
          </div>
        )}
      </aside>

      <main id="main" className="min-w-0 px-4 py-6 sm:px-6 lg:px-10 lg:py-9">
        <div className="mx-auto max-w-[1240px]">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
