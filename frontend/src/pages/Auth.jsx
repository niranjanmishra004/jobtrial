import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import {
  AlertCircle, ArrowRight, BarChart3, Eye, EyeOff, LockKeyhole,
  Mail, Search as SearchIcon, Sparkles, Timer, UserRound, Zap,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { passwordStrength } from '../lib/auth'
import { latestLockedUntil, lockState } from '../lib/loginGuard'
import { verifyGoogleToken } from '../lib/api'
import ThemeToggle from '../components/ThemeToggle'

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || ''

function GoogleIcon() {
  return (
    <svg viewBox="0 0 48 48" width="20" height="20" aria-hidden="true">
      <path fill="#FFC107" d="M43.6 20.1H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.9 1.2 8 3l5.7-5.7C34.3 6.1 29.3 4 24 4 13 4 4 13 4 24s9 20 20 20 20-9 20-20c0-1.3-.1-2.6-.4-3.9z" />
      <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.9 1.2 8 3l5.7-5.7C34.3 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.1H42V20H24v8h11.3c-.8 2.3-2.3 4.3-4.1 5.6l6.2 5.2C41 35.4 44 30.2 44 24c0-1.3-.1-2.6-.4-3.9z" />
    </svg>
  )
}

export default function Auth({ mode }) {
  const isSignup = mode === 'signup'
  const { user, ready, login, signup, googleLogin } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [lockedUntil, setLockedUntil] = useState(0)
  const [, setNowTick] = useState(Date.now())

  // Live countdown while a login lockout is active.
  useEffect(() => {
    if (!lockedUntil || lockedUntil <= Date.now()) return
    const t = setInterval(() => setNowTick(Date.now()), 500)
    return () => clearInterval(t)
  }, [lockedUntil])

  useEffect(() => {
    setLockedUntil(lockState(form.email).lockedUntil || latestLockedUntil())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  const lockRemaining = Math.max(0, Math.ceil((lockedUntil - Date.now()) / 1000))
  const strength = passwordStrength(form.password)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const handleGoogleCredential = useCallback(async (response) => {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      const profile = await verifyGoogleToken(response.credential)
      await googleLogin(profile.email, profile.name)
      navigate('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }, [googleLogin, navigate])

  // Load Google Identity Services and initialise it when a client ID is configured.
  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return
    const init = () => {
      if (!window.google?.accounts?.id) return
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: handleGoogleCredential,
        cancel_on_tap_outside: false,
      })
    }
    if (window.google?.accounts?.id) {
      init()
      return
    }
    const script = document.createElement('script')
    script.src = 'https://accounts.google.com/gsi/client'
    script.async = true
    script.defer = true
    script.onload = init
    document.head.appendChild(script)
  }, [handleGoogleCredential])

  // Must stay after every hook in this component: returning earlier makes the
  // hook order differ between logged-out and logged-in renders (React #300).
  if (ready && user) return <Navigate to="/" replace />

  function googleClick() {
    setError('')
    setNotice('')
    if (!GOOGLE_CLIENT_ID) {
      setNotice('Google sign-in is not configured yet — add VITE_GOOGLE_CLIENT_ID (see README), or use email and password.')
      return
    }
    if (!window.google?.accounts?.id) {
      setNotice('Google sign-in is still loading — please try again in a moment.')
      return
    }
    window.google.accounts.id.prompt((notification) => {
      if (notification.isNotDisplayed() || notification.isSkippedMoment()) {
        setNotice('Google sign-in popup was blocked or closed. Please allow popups, or use email and password.')
      }
    })
  }

  async function submit(e) {
    e.preventDefault()
    setError('')
    setNotice('')
    setBusy(true)
    try {
      if (isSignup) await signup(form.name, form.email, form.password)
      else await login(form.email, form.password)
      navigate('/')
    } catch (err) {
      setError(err.message)
      setLockedUntil(lockState(form.email).lockedUntil)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth2">
      <ThemeToggle className="auth2-theme-btn" />
      <div className="auth2-shell">
        <section className="auth2-hero">
          <div className="auth2-brand">
            <img className="brand-logo" src="/logo-mark.png" alt="JobTrail logo" />
            <span>JobTrail</span>
          </div>
          <span className="auth2-pill"><Sparkles /> Your Career. Our Priority.</span>
          <h2>Your remote job search,<br />on one <span className="accent-under">dashboard</span>.</h2>
          <p>Find the best remote opportunities, track your applications and grow your career — from anywhere.</p>
          <ul className="auth2-features">
            <li><span className="feat-icon"><SearchIcon /></span> Discover remote jobs</li>
            <li><span className="feat-icon"><BarChart3 /></span> Track your progress</li>
            <li><span className="feat-icon"><Zap /></span> Get personalised recommendations</li>
          </ul>
          <img className="auth2-art" src="/hero-illustration.png" alt="Person working on a laptop" />
        </section>

        <section className="auth2-panel">
          <h1>{isSignup ? 'Create your account' : 'Welcome back'}</h1>
          <p className="auth2-sub">{isSignup ? 'Start your job journey today' : 'Sign in to continue your job journey'}</p>
          <form className="auth2-form" onSubmit={submit}>
            {isSignup && (
              <label className="field">
                <span className="field-label"><UserRound /> Full name</span>
                <input value={form.name} onChange={set('name')} autoComplete="name" placeholder="Your full name" required />
              </label>
            )}
            <label className="field">
              <span className="field-label"><Mail /> Email</span>
              <input type="email" value={form.email} onChange={(e) => { set('email')(e); setLockedUntil(e.target.value.trim() ? lockState(e.target.value).lockedUntil : latestLockedUntil()) }} autoComplete="email" placeholder="you@example.com" required />
            </label>
            <label className="field">
              <span className="field-label"><LockKeyhole /> Password</span>
              <span className="password-wrap">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={form.password}
                  onChange={set('password')}
                  minLength={isSignup ? 8 : undefined}
                  autoComplete={isSignup ? 'new-password' : 'current-password'}
                  placeholder={isSignup ? 'At least 8 characters' : 'Enter your password'}
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
                  title={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff /> : <Eye />}
                </button>
              </span>
              {isSignup && (
                <span className="pw-strength">
                  <span className={`pw-bars tone-${strength.score}`}>
                    {[0, 1, 2, 3].map((i) => (
                      <span key={i} className={form.password && i <= strength.score ? 'on' : ''} />
                    ))}
                  </span>
                  <span className="pw-meta">
                    <span className={`pw-label tone-${strength.score}`}>{strength.label}</span>
                    <span className="pw-tip">{strength.tip}</span>
                  </span>
                </span>
              )}
            </label>
            {error && <p className="notice error" role="alert"><AlertCircle /> {error}</p>}
            {notice && <p className="notice" role="status">{notice}</p>}
            {lockRemaining > 0 && !error && (
              <p className="notice warn" role="alert"><Timer /> Too many failed attempts — please wait {lockRemaining} seconds.</p>
            )}
            <button className="btn primary wide auth2-submit" disabled={busy || lockRemaining > 0}>
              {lockRemaining > 0
                ? <><Timer /> Try again in {lockRemaining}s</>
                : <>{busy ? 'Please wait…' : isSignup ? 'Create Account' : 'Log In'} <ArrowRight /></>}
            </button>
          </form>

          <div className="auth2-divider"><span>or</span></div>
          <button
            type="button"
            className="btn wide auth2-google"
            onClick={googleClick}
            disabled={busy}
          >
            <GoogleIcon /> Continue with Google
          </button>

          <p className="auth2-switch">
            {isSignup
              ? <>Already have an account? <Link to="/login">Log in</Link></>
              : <>New here? <Link to="/signup">Create an account</Link></>}
          </p>

        </section>
      </div>
    </div>
  )
}
