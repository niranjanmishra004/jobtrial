// Login brute-force protection: exponential-backoff lockout per email.
// First 2 failures are free; from the 3rd failure the account locks for
// 60s, doubling on every further failure (120s, 240s, ... capped at 30 min).
// State persists in localStorage so a page refresh cannot reset it.

const KEY = 'jobtrail:loginAttempts:v1'
export const FREE_ATTEMPTS = 2
export const BASE_DELAY_SEC = 60
export const MAX_DELAY_SEC = 1800

const norm = (email) => (email || '').trim().toLowerCase() || '__unknown__'

function load() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || {}
  } catch {
    return {}
  }
}

function save(map) {
  try {
    localStorage.setItem(KEY, JSON.stringify(map))
  } catch { /* storage unavailable — lockout simply won't persist */ }
}

export function lockState(email) {
  const rec = load()[norm(email)]
  const lockedUntil = rec?.lockedUntil || 0
  return {
    fails: rec?.fails || 0,
    lockedUntil,
    remainingSec: Math.max(0, Math.ceil((lockedUntil - Date.now()) / 1000)),
  }
}

export function recordFailure(email) {
  const key = norm(email)
  const map = load()
  const rec = map[key] || { fails: 0, lockedUntil: 0 }
  rec.fails += 1
  let lockSec = 0
  if (rec.fails > FREE_ATTEMPTS) {
    lockSec = Math.min(MAX_DELAY_SEC, BASE_DELAY_SEC * 2 ** (rec.fails - FREE_ATTEMPTS - 1))
    rec.lockedUntil = Date.now() + lockSec * 1000
  }
  map[key] = rec
  save(map)
  return { fails: rec.fails, lockSec, lockedUntil: rec.lockedUntil || 0 }
}

// Latest active lock across all emails — used to show the countdown before an email is typed.
export function latestLockedUntil() {
  const now = Date.now()
  return Math.max(0, ...Object.values(load()).map((r) => (r.lockedUntil > now ? r.lockedUntil : 0)))
}

export function resetAttempts(email) {
  const key = norm(email)
  const map = load()
  if (key in map) {
    delete map[key]
    save(map)
  }
}
