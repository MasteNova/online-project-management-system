import { type FormEvent, useEffect, useState } from 'react'
import { api, type User } from './api'
import Advisor from './Advisor'
import Coordinator from './Coordinator'
import PrintSignOff from './PrintSignOff'
import Student from './Student'
import { Alert, message } from './ui'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api<User>('/auth/me').then(setUser).catch(() => {}).finally(() => setLoading(false))
  }, [])

  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError('')
    const data = Object.fromEntries(new FormData(e.currentTarget))
    try {
      setUser(await api<User>('/auth/login', { method: 'POST', json: data }))
    } catch (err) {
      setError(message(err))
    }
  }

  async function logout() {
    try {
      await api('/auth/logout', { method: 'POST' })
      setUser(null)
    } catch (err) {
      setError(message(err))
    }
  }

  if (loading) return <p className="p-6">Loading…</p>

  if (!user) return (
    <form onSubmit={login} className="card mx-auto mt-16 max-w-sm">
      <h1 className="text-xl font-bold">AMU Final-Year Projects</h1>
      <label className="block">Email<input className="input" name="email" type="email" required /></label>
      <label className="block">Password<input className="input" name="password" type="password" required /></label>
      <Alert text={error} />
      <button className="btn w-full">Sign In</button>
    </form>
  )

  if (window.location.pathname === '/print/marks') {
    return <PrintSignOff user={user} />
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-lg font-bold">{user.full_name} · {user.role} · {user.active_year?.label ?? 'No active year'}</h1>
        <button className="underline" onClick={logout}>Sign Out</button>
      </header>
      <Alert text={error} />
      {user.role === 'STUDENT' && <Student />}
      {user.role === 'ADVISOR' && <Advisor />}
      {user.role === 'COORDINATOR' && (
        <Coordinator onYearChange={async () => { setUser(await api<User>('/auth/me')) }} />
      )}
    </div>
  )
}
