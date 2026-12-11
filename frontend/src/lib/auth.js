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
