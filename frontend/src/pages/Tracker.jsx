import { useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  Bookmark, CalendarDays, ChevronDown, ChevronUp, Database, Download,
  ExternalLink, Inbox, MessageCircle, Search as SearchIcon, Send,
  StickyNote, Trash2, Trophy, Upload, XCircle,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { STATUSES } from '../lib/constants'
import { safeExternalUrl } from '../lib/urls'

const fmt = (iso) => new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
const STATUS_ICON = { saved: Bookmark, applied: Send, interviewing: MessageCircle, offer: Trophy, rejected: XCircle }
const STATUS_TONE = { saved: '', applied: 'teal', interviewing: 'amber', offer: 'green', rejected: 'rose' }
const STAGES = ['saved', 'applied', 'interviewing', 'offer']

function ago(iso) {
  if (!iso) return ''
  const days = Math.floor((Date.now() - new Date(iso)) / 86400000)
  return days <= 0 ? 'today' : days === 1 ? 'yesterday' : `${days} days ago`
}

// Furthest stage this application has actually reached (from its status history).
function stageIndex(a) {
  let idx = Math.max(0, STAGES.indexOf(a.status))
  for (const h of a.history || []) idx = Math.max(idx, STAGES.indexOf(h.status))
  return idx
}

function Pipeline({ a }) {
  const current = stageIndex(a)
  const rejected = a.status === 'rejected'
  return (
    <ol className={`pipeline ${rejected ? 'rejected' : ''}`} aria-label={`Application stage: ${a.status}`}>
      {STAGES.map((key, i) => {
        const state = rejected ? 'todo' : i < current ? 'done' : i === current ? 'current' : 'todo'
        return (
          <li key={key} className={`pipe-step ${state}`}>
            <span className="pipe-dot" />
            <span className="pipe-label">{STATUSES.find((s) => s.key === key)?.label}</span>
          </li>
        )
      })}
      {rejected && (
        <li className="pipe-step rejected-step">
          <span className="pipe-dot" />
          <span className="pipe-label">Rejected</span>
        </li>
      )}
    </ol>
  )
}

export default function Tracker() {
  const { data, user, updateApplication, removeApplication, replaceData } = useAuth()
  const [searchParams] = useSearchParams()
  const initialStatus = searchParams.get('status')
  const [filter, setFilter] = useState(STATUSES.some((s) => s.key === initialStatus) ? initialStatus : 'all')
  const [open, setOpen] = useState(null)
  const [msg, setMsg] = useState('')
  const fileRef = useRef(null)
  const apps = data.applications
  const counts = Object.fromEntries(STATUSES.map((s) => [s.key, apps.filter((a) => a.status === s.key).length]))
  const shown = filter === 'all' ? apps : apps.filter((a) => a.status === filter)

  function exportBackup() {
    const blob = new Blob([JSON.stringify({ app: 'jobtrail', version: 1, data }, null, 2)], { type: 'application/json' })
    const safeName = user.name.replace(/[^a-z0-9_-]+/gi, '_').replace(/^_+|_+$/g, '') || 'user'
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `jobtrail-backup-${safeName}.json` })
    a.click()
    URL.revokeObjectURL(a.href)
  }

  async function importBackup(file) {
    try {
      if (file.size > 5 * 1024 * 1024) throw new Error('too large')
      const parsed = JSON.parse(await file.text())
      if (parsed.app !== 'jobtrail' || !Array.isArray(parsed.data?.applications)) throw new Error()
      if (!window.confirm('This replaces your current profile, preferences and applications with the backup. Continue?')) return
      replaceData(parsed.data)
      setMsg('Backup restored.')
    } catch {
      setMsg('That file is not a valid JobTrail backup.')
    }
    fileRef.current.value = ''
  }

  return (
    <>
      <div className="kpi-grid">
        <button className={`kpi ${filter === 'all' ? 'active' : ''}`} onClick={() => setFilter('all')}>
          <span className="kpi-icon"><Database /></span>
          <div><div className="kpi-value">{apps.length}</div><div className="kpi-label">All applications</div></div>
        </button>
        {STATUSES.filter((s) => s.key !== 'saved').map((s) => {
          const Icon = STATUS_ICON[s.key]
          return (
            <button key={s.key} className={`kpi ${filter === s.key ? 'active' : ''}`} onClick={() => setFilter(filter === s.key ? 'all' : s.key)}>
              <span className={`kpi-icon ${STATUS_TONE[s.key]}`}><Icon /></span>
              <div><div className="kpi-value">{counts[s.key]}</div><div className="kpi-label">{s.label}</div></div>
            </button>
          )
        })}
      </div>

      <section className="panel">
        <div className="panel-head">
          <span className="panel-icon teal"><Bookmark /></span>
          <div>
            <div className="panel-title">Applications</div>
            <div className="panel-sub">
              {apps.length} tracked · {shown.length} shown
              {filter !== 'all' ? ` · filtered by ${STATUSES.find((s) => s.key === filter)?.label}` : ''}
            </div>
          </div>
        </div>
        <div className="panel-body">
          {apps.length === 0 ? (
            <div className="empty-state">
              <span className="empty-icon"><Inbox /></span>
              <div>
                <b>No applications yet</b>
                <p>Jobs you save or apply to from Find Jobs will appear here with their live status.</p>
              </div>
              <Link className="btn primary" to="/search"><SearchIcon /> Find jobs</Link>
            </div>
          ) : shown.length === 0 ? (
            <div className="empty-state">
              <span className="empty-icon"><Inbox /></span>
              <div>
                <b>No applications with status “{STATUSES.find((s) => s.key === filter)?.label}”</b>
                <p>Try another status filter.</p>
              </div>
              <button className="btn" onClick={() => setFilter('all')}>Show all</button>
            </div>
          ) : (
            <div className="stack">
              {shown.map((a) => {
                const postingUrl = safeExternalUrl(a.url)
                return (
                <article key={a.id} className="app-card">
                  <div className="app-top">
                    <div>
                      <h3 className="app-title">{a.title}</h3>
                      <p className="muted small">{a.company}{a.location ? ` · ${a.location}` : ''}</p>
                    </div>
                    <select className={`status-pill ${a.status}`} value={a.status} onChange={(e) => updateApplication(a.id, { status: e.target.value })} aria-label="Application status">
                      {STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                    </select>
                  </div>

                  <Pipeline a={a} />

                  <div className="row app-meta">
                    <span className="badge"><CalendarDays /> Added {fmt(a.createdAt)}</span>
                    <span className="badge">Updated {fmt(a.updatedAt)} ({ago(a.updatedAt)})</span>
                    {a.source && <span className="badge">{a.source}</span>}
                    {a.notes && <span className="badge info"><StickyNote /> Has notes</span>}
                  </div>

                  <div className="row">
                    {postingUrl && <a className="btn sm" href={postingUrl} target="_blank" rel="noreferrer noopener">Open posting <ExternalLink /></a>}
                    <button className="btn ghost sm" onClick={() => setOpen(open === a.id ? null : a.id)}>
                      <StickyNote /> {open === a.id ? 'Hide details' : 'Notes & history'} {open === a.id ? <ChevronUp /> : <ChevronDown />}
                    </button>
                    <button className="btn ghost danger sm" onClick={() => window.confirm('Remove this application?') && removeApplication(a.id)}><Trash2 /> Remove</button>
                  </div>
                  {open === a.id && (
                    <div className="stack" style={{ paddingTop: '.4rem', borderTop: '1px solid var(--line-soft)' }}>
                      <textarea rows={3} placeholder="Notes: recruiter name, interview dates, salary discussed…" value={a.notes} onChange={(e) => updateApplication(a.id, { notes: e.target.value })} />
                      <ol className="timeline">
                        {(a.history || []).map((h, i) => <li key={i}><b>{STATUSES.find((s) => s.key === h.status)?.label}</b> · {fmt(h.at)}</li>)}
                      </ol>
                    </div>
                  )}
                </article>
                )
              })}
            </div>
          )}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <span className="panel-icon amber"><Database /></span>
          <div><div className="panel-title">Backup your data</div><div className="panel-sub">Everything lives in this browser — export regularly or move to another device.</div></div>
        </div>
        <div className="panel-body">
          {msg && <div className="notice success" role="status">{msg}</div>}
          <div className="row">
            <button className="btn" onClick={exportBackup}><Download /> Export backup</button>
            <button className="btn" onClick={() => fileRef.current.click()}><Upload /> Import backup</button>
            <input ref={fileRef} type="file" accept="application/json" hidden onChange={(e) => e.target.files[0] && importBackup(e.target.files[0])} />
          </div>
        </div>
      </section>
    </>
  )
}
