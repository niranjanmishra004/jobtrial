import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowUpDown, Bookmark, BriefcaseBusiness, CheckCircle2, FileUp, Filter, Globe2,
  Info, Lightbulb, Loader2, MapPin, Plus, Radio, Search as SearchIcon,
  SlidersHorizontal, Sparkles, Target, TriangleAlert, X,
} from 'lucide-react'
import JobCard from '../components/JobCard'
import { useAuth } from '../context/AuthContext'
import { searchJobs, suggestRoles } from '../lib/api'
import { ROLE_TITLES, profileStamp } from '../lib/constants'

export default function Search() {
  const { data, update, trackJob, addManualApplication, removeApplication } = useAuth()
  const [prefs, setPrefs] = useState(data.prefs)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [source, setSource] = useState('all')
  const [sort, setSort] = useState('match')
  const [roles, setRoles] = useState([])
  const [showAdd, setShowAdd] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [suggestOpen, setSuggestOpen] = useState(false)
  const [addedMsg, setAddedMsg] = useState('')
  const [hiddenIds, setHiddenIds] = useState([])
  const didInit = useRef(false)
  const searchSeq = useRef(0)

  const set = (k, v) => setPrefs((p) => ({ ...p, [k]: v }))
  const trackedById = useMemo(() => Object.fromEntries(data.applications.filter((a) => a.jobId).map((a) => [a.jobId, a])), [data.applications])

  // Live search: called on load and whenever preferences change (debounced below).
  const search = useCallback(async (usePrefs) => {
    const seq = ++searchSeq.current
    setError('')
    setLoading(true)
    update({ prefs: usePrefs })
    try {
      const result = await searchJobs({
        profile: { skills: data.profile?.skills || [], experience_years: data.profile?.experienceYears || 0 },
        prefs: {
          role: usePrefs.role, min_exp: usePrefs.minExp, max_exp: usePrefs.maxExp,
          min_salary: usePrefs.minSalary, currency: usePrefs.currency, location: usePrefs.location,
          remote_only: usePrefs.remoteOnly, open_to_my_region: usePrefs.openToMyRegion,
        },
      })
      if (searchSeq.current !== seq) return // a newer search superseded this one
      setResult(result)
      setSource('all')
    } catch (err) {
      if (searchSeq.current === seq) setError(err.message)
    } finally {
      if (searchSeq.current === seq) setLoading(false)
    }
  }, [data.profile?.skills, data.profile?.experienceYears, update])

  useEffect(() => {
    if (!didInit.current) {
      didInit.current = true
      search(prefs)
      return
    }
    const timer = setTimeout(() => search(prefs), 700)
    return () => clearTimeout(timer)
  }, [prefs, search])

  // Exact job titles derived from the user's resume (skills + summary/experience text).
  useEffect(() => {
    const saved = data.profile?.suggestedRoles || []
    const skills = data.profile?.skills || []
    if (!skills.length) {
      setRoles(saved)
      return
    }
    const text = `${data.profile?.summary || ''} ${(data.profile?.experience || []).join(' ')}`
    let alive = true
    suggestRoles(skills, text)
      .then((r) => {
        const derived = r.roles || []
        if (alive) setRoles(derived.length ? derived.slice(0, 8) : saved)
      })
      .catch(() => alive && setRoles(saved))
    return () => { alive = false }
  }, [data.profile?.skills, data.profile?.summary, data.profile?.experience, data.profile?.suggestedRoles])

  // The resume is the source of truth: if preferences were saved against an older
  // profile (or none), reset role + narrowing filters so nothing stale leaks through.
  useEffect(() => {
    if (!data.profile || prefs.roleManual || !roles.length) return
    const stamp = profileStamp(data.profile)
    const stale = prefs.profileStamp !== stamp
    if (!stale && prefs.role === roles[0]) return
    setPrefs((p) => (stale
      ? { ...p, role: roles[0], minExp: '', maxExp: '', minSalary: '', roleManual: false, profileStamp: stamp }
      : { ...p, role: roles[0] }))
  }, [roles, prefs.role, prefs.roleManual, prefs.profileStamp, data.profile])

  // "Apply" opens the posting in a new tab and records the real status as Applied;
  // "Save" records it as Saved. Both appear immediately in the Tracker.
  const onApply = (job, saveOnly) => trackJob(job, saveOnly ? 'saved' : 'applied')

  // Experience slider: 0 = any experience (no upper limit), otherwise jobs requiring up to N years.
  const expYears = Number(prefs.maxExp || 0)
  const fmtExp = (v) => `${Math.round(v * 10) / 10}`

  // User-added jobs: saved through the same tracker store, shown at the top of results.
  function addJob(e) {
    e.preventDefault()
    const title = newTitle.trim()
    if (!title) return
    addManualApplication({ title, company: '', location: '', url: '', status: 'saved' })
    setNewTitle('')
    setShowAdd(false)
    setAddedMsg(`“${title}” added — it is listed here and in your Tracker.`)
  }

  // Delete: tracked jobs are removed from the Tracker; untracked listings are hidden for this session.
  function deleteJob(job) {
    const tracked = trackedById[job.id]
    if (tracked) removeApplication(tracked.id)
    else if (job._manualAppId) removeApplication(job._manualAppId)
    else setHiddenIds((ids) => [...ids, job.id])
  }

  const manualJobs = useMemo(
    () => data.applications.filter((a) => a.source === 'manual').map((a) => ({
      id: a.id, _manual: true, _manualAppId: a.id, source: 'Added by you', title: a.title, company: a.company || '',
      location: a.location || '', url: a.url || '', posted_at: a.createdAt,
      salary_min: null, salary_max: null, currency: 'USD', tags: [],
      snippet: a.notes || '', matched_skills: [], exp_required: null,
      region_restricted: false, score: null,
    })),
    [data.applications],
  )

  // Type-ahead suggestions for the Add-a-job title: skill-derived roles + known titles + your own adds.
  const suggestions = useMemo(() => {
    const q = newTitle.trim().toLowerCase()
    if (!q) return []
    const pool = [...new Set([...roles, ...ROLE_TITLES, ...manualJobs.map((j) => j.title)])]
    return pool
      .filter((t) => t.toLowerCase().includes(q))
      .sort((a, b) => Number(b.toLowerCase().startsWith(q)) - Number(a.toLowerCase().startsWith(q)))
      .slice(0, 6)
  }, [newTitle, roles, manualJobs])

  const jobs = useMemo(() => {
    let list = (result?.jobs || []).filter((j) => !hiddenIds.includes(j.id))
    if (source !== 'all') list = list.filter((j) => j.source === source)
    if (sort === 'newest') list = [...list].sort((a, b) => (b.posted_at || '').localeCompare(a.posted_at || ''))
    return list
  }, [result, source, sort, hiddenIds])

  const meta = result?.meta
  return (
    <>
      <div className="row" style={{ justifyContent: 'flex-end' }}>
        <span className="badge accent"><Radio /> {loading ? 'Searching live…' : `${result?.jobs?.length || 0} live openings`}</span>
      </div>

      <div className="kpi-grid">
        <div className="kpi"><span className="kpi-icon"><Target /></span><div><div className="kpi-value kpi-text">{prefs.role || 'Any role'}</div><div className="kpi-label">Target role</div></div></div>
        <div className="kpi"><span className="kpi-icon green"><Sparkles /></span><div><div className="kpi-value">{data.profile?.skills?.length || 0}</div><div className="kpi-label">Skills used for matching</div></div></div>
        <div className="kpi"><span className="kpi-icon amber"><MapPin /></span><div><div className="kpi-value kpi-text">{prefs.remoteOnly ? 'Remote' : 'Any'}</div><div className="kpi-label">Work mode</div></div></div>
      </div>

      <section className="panel">
        <div className="panel-head">
          <span className="panel-icon teal"><Sparkles /></span>
          <div><div className="panel-title">Exact roles for your skills</div><div className="panel-sub">Click a role to load matching openings instantly</div></div>
          <span className="spacer" />
          <button className="btn primary sm" onClick={() => setShowAdd((v) => !v)}><Plus /> Add a job</button>
        </div>
        <div className="panel-body">
          {(roles.length > 0 || manualJobs.length > 0) ? (
            <div className="chips">
              {roles.map((role) => (
                <button key={role} className={`chip ${prefs.role === role ? 'auto' : ''}`} onClick={() => setPrefs((p) => ({ ...p, role, roleManual: true }))}>
                  <SearchIcon /> {role}
                </button>
              ))}
              {manualJobs.map((j) => (
                <span key={j.id} className={`chip ${prefs.role === j.title ? 'auto' : ''}`}>
                  <button type="button" className="chip-main" title={`Search openings for ${j.title}`} onClick={() => setPrefs((p) => ({ ...p, role: j.title, roleManual: true }))}>
                    <Bookmark /> {j.title}
                  </button>
                  <button type="button" aria-label={`Remove ${j.title}`} title="Remove this job" onClick={() => deleteJob(j)}><X /></button>
                </span>
              ))}
            </div>
          ) : (
            <p className="muted small">Add skills in your profile to see exact role suggestions here — or add a job manually.</p>
          )}
          {showAdd && (
            <form onSubmit={addJob} style={{ display: 'grid', gap: '12px', borderTop: '1px solid var(--line-soft)', paddingTop: '16px' }}>
              <label className="field" style={{ maxWidth: '420px' }}>
                <span className="field-label">Job title</span>
                <span className="suggest-wrap">
                  <input
                    value={newTitle}
                    onChange={(e) => { setNewTitle(e.target.value); setSuggestOpen(true) }}
                    onFocus={() => setSuggestOpen(true)}
                    onBlur={() => setTimeout(() => setSuggestOpen(false), 150)}
                    placeholder="Start typing a role…"
                    required
                    autoFocus
                  />
                  {suggestOpen && suggestions.length > 0 && (
                    <span className="suggest-menu" role="listbox">
                      {suggestions.map((s) => (
                        <button
                          key={s}
                          type="button"
                          className="suggest-item"
                          role="option"
                          aria-selected="false"
                          onMouseDown={(e) => { e.preventDefault(); setNewTitle(s); setSuggestOpen(false) }}
                        >
                          <SearchIcon /> {s}
                        </button>
                      ))}
                    </span>
                  )}
                </span>
              </label>
              <div className="row">
                <button className="btn primary sm" type="submit"><Plus /> Add job</button>
                <button className="btn ghost sm" type="button" onClick={() => setShowAdd(false)}>Cancel</button>
                <span className="muted small">Only the title is needed — it appears in the results below and in your Tracker as Saved.</span>
              </div>
            </form>
          )}
          {addedMsg && <div className="notice success" role="status"><CheckCircle2 /> {addedMsg}</div>}
        </div>
      </section>

      {!data.profile && (
        <div className="notice"><Lightbulb /> <span>Tip: <Link to="/profile"><FileUp size={14} /> upload your resume</Link> so jobs can be ranked by your skills.</span></div>
      )}

      <section className="panel">
        <div className="panel-head">
          <span className="panel-icon"><SlidersHorizontal /></span>
          <div><div className="panel-title">Search preferences</div><div className="panel-sub">Results refresh automatically as you edit these</div></div>
          {loading && <span className="spacer" />}
          {loading && <Loader2 className="spin" size={18} />}
        </div>
        <form className="panel-body" onSubmit={(e) => { e.preventDefault(); search(prefs) }}>
          <label className="field"><span className="field-label"><Target /> Desired job role</span><input value={prefs.role} onChange={(e) => setPrefs((p) => ({ ...p, role: e.target.value, roleManual: true }))} placeholder="e.g. Graphic Designer, DevOps Engineer" list="role-suggestions" /><datalist id="role-suggestions">{[...new Set([...roles, ...ROLE_TITLES, ...manualJobs.map((j) => j.title)])].map((r) => <option key={r} value={r} />)}</datalist></label>
          <div className="field">
            <span className="field-label"><BriefcaseBusiness /> Experience level</span>
            <div className="exp-row">
              <input
                type="range"
                className="exp-slider"
                min="0" max="15" step="0.1"
                value={Math.min(expYears, 15)}
                style={{ '--fill': `${(Math.min(expYears, 15) / 15) * 100}%` }}
                onChange={(e) => set('maxExp', Number(e.target.value) === 0 ? '' : fmtExp(Number(e.target.value)))}
                aria-label="Experience level in years"
              />
              <span className="exp-custom">
                <input
                  type="text"
                  inputMode="decimal"
                  value={prefs.maxExp ?? ''}
                  placeholder="0"
                  onChange={(e) => {
                    const v = e.target.value
                    if (/^\d*\.?\d*$/.test(v)) set('maxExp', v)
                  }}
                  onBlur={(e) => {
                    const num = parseFloat(e.target.value)
                    set('maxExp', !num || num <= 0 ? '' : fmtExp(Math.min(num, 40)))
                  }}
                  aria-label="Custom experience in years"
                />
                <span>yrs</span>
              </span>
            </div>
            <span className="exp-scale"><span>0 yrs · Any</span><span>5</span><span>10</span><span>15+ yrs</span></span>
          </div>
          <div className="grid2">
            <label className="field"><span className="field-label"><MapPin /> Your location</span><input value={prefs.location} onChange={(e) => set('location', e.target.value)} /></label>
            <div className="field">
              <span className="field-label"><Filter /> Filters</span>
              <div className="stack" style={{ gap: '.45rem', paddingTop: '.3rem' }}>
                <label className="check"><input type="checkbox" checked={prefs.remoteOnly} onChange={(e) => set('remoteOnly', e.target.checked)} /> Remote only</label>
                <label className="check"><input type="checkbox" checked={prefs.openToMyRegion} onChange={(e) => set('openToMyRegion', e.target.checked)} /> Hide jobs restricted to other regions</label>
              </div>
            </div>
          </div>
          <div className="panel-foot" style={{ margin: '-.2rem -1.2rem -1.2rem' }}>
            <button className="btn primary" disabled={loading}>{loading ? <><Loader2 className="spin" /> Searching…</> : <><SearchIcon /> Search now</>}</button>
            <span className="muted small">Live sources: Greenhouse &amp; Ashby company boards, Himalayas, RemoteOK, Remotive, Jobicy, Arbeitnow and WeWorkRemotely.</span>
          </div>
        </form>
      </section>

      {error && <div className="notice error" role="alert"><TriangleAlert /> {error}</div>}

      {result && (
        <>
          <section className="panel">
            <div className="panel-head">
              <span className="panel-icon green"><BriefcaseBusiness /></span>
              <div>
                <div className="panel-title">{jobs.length} openings · {meta.matched} matched</div>
                <div className="panel-sub">searched “{meta.query}” · {meta.fetched} fetched from {Object.keys(meta.by_source).length} platforms</div>
              </div>
              <span className="spacer" />
              <div className="row">
                <label className="field-label"><Filter /> Source</label>
                <select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Filter by source" style={{ width: 'auto' }}>
                  <option value="all">All sources</option>
                  {Object.entries(meta.by_source).map(([s, n]) => <option key={s} value={s}>{s} ({n})</option>)}
                </select>
                <label className="field-label"><ArrowUpDown /> Sort</label>
                <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort" style={{ width: 'auto' }}>
                  <option value="match">Best match</option>
                  <option value="newest">Newest</option>
                </select>
              </div>
            </div>
            <div className="panel-body">
              <div className="chips">
                <button className={`chip ${source === 'all' ? 'auto' : ''}`} onClick={() => setSource('all')}><Globe2 /> All · {meta.matched}</button>
                {Object.entries(meta.by_source).map(([s, n]) => (
                  <button key={s} className={`chip ${source === s ? 'auto' : ''}`} onClick={() => setSource(s)}>{s} · {n}</button>
                ))}
              </div>
            </div>
          </section>

          {Object.keys(meta.errors).length > 0 && <div className="notice warn"><Info /> Some sources didn't respond: {Object.keys(meta.errors).join(', ')}. Results from the others are shown.</div>}
          {meta.disabled.includes('adzuna') && <p className="muted small">Want India-based listings too? Add free Adzuna API keys on the backend (see README).</p>}
          {loading && <div className="notice"><Loader2 className="spin" /> Refreshing openings…</div>}
          {!loading && jobs.length === 0 && <div className="notice"><Info /> No jobs matched. Try a broader role, a wider experience range, or untick the region filter.</div>}
          <div className="stack">
            {jobs.map((j) => <JobCard key={j.id} job={j} tracked={trackedById[j.id]} onApply={onApply} onDelete={deleteJob} />)}
          </div>
        </>
      )}
    </>
  )
}
