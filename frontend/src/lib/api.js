const BASE = import.meta.env.VITE_API_URL || '/api'
const TIMEOUT_MS = 45000

async function request(path, options = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS)
  let res
  try {
    res = await fetch(BASE + path, { ...options, signal: controller.signal })
  } catch (err) {
    if (err?.name === 'AbortError') throw new Error('The request took too long. Please try again.')
    throw new Error('Cannot reach the backend. Please check your connection and try again.')
  } finally {
    clearTimeout(timer)
  }
  let body = null
  try {
    body = await res.json()
  } catch {
    /* non-JSON response (proxy/gateway error page) */
  }
  if (!res.ok) throw new Error(body?.error || `Request failed (${res.status})`)
  return body
}

export function parseResume(file) {
  if (file.size > 4 * 1024 * 1024) {
    return Promise.reject(new Error('File too large (max 4 MB).'))
  }
  const form = new FormData()
  form.append('file', file)
  return request('/parse-resume/', { method: 'POST', body: form })
}

export function verifyGoogleToken(credential) {
  return request('/auth/google/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ credential }),
  })
}

export function suggestRoles(skills, text = '') {
  return request('/suggest-roles/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ skills, text }),
  })
}

export function searchJobs(payload) {
  return request('/search/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}
