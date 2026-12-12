// External URLs come from job feeds and imported backups: never put an
// arbitrary scheme into an href. React 18 only warns about javascript: URLs,
// so this check is the actual security boundary.
const SAFE_PROTOCOLS = new Set(['http:', 'https:'])
const MAX_URL_LENGTH = 2048

export function safeExternalUrl(value) {
  if (typeof value !== 'string') return ''
  const raw = value.trim()
  if (!raw || raw.length > MAX_URL_LENGTH) return ''
  // Control characters and backslashes can make the browser's parser disagree
  // with URL() about the real host, so reject them instead of guessing.
  if (/[\\\u0000-\u001f\u007f]/.test(raw)) return ''
  try {
    const url = new URL(raw)
    if (!SAFE_PROTOCOLS.has(url.protocol)) return ''
    if (url.username || url.password) return ''
    return url.href
  } catch {
    return ''
  }
}

/** Normalise a portfolio link typed without a scheme ("github.com/me" -> https://...). */
export function normalizeWebUrl(value) {
  if (typeof value !== 'string') return ''
  let raw = value.trim()
  if (!raw || raw.length > MAX_URL_LENGTH) return ''
  if (raw.startsWith('//')) raw = `https:${raw}`
  else if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(raw)) raw = `https://${raw.replace(/^\/+/, '')}`
  return safeExternalUrl(raw)
}
