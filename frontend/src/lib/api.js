const BASE = import.meta.env.VITE_API_URL || '/api'

async function request(path, options) {
  let res
  try {
    res = await fetch(BASE + path, options)
  } catch {
    throw new Error('Cannot reach the backend. Is the Django server running on port 8000?')
  }
  let body = null
  try {
    body = await res.json()
  } catch {
    /* non-JSON response */
  }
  if (!res.ok) throw new Error(body?.error || `Request failed (${res.status})`)
  return body
}

export function parseResume(file) {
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
