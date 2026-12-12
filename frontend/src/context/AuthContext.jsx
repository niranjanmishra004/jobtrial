import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import {
  SIGNUP_DOMAIN_ERROR, hashPassword, isAllowedSignupEmail, newId, passwordStrength, verifyPassword,
} from '../lib/auth'
import { lockState, recordFailure, resetAttempts } from '../lib/loginGuard'
import { EMPTY_DATA } from '../lib/constants'
import { normalizeData } from '../lib/data'
import { safeExternalUrl } from '../lib/urls'
import * as store from '../lib/storage'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

const withDefaults = (d) => normalizeData(d)
const publicUser = (u) => ({ id: u.id, name: u.name, email: u.email })

export function AuthProvider({ children }) {
  // user + data live in ONE state object so a login can never persist one user's data under another id
  const [session, setSession] = useState({ user: null, data: EMPTY_DATA, ready: false })

  useEffect(() => {
    const id = store.getSession()
    const u = id && store.getUsers().find((x) => x.id === id)
    setSession(u ? { user: publicUser(u), data: withDefaults(store.loadData(u.id)), ready: true } : { user: null, data: EMPTY_DATA, ready: true })
  }, [])

  useEffect(() => {
    if (session.user && session.ready) store.saveData(session.user.id, session.data)
  }, [session])

  const signup = useCallback(async (name, email, password) => {
    const mail = email.trim().toLowerCase()
    if (!name.trim()) throw new Error('Please enter your name.')
    if (!/^\S+@\S+\.\S+$/.test(mail)) throw new Error('Enter a valid email address.')
    if (!isAllowedSignupEmail(mail)) throw new Error(SIGNUP_DOMAIN_ERROR)
    if (password.length < 8) throw new Error('Password must be at least 8 characters.')
    if (passwordStrength(password).score < 2) {
      throw new Error('Choose a stronger password — use 12+ characters with a mix of letters, numbers or symbols.')
    }
    const users = store.getUsers()
    if (users.some((u) => u.email === mail)) throw new Error('An account with this email already exists in this browser.')
    const user = { id: newId(), name: name.trim(), email: mail, ...(await hashPassword(password)) }
    store.saveUsers([...users, user])
    store.setSession(user.id)
    setSession({ user: publicUser(user), data: EMPTY_DATA, ready: true })
  }, [])

  const login = useCallback(async (email, password) => {
    const mail = email.trim().toLowerCase()
    const lock = lockState(mail)
    if (lock.remainingSec > 0) {
      throw new Error(`Too many failed attempts. Please try again in ${lock.remainingSec} seconds.`)
    }
    const user = store.getUsers().find((u) => u.email === mail)
    if (!user || !(await verifyPassword(password, user))) {
      const { lockSec } = recordFailure(mail)
      throw new Error(
        lockSec > 0
          ? `Wrong email or password. Account locked for ${lockSec} seconds due to repeated failures.`
          : 'Wrong email or password.',
      )
    }
    resetAttempts(mail)
    store.setSession(user.id)
    setSession({ user: publicUser(user), data: withDefaults(store.loadData(user.id)), ready: true })
  }, [])

  // Google identity is verified by the backend; find or create the local account for it.
  const googleLogin = useCallback(async (email, name) => {
    const mail = (email || '').trim().toLowerCase()
    if (!/^\S+@\S+\.\S+$/.test(mail)) throw new Error('Google did not return a valid email address.')
    // The backend enforces this too; never create a local account for an
    // unverified/consumer-free domain if the API response is tampered with.
    if (!isAllowedSignupEmail(mail)) throw new Error(SIGNUP_DOMAIN_ERROR)
    const users = store.getUsers()
    let user = users.find((u) => u.email === mail)
    if (!user) {
      user = {
        id: newId(),
        name: (name || '').trim() || mail.split('@')[0],
        email: mail,
        ...(await hashPassword(`${newId()}-${newId()}`)),
      }
      store.saveUsers([...users, user])
    }
    resetAttempts(mail)
    store.setSession(user.id)
    setSession({ user: publicUser(user), data: withDefaults(store.loadData(user.id)), ready: true })
  }, [])

  const logout = useCallback(() => {
    store.setSession(null)
    setSession({ user: null, data: EMPTY_DATA, ready: true })
  }, [])

  const update = useCallback((patch) => {
    setSession((s) => ({ ...s, data: { ...s.data, ...(typeof patch === 'function' ? patch(s.data) : patch) } }))
  }, [])

  // ---- application tracker helpers ----
  const trackJob = useCallback((job, status = 'saved') => {
    const now = new Date().toISOString()
    update((d) => {
      const existing = d.applications.find((a) => a.jobId === job.id)
      if (existing) {
        // Saving then applying upgrades Saved -> Applied (with history), never duplicates.
        if (status === 'applied' && existing.status === 'saved') {
          return {
            applications: d.applications.map((a) => (a.id === existing.id
              ? { ...a, status, history: [...a.history, { status, at: now }], updatedAt: now }
              : a)),
          }
        }
        return {}
      }
      const app = {
        id: newId(), jobId: job.id, title: job.title, company: job.company,
        url: safeExternalUrl(job.url), source: job.source,
        location: job.location, status, notes: '', createdAt: now, updatedAt: now, history: [{ status, at: now }],
      }
      return { applications: [app, ...d.applications] }
    })
  }, [update])

  const addManualApplication = useCallback((fields) => {
    const now = new Date().toISOString()
    const status = fields.status || 'applied'
    update((d) => ({
      applications: [{ id: newId(), jobId: null, source: 'manual', location: '', notes: '', url: '', ...fields,
        status, createdAt: now, updatedAt: now, history: [{ status, at: now }] }, ...d.applications],
    }))
  }, [update])

  const updateApplication = useCallback((id, patch) => {
    const now = new Date().toISOString()
    update((d) => ({
      applications: d.applications.map((a) => {
        if (a.id !== id) return a
        const history = patch.status && patch.status !== a.status ? [...a.history, { status: patch.status, at: now }] : a.history
        return { ...a, ...patch, history, updatedAt: now }
      }),
    }))
  }, [update])

  const removeApplication = useCallback((id) => update((d) => ({ applications: d.applications.filter((a) => a.id !== id) })), [update])
  const replaceData = useCallback((data) => update(() => withDefaults(data)), [update])

  const value = { ...session, signup, login, googleLogin, logout, update, trackJob, addManualApplication, updateApplication, removeApplication, replaceData }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
