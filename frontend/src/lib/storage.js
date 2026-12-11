// All persistence happens in the user's own browser (localStorage). Nothing is sent to a server.
const K_USERS = 'jobtrail:users'
const K_SESSION = 'jobtrail:session'
const dataKey = (id) => `jobtrail:data:${id}`

function read(key, fallback) {
  try {
    const raw = localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

function write(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
    return true
  } catch (err) {
    console.warn('Could not save to localStorage', err)
    return false
  }
}

export const getUsers = () => read(K_USERS, [])
export const saveUsers = (users) => write(K_USERS, users)
export const getSession = () => read(K_SESSION, null)
export const setSession = (id) => (id ? write(K_SESSION, id) : localStorage.removeItem(K_SESSION))
export const loadData = (id) => read(dataKey(id), null)
export const saveData = (id, data) => write(dataKey(id), data)
