import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  CalendarDays, KanbanSquare, LayoutDashboard, LogOut, Search as SearchIcon,
  Sprout, UserRound,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import HeroArt from './HeroArt'
import ThemeToggle from './ThemeToggle'

const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/profile', label: 'Profile', icon: UserRound },
  { to: '/search', label: 'Find Jobs', icon: SearchIcon },
  { to: '/tracker', label: 'Tracker', icon: KanbanSquare },
]

const PAGES = {
  '/dashboard': { title: 'Dashboard', sub: 'Your applications, statuses and progress at a glance.' },
  '/profile': { title: 'Your Profile', sub: 'Manage your profile, track your progress and find your next opportunity.' },
  '/search': { title: 'Find Jobs', sub: 'Discover remote openings that match your profile.' },
  '/tracker': { title: 'Application Tracker', sub: 'Keep every application moving towards your next opportunity.' },
}

export default function DashboardLayout() {
  const { user, data, logout, update } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [query, setQuery] = useState('')
  const page = PAGES[pathname] || { title: 'Overview', sub: 'Your job search at a glance.' }
  const open = data.applications.filter((a) => ['applied', 'interviewing'].includes(a.status)).length
  // Live system clock (date + time), refreshed every second.
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(t)
  }, [])
  const today = `${now.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })} · ${now.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}`
  const initial = (user.name || '?').trim()[0]?.toUpperCase() || '?'

  function quickSearch(e) {
    e.preventDefault()
    if (!query.trim()) return
    update((d) => ({ prefs: { ...d.prefs, role: query.trim(), roleManual: true } }))
    navigate('/search')
    setQuery('')
  }

  return (
    <div className="dash-shell">
      <aside className="sidebar">
        <NavLink to="/" className="sidebar-brand">
          <img className="brand-logo" src="/logo-mark.png" alt="JobTrail logo" />
          <span className="brand-name">JobTrail</span>
        </NavLink>

        <span className="side-label">Workspace</span>
        <nav className="side-nav">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `side-link ${isActive ? 'active' : ''}`}>
              <Icon />
              <span className="label">{label}</span>
              {to === '/tracker' && open > 0 && <span className="side-badge">{open}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="side-foot">
          <div className="motivation">
            <Sprout />
            <div><b>You're on the right track!</b><span>Keep going, you're doing great.</span></div>
          </div>
          <button className="btn ghost logout-btn" onClick={logout}><LogOut /> Log out</button>
        </div>
      </aside>

      <div className="dash-main">
        <header className="topbar">
          <form className="global-search" onSubmit={quickSearch}>
            <SearchIcon />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search jobs, skills…" aria-label="Search jobs or skills" />
          </form>
          <div className="topbar-actions">
            <ThemeToggle />
            <span className="today-chip"><CalendarDays /> {today}</span>
            <span className="avatar" title={user.name}>{initial}</span>
          </div>
        </header>

        <main className="dash-content">
          <section className="hero">
            <div className="hero-copy">
              <h1>{page.title}</h1>
              <p>{page.sub}</p>
              <div className="hero-underline" />
            </div>
            <HeroArt />
          </section>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
