export const STATUSES = [
  { key: 'saved', label: 'Saved' },
  { key: 'applied', label: 'Applied' },
  { key: 'interviewing', label: 'Interviewing' },
  { key: 'offer', label: 'Offer' },
  { key: 'rejected', label: 'Rejected' },
]

export const CURRENCIES = ['USD', 'INR', 'EUR', 'GBP']

// Known role titles (mirrors backend ROLE_SKILLS) — used for type-ahead suggestions.
export const ROLE_TITLES = [
  'DevOps Engineer', 'Site Reliability Engineer', 'System Administrator', 'Linux Administrator',
  'Cloud Engineer', 'Platform Engineer', 'Network Engineer', 'Backend Developer', 'PHP Developer',
  'Frontend Developer', 'Full Stack Developer', 'Data Analyst', 'Machine Learning Engineer',
  'QA Engineer', 'Graphic Designer', 'UI/UX Designer', 'Product Designer', 'Visual Designer',
  'Web Designer',
]

export const DEFAULT_PREFS = {
  role: '',
  minExp: '',
  maxExp: '',
  minSalary: '',
  currency: 'USD',
  location: 'India',
  remoteOnly: true,
  openToMyRegion: true,
}

export const EMPTY_DATA = { profile: null, prefs: DEFAULT_PREFS, applications: [] }

// Fingerprint of the resume-derived fields, used to detect stale search preferences.
export const profileStamp = (p) => p
  ? JSON.stringify([p.skills || [], p.summary || '', p.experience || [], p.experienceYears || 0])
  : ''
