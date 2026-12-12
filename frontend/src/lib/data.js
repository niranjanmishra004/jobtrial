import { DEFAULT_PREFS } from './constants'
import { safeExternalUrl } from './urls'

const APPLICATION_STATUSES = new Set(['saved', 'applied', 'interviewing', 'offer', 'rejected'])
const MAX_APPLICATIONS = 5000

const text = (value, max) => (typeof value === 'string' ? value.slice(0, max) : '')
const scalar = (value, max) => {
  if (typeof value === 'string') return value.slice(0, max)
  if (typeof value === 'number' && Number.isFinite(value)) return String(value).slice(0, max)
  return ''
}
const list = (value, maxItems, maxItemLength) => {
  if (!Array.isArray(value)) return []
  return value
    .filter((item) => typeof item === 'string')
    .slice(0, maxItems)
    .map((item) => item.slice(0, maxItemLength))
    .filter(Boolean)
}
const roundedNumber = (value, minimum, maximum) => {
  const number = Number(value)
  if (!Number.isFinite(number)) return minimum
  return Math.min(maximum, Math.max(minimum, number))
}

function normalizeApplication(raw, index) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const title = text(raw.title, 200).trim()
  if (!title) return null
  const status = APPLICATION_STATUSES.has(raw.status) ? raw.status : 'applied'
  const createdAt = text(raw.createdAt, 40) || new Date().toISOString()
  const history = Array.isArray(raw.history)
    ? raw.history
      .slice(-100)
      .filter((entry) => entry && typeof entry === 'object' && APPLICATION_STATUSES.has(entry.status))
      .map((entry) => ({ status: entry.status, at: text(entry.at, 40) || createdAt }))
    : [{ status, at: createdAt }]
  return {
    id: text(raw.id, 80) || `restored-${index}-${Date.now()}`,
    jobId: typeof raw.jobId === 'string' ? raw.jobId.slice(0, 160) : null,
    title,
    company: text(raw.company, 120),
    url: safeExternalUrl(raw.url),
    source: text(raw.source, 40),
    location: text(raw.location, 120),
    status,
    notes: text(raw.notes, 5000),
    createdAt,
    updatedAt: text(raw.updatedAt, 40) || createdAt,
    history: history.length ? history : [{ status, at: createdAt }],
  }
}

function normalizeProfile(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  return {
    name: text(raw.name, 120),
    email: text(raw.email, 254),
    phone: text(raw.phone, 40),
    links: list(raw.links, 12, 2048),
    skills: list(raw.skills, 60, 50),
    education: list(raw.education, 20, 300),
    experience: list(raw.experience, 20, 300),
    experienceYears: roundedNumber(raw.experienceYears, 0, 60),
    summary: text(raw.summary, 2000),
    suggestedRoles: list(raw.suggestedRoles, 20, 100),
    resumeFile: text(raw.resumeFile, 200),
  }
}

function normalizePrefs(raw) {
  const value = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {}
  return {
    ...DEFAULT_PREFS,
    role: text(value.role, 100),
    minExp: scalar(value.minExp, 10),
    maxExp: scalar(value.maxExp, 10),
    location: text(value.location, 80),
    remoteOnly: value.remoteOnly !== false,
    openToMyRegion: value.openToMyRegion !== false,
    roleManual: value.roleManual === true,
    profileStamp: text(value.profileStamp, 200),
  }
}

/** Treat localStorage and imported backups as untrusted input. */
export function normalizeData(raw) {
  const value = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {}
  const applications = Array.isArray(value.applications)
    ? value.applications
      .slice(0, MAX_APPLICATIONS)
      .map(normalizeApplication)
      .filter(Boolean)
    : []
  return {
    profile: normalizeProfile(value.profile),
    prefs: normalizePrefs(value.prefs),
    applications,
  }
}
