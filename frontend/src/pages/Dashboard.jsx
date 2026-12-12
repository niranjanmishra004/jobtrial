import { Link } from 'react-router-dom'
import {
  Bookmark, Database, LayoutDashboard, MessageCircle, Send, Trophy, XCircle,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { STATUSES } from '../lib/constants'

export default function Dashboard() {
  const { user, data } = useAuth()
  const apps = data.applications
  const counts = Object.fromEntries(STATUSES.map((s) => [s.key, apps.filter((a) => a.status === s.key).length]))

  // Greet by the name on the profile (falls back to the account name).
  const displayName = (data.profile?.name || '').trim() || (user.name || '').trim()
  const firstName = displayName.split(/\s+/)[0] || 'there'
  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'

  const parts = []
  if (counts.applied) parts.push(`${counts.applied} applied`)
  if (counts.interviewing) parts.push(`${counts.interviewing} in interview`)
  if (counts.offer) parts.push(`${counts.offer} offer${counts.offer === 1 ? '' : 's'}`)
  if (counts.rejected) parts.push(`${counts.rejected} rejected`)
  if (counts.saved) parts.push(`${counts.saved} saved`)

  const statusCards = [
    { key: 'all', label: 'Total applications', value: apps.length, icon: Database, tone: '' },
    { key: 'saved', label: 'Saved', value: counts.saved, icon: Bookmark, tone: '' },
    { key: 'applied', label: 'Applied', value: counts.applied, icon: Send, tone: 'teal' },
    { key: 'interviewing', label: 'Interviewing', value: counts.interviewing, icon: MessageCircle, tone: 'amber' },
    { key: 'offer', label: 'Offers', value: counts.offer, icon: Trophy, tone: 'green' },
    { key: 'rejected', label: 'Rejected', value: counts.rejected, icon: XCircle, tone: 'rose' },
  ]

  return (
    <>
      <section className="panel">
        <div className="panel-body" style={{ display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap' }}>
          <div style={{ flex: 1, minWidth: '240px' }}>
            <h2 style={{ margin: '0 0 8px', fontSize: '37px' }}>{greeting}, {firstName}</h2>
            <p className="muted" style={{ margin: 0, fontSize: '17.5px' }}>
              {apps.length > 0
                ? <>You have applied to <b>{counts.applied}</b> {counts.applied === 1 ? 'job' : 'jobs'} so far — {parts.join(' · ')}.</>
                : 'No applications yet — save or apply to a job from Find Jobs and its status will show up here.'}
            </p>
          </div>
        </div>
      </section>

      <div>
        <div className="section-title" style={{ marginBottom: '12px', fontSize: '13px' }}><LayoutDashboard /> Application status</div>
        <div className="kpi-grid dash-grid">
          {statusCards.map(({ key, label, value, icon: Icon, tone }) => (
            <Link key={key} className="kpi dash-kpi" style={{ textDecoration: 'none' }} to={key === 'all' ? '/tracker' : `/tracker?status=${key}`}>
              <span className={`kpi-icon ${tone}`}><Icon /></span>
              <div><div className="kpi-value">{value}</div><div className="kpi-label">{label}</div></div>
            </Link>
          ))}
        </div>
      </div>
    </>
  )
}
