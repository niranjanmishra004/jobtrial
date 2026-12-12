import { useEffect, useState } from 'react'
import { Moon, Sun } from 'lucide-react'

const KEY = 'jobtrail:theme'

function storedPref() {
  try {
    return localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

function applyTheme(pref) {
  const dark = pref === 'dark'
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light'
}

export default function ThemeToggle({ className = '' }) {
  const [pref, setPref] = useState(storedPref)

  useEffect(() => {
    applyTheme(pref)
  }, [pref])

  function toggle() {
    const next = pref === 'dark' ? 'light' : 'dark'
    try {
      localStorage.setItem(KEY, next)
    } catch { /* ignore */ }
    setPref(next)
  }

  const Icon = pref === 'dark' ? Moon : Sun
  const label = pref === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
  return (
    <button type="button" className={`btn ghost icon ${className}`} onClick={toggle} title={label} aria-label={label}>
      <Icon />
    </button>
  )
}
