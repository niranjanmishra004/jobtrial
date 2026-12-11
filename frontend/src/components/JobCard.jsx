import {
  ArrowUpRight, BookmarkCheck, BookmarkPlus, Building2, CalendarDays,
  Globe2, MapPin, Sparkles, Trash2, TriangleAlert, Wallet,
} from 'lucide-react'

const SYMBOL = { USD: '$', INR: '₹', EUR: '€', GBP: '£' }
const short = (n) => (n >= 1000 ? `${Math.round(n / 1000)}k` : n)

function salaryText(job) {
  if (!job.salary_min && !job.salary_max) return null
  const s = SYMBOL[job.currency] || `${job.currency} `
  const [lo, hi] = [job.salary_min, job.salary_max]
  return lo && hi && lo !== hi ? `${s}${short(lo)}–${short(hi)}/yr` : `${s}${short(hi || lo)}/yr`
}

function ago(iso) {
  if (!iso) return null
  const days = Math.floor((Date.now() - new Date(iso)) / 86400000)
  return days <= 0 ? 'today' : days === 1 ? '1 day ago' : `${days} days ago`
}

export default function JobCard({ job, tracked, onApply, onDelete }) {
  const salary = salaryText(job)
  const posted = ago(job.posted_at)
  const tone = job.score >= 70 ? 'good' : job.score >= 45 ? 'mid' : 'low'
  return (
    <article className="job-card">
      <div className="job-top">
        <div>
          <h3 className="job-title">{job.title}</h3>
          {(!job._manual || job.company || job.location) && (
            <div className="job-meta">
              {(!job._manual || job.company) && <span><Building2 /> {job.company || 'Company not listed'}</span>}
              {(!job._manual || job.location) && <span><MapPin /> {job.location || 'Remote'}</span>}
            </div>
          )}
        </div>
        {typeof job.score === 'number'
          ? <div className={`score ${tone}`} title="How well this job matches your role, skills and preferences">{job.score}%</div>
          : <span className="badge accent">Added by you</span>}
      </div>

      {!job._manual && (
        <div className="chips">
          <span className="badge"><Globe2 /> {job.source}</span>
          {salary && <span className="badge good"><Wallet /> {salary}</span>}
          {posted && <span className="badge"><CalendarDays /> {posted}</span>}
          {job.exp_required && (
            <span className="badge">{job.exp_required[0]}{job.exp_required[1] == null ? '+' : job.exp_required[1] !== job.exp_required[0] ? `–${job.exp_required[1]}` : ''} yrs</span>
          )}
          {job.region_restricted && <span className="badge warn"><TriangleAlert /> May be region-restricted</span>}
        </div>
      )}

      {job.matched_skills.length > 0 && (
        <div className="match-line">
          <Sparkles /> Matches your skills:
          {job.matched_skills.map((s) => <span key={s} className="chip small">{s}</span>)}
        </div>
      )}
      {job.snippet && <p className="job-snippet">{job.snippet}…</p>}

      <div className="job-actions">
        {job.url ? (
          <a className="btn primary" href={job.url} target="_blank" rel="noreferrer noopener" onClick={() => onApply(job)}>
            Apply <ArrowUpRight />
          </a>
        ) : (
          <button className="btn primary" disabled title="No job link added">Apply <ArrowUpRight /></button>
        )}
        {tracked
          ? <span className="badge info"><BookmarkCheck /> In tracker: {tracked.status}</span>
          : <button className="btn" onClick={() => onApply(job, true)}><BookmarkPlus /> Save</button>}
        {onDelete && (
          <button className="btn ghost sm danger" onClick={() => onDelete(job)} title="Delete this job">
            <Trash2 /> Delete
          </button>
        )}
      </div>
    </article>
  )
}
