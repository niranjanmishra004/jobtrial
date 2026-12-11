import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlignLeft, ArrowRight, Bookmark, BriefcaseBusiness, CheckCircle2, CircleAlert,
  FileText, GraduationCap, Link2, Loader2, Mail, Pencil, Phone, Save, Sparkles,
  UploadCloud, UserRound, Wrench,
} from 'lucide-react'
import TagInput from '../components/TagInput'
import { useAuth } from '../context/AuthContext'
import { parseResume, suggestRoles } from '../lib/api'
import { profileStamp } from '../lib/constants'

const EMPTY = { name: '', email: '', phone: '', links: [], skills: [], education: [], experience: [], experienceYears: 0, summary: '', suggestedRoles: [], resumeFile: '' }
const lines = (s) => s.split('\n').map((x) => x.trim()).filter(Boolean)

const SAMPLE_CV = `Maya Fernandez
maya.fernandez@example.com | (555) 013-2847 | mayafernandez.example.com

SUMMARY
Creative and detail-oriented graphic designer with 6+ years of experience building brand identities, marketing campaigns and digital experiences. Skilled in Figma, Adobe Photoshop and Illustrator.

EXPERIENCE
Senior Graphic Designer — Brightline Creative Studio (March 2022 - Present)
Graphic Designer — Northwind Outdoor Co. (June 2019 - February 2022)

EDUCATION
Bachelor of Fine Arts, Graphic Design — Cascadia College of Art & Design

SKILLS
Figma, Adobe Photoshop, Adobe Illustrator, Brand Identity, Visual Design, UI/UX
`

export default function Profile() {
  const { user, data, update } = useAuth()
  const navigate = useNavigate()
  const fileRef = useRef(null)
  const [draft, setDraft] = useState(data.profile || { ...EMPTY, name: user.name, email: user.email })
  const [status, setStatus] = useState({ type: '', msg: '' })
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [autoFields, setAutoFields] = useState([])
  const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }))
  const dot = (key) => autoFields.includes(key) ? <span className="auto-dot" title="Autofilled from your CV" /> : null

  async function onFile(file) {
    if (!file) return
    setBusy(true)
    setStatus({ type: '', msg: '' })
    setAutoFields([])
    try {
      // The backend reads the file in memory, extracts the main details and returns them here.
      const r = await parseResume(file)
      const filled = []
      const mapped = {
        name: r.name || draft.name, email: r.email || draft.email, phone: r.phone || draft.phone,
        links: r.links || [], skills: r.skills || [], education: r.education || [],
        experience: r.experience || [], experienceYears: r.experience_years || 0,
        summary: r.summary || '', suggestedRoles: r.suggested_roles || [],
      }
      for (const k of Object.keys(mapped)) {
        const v = mapped[k]
        if (Array.isArray(v) ? v.length : v) filled.push(k)
      }
      setDraft((d) => ({ ...d, ...mapped, resumeFile: file.name }))
      setAutoFields(filled.filter((k) => k !== 'resumeFile'))
      setStatus({ type: 'ok', msg: `Backend autofilled ${filled.length} details from ${file.name}. Review the highlighted fields below, then save.` })
    } catch (err) {
      setStatus({ type: 'error', msg: err.message })
    } finally {
      setBusy(false)
      setDragging(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  function loadSample() {
    onFile(new File([SAMPLE_CV], 'sample-resume.txt', { type: 'text/plain' }))
  }

  async function save() {
    // The resume drives everything — never keep stale filters from an earlier profile.
    const text = `${draft.summary || ''} ${(draft.experience || []).join(' ')}`
    let roles = draft.suggestedRoles || []
    try {
      const r = await suggestRoles(draft.skills, text)
      if (r.roles?.length) roles = r.roles
    } catch { /* keep the roles the CV parser suggested */ }
    const profile = { ...draft, suggestedRoles: roles }
    update((d) => ({
      profile,
      prefs: {
        ...d.prefs,
        role: roles[0] || '',
        minExp: '', maxExp: '', minSalary: '',
        roleManual: false,
        profileStamp: profileStamp(draft),
      },
    }))
    navigate('/search')
  }

  return (
    <>
      <div className="kpi-grid">
        <div className="kpi"><span className="kpi-icon"><FileText /></span><div><div className="kpi-value">{draft.resumeFile ? 1 : 0}</div><div className="kpi-label">Active Resume</div></div></div>
        <div className="kpi"><span className="kpi-icon green"><BriefcaseBusiness /></span><div><div className="kpi-value">{draft.experienceYears}</div><div className="kpi-label">Years of Experience</div></div></div>
        <div className="kpi"><span className="kpi-icon amber"><Wrench /></span><div><div className="kpi-value">{draft.skills.length}</div><div className="kpi-label">Skills Detected</div></div></div>
        <div className="kpi"><span className="kpi-icon teal"><Bookmark /></span><div><div className="kpi-value">{data.applications.length}</div><div className="kpi-label">Saved Jobs</div></div></div>
      </div>

      <div className="grid2">
        <section className="panel tint-lavender">
          <div className="panel-head">
            <span className="panel-icon teal"><UploadCloud /></span>
            <div><div className="panel-title">AutoFill from your CV</div><div className="panel-sub">Upload your CV and let us extract your details</div></div>
          </div>
          <div className="panel-body">
            <div
              className={`dropzone ${dragging ? 'dragging' : ''}`}
              onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => { e.preventDefault(); onFile(e.dataTransfer.files[0]) }}
            >
              <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.md" hidden onChange={(e) => onFile(e.target.files[0])} />
              {draft.resumeFile ? (
                <>
                  <span className="drop-icon success"><CheckCircle2 /></span>
                  <span className="drop-title">Resume uploaded</span>
                  <span className="drop-text">{draft.resumeFile} · details extracted below</span>
                  <button className="btn" disabled={busy} onClick={() => fileRef.current.click()}>
                    {busy ? <><Loader2 className="spin" /> Parsing…</> : <><FileText /> Replace file</>}
                  </button>
                  <button type="button" className="sample-link" disabled={busy} onClick={() => {
                    setDraft((d) => ({ ...d, resumeFile: '' }))
                    setStatus({ type: '', msg: '' })
                    setAutoFields([])
                  }}>Remove file</button>
                </>
              ) : (
                <>
                  <span className="drop-icon"><UploadCloud /></span>
                  <span className="drop-title">Drop your resume here</span>
                  <span className="drop-text">Supports PDF, DOC, DOCX, TXT or MD (up to 5MB)</span>
                  <button className="btn primary" disabled={busy} onClick={() => fileRef.current.click()}>
                    {busy ? <><Loader2 className="spin" /> Parsing…</> : <><FileText /> Browse Files</>}
                  </button>
                  <span className="drop-or">or</span>
                  <button type="button" className="sample-link" onClick={loadSample} disabled={busy}>Try our sample resume</button>
                </>
              )}
            </div>

            {status.msg && (
              <div className={`parse-result ${status.type === 'error' ? 'error' : ''}`} role="status">
                <div className="parse-head">{status.type === 'error' ? <CircleAlert /> : <Sparkles />} {status.msg}</div>
                {status.type === 'ok' && (
                  <div className="parse-stats">
                    <span className="parse-stat"><Wrench /> <b>{draft.skills.length}</b> skills</span>
                    <span className="parse-stat"><BriefcaseBusiness /> <b>{draft.experienceYears}</b> yrs</span>
                    <span className="parse-stat"><GraduationCap /> <b>{draft.education.length}</b> education</span>
                    <span className="parse-stat"><Link2 /> <b>{draft.links.length}</b> links</span>
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        <section className="panel tint-mint">
          <div className="panel-head">
            <span className="panel-icon green"><Sparkles /></span>
            <div><div className="panel-title">Profile at a glance</div><div className="panel-sub">A quick view of your professional presence</div></div>
          </div>
          <div className="panel-body">
            <div>
              <div className="section-title"><UserRound /> About</div>
              <p className="muted small">{draft.summary || 'Upload a CV to autofill a professional summary, or write one below.'}</p>
            </div>
            <div style={{ borderTop: '1px solid var(--line-soft)', paddingTop: '14px' }}>
              <div className="section-title"><Wrench /> Skills</div>
              {draft.skills.length
                ? <div className="chips">{draft.skills.slice(0, 5).map((s) => <span key={s} className="chip small">{s}</span>)}{draft.skills.length > 5 && <span className="chip small">+{draft.skills.length - 5}</span>}</div>
                : <p className="muted small">Skills appear here once your CV is parsed.</p>}
            </div>
            <button type="button" className="btn sm" style={{ justifySelf: 'start', color: 'var(--mint)' }} onClick={() => document.getElementById('profile-details')?.scrollIntoView({ behavior: 'smooth' })}><Pencil /> Edit profile</button>
          </div>
        </section>
      </div>

      <section className="panel" id="profile-details">
        <div className="panel-head">
          <span className="panel-icon"><UserRound /></span>
          <div><div className="panel-title">Profile details</div><div className="panel-sub">Your personal and professional information</div></div>
        </div>
        <div className="panel-body profile-form">
          <div className="form-section">
            <div className="form-section-head">
              <span className="form-section-icon"><UserRound /></span>
              <div><div className="form-section-title">Personal information</div><div className="form-section-sub">Basic contact details used on your profile</div></div>
            </div>
            <div className="form-row-2">
              <label className="field"><span className="field-label">{dot('name')}Full name</span><span className="input-wrap"><UserRound /><input value={draft.name} onChange={(e) => set('name', e.target.value)} placeholder="Your full name" /></span></label>
              <label className="field"><span className="field-label">{dot('email')}Email address</span><span className="input-wrap"><Mail /><input type="email" value={draft.email} onChange={(e) => set('email', e.target.value)} placeholder="you@example.com" /></span></label>
            </div>
            <div className="form-row-2">
              <label className="field"><span className="field-label">{dot('phone')}Phone number</span><span className="input-wrap"><Phone /><input value={draft.phone} onChange={(e) => set('phone', e.target.value)} placeholder="+91 98765 43210" /></span></label>
              <label className="field"><span className="field-label">{dot('experienceYears')}Total experience (years)</span><span className="input-wrap"><BriefcaseBusiness /><input type="number" min="0" step="0.5" value={draft.experienceYears} onChange={(e) => set('experienceYears', Number(e.target.value))} /></span></label>
            </div>
          </div>

          <div className="form-section">
            <div className="form-section-head">
              <span className="form-section-icon"><AlignLeft /></span>
              <div><div className="form-section-title">About you</div><div className="form-section-sub">A short summary of who you are and what you do</div></div>
            </div>
            <label className="field"><span className="field-label">{dot('summary')}Professional summary</span><textarea rows={4} value={draft.summary} onChange={(e) => set('summary', e.target.value)} placeholder="A short professional summary…" /></label>
          </div>

          <div className="form-section">
            <div className="form-section-head">
              <span className="form-section-icon"><Wrench /></span>
              <div><div className="form-section-title">Skills</div><div className="form-section-sub">Used to rank and match jobs for you</div></div>
            </div>
            <label className="field"><span className="field-label">{dot('skills')}Your skills</span><TagInput tags={draft.skills} onChange={(v) => set('skills', v)} /><span className="field-hint">Type a skill and press Enter to add it.</span></label>
          </div>

          <div className="form-section">
            <div className="form-section-head">
              <span className="form-section-icon"><BriefcaseBusiness /></span>
              <div><div className="form-section-title">Career &amp; education</div><div className="form-section-sub">Your work history and qualifications</div></div>
            </div>
            <div className="form-row-2">
              <label className="field"><span className="field-label">{dot('experience')}Experience</span><textarea rows={6} value={draft.experience.join('\n')} onChange={(e) => set('experience', lines(e.target.value))} placeholder="Senior Designer — Studio, City (2022 - Present)" /></label>
              <label className="field"><span className="field-label">{dot('education')}Education</span><textarea rows={6} value={draft.education.join('\n')} onChange={(e) => set('education', lines(e.target.value))} placeholder="Bachelor's Degree — University, City" /></label>
            </div>
            <span className="field-hint">Write one entry per line, e.g. “Role — Company, City (2020 - Present)”.</span>
          </div>

          <div className="form-section">
            <div className="form-section-head">
              <span className="form-section-icon"><Link2 /></span>
              <div><div className="form-section-title">Links</div><div className="form-section-sub">Your portfolio and professional profiles</div></div>
            </div>
            <label className="field"><span className="field-label">{dot('links')}Portfolio, GitHub, LinkedIn</span><TagInput tags={draft.links} onChange={(v) => set('links', v)} placeholder="Paste a link and press Enter" /></label>
          </div>
        </div>
        <div className="panel-foot">
          <span className="muted small">Saving keeps your profile in this browser only.</span>
          <span className="spacer" />
          <button className="btn primary" onClick={save} disabled={!draft.skills.length && !draft.name}><Save /> Save &amp; find jobs <ArrowRight /></button>
        </div>
      </section>
    </>
  )
}
