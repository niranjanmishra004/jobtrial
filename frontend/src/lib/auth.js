// Password hashing with the browser's Web Crypto API (PBKDF2-SHA256, per-user random salt).
// NOTE: this separates local profiles on one browser; it is not server-grade security.
const enc = new TextEncoder()
const toHex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('')
const fromHex = (hex) => new Uint8Array(hex.match(/.{2}/g).map((h) => parseInt(h, 16)))
const ITERATIONS = 150000

async function derive(password, salt) {
  const key = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveBits'])
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', salt, iterations: ITERATIONS, hash: 'SHA-256' }, key, 256)
  return toHex(bits)
}

export async function hashPassword(password) {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  return { salt: toHex(salt), hash: await derive(password, salt) }
}

export async function verifyPassword(password, { salt, hash }) {
  return (await derive(password, fromHex(salt))) === hash
}

export const newId = () => crypto.randomUUID()

const COMMON_PASSWORDS = ['password', '123456', '12345678', 'qwerty', 'letmein', 'admin', 'welcome', 'iloveyou', 'monkey', 'football', 'password123']
const SEQUENCES = ['abcd', 'bcde', 'cdef', 'wxyz', '1234', '2345', '3456', '4567', '5678', '6789', 'qwer', 'wert', 'asdf']

/** Heuristic password strength (0-4): length, character mix, common/sequential patterns. */
export function passwordStrength(pw) {
  if (!pw) return { score: 0, label: 'Too short', tip: 'Use at least 8 characters.' }
  if (pw.length < 8) return { score: 0, label: 'Very weak', tip: `Add ${8 - pw.length} more character${pw.length === 7 ? '' : 's'} to reach 8.` }

  let score = 0
  if (pw.length >= 8) score++
  if (pw.length >= 12) score++
  if (pw.length >= 16) score++
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(pw)).length
  if (classes >= 3) score++
  if (classes === 4) score++

  const low = pw.toLowerCase()
  if (COMMON_PASSWORDS.some((c) => low.includes(c))) score = Math.min(score, 1)
  if (/(.)\1{3,}/.test(pw)) score = Math.max(0, score - 1)
  if (SEQUENCES.some((s) => low.includes(s))) score = Math.max(0, score - 1)

  score = Math.min(4, Math.max(0, score))
  const labels = ['Very weak', 'Weak', 'Good', 'Strong', 'Very strong']
  const tips = [
    'Use a longer password with letters, numbers and symbols.',
    'Avoid common words, repeated characters and sequences like 1234.',
    'Add uppercase letters, numbers or symbols to strengthen it.',
    'Good — a few more characters would make it very strong.',
    'Excellent password.',
  ]
  return { score, label: labels[score], tip: tips[score] }
}

// Signup is restricted to trusted mail providers only. Everything else —
// Proton Mail, Outlook, Yahoo, iCloud, and disposable/temp-mail domains —
// is rejected, so fake/throwaway accounts cannot be created.
export const ALLOWED_SIGNUP_DOMAINS = ['gmail.com', 'googlemail.com', 'zoho.com', 'zoho.in', 'zoho.eu', 'zohomail.com']

export function isAllowedSignupEmail(email) {
  const domain = (email || '').trim().toLowerCase().split('@')[1] || ''
  return ALLOWED_SIGNUP_DOMAINS.includes(domain)
}

export const SIGNUP_DOMAIN_ERROR =
  'Only professional emails are allowed. Please use your @gmail.com or @zoho.com / @zoho.in / @zoho.eu email.'
