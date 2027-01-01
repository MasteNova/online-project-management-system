import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, type AcademicYear, type AdminUser, type ImportReport, type Role } from './api'
import { Alert, Badge, message } from './ui'

export default function AdminPanel({ onYearChange }: { onYearChange: () => Promise<void> }) {
  const [years, setYears] = useState<AcademicYear[]>([])
  const [users, setUsers] = useState<AdminUser[]>([])
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState<string>('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const params = new URLSearchParams()
      if (search.trim()) params.set('q', search.trim())
      if (roleFilter) params.set('role', roleFilter)
      const qs = params.toString() ? `?${params.toString()}` : ''
      const [y, u] = await Promise.all([
        api<AcademicYear[]>('/academic-years'),
        api<AdminUser[]>(`/users${qs}`),
      ])
      setYears(y)
      setUsers(u)
      setError('')
    } catch (err) {
      setError(message(err))
    }
  }, [search, roleFilter])

  useEffect(() => { void load() }, [load])

  async function createYear(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    const fd = new FormData(form)
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api('/academic-years', {
        method: 'POST',
        json: {
          label: String(fd.get('label')),
          start_date: `${fd.get('start_date')}T00:00:00`,
          end_date: `${fd.get('end_date')}T23:59:59`,
        },
      })
      form.reset()
      await load()
      setNotice('Academic year created. Click Activate to make it the active cohort.')
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function activateYear(id: number) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const y = await api<AcademicYear>(`/academic-years/${id}/activate`, { method: 'POST' })
      await Promise.all([load(), onYearChange()])
      setNotice(`Activated academic year ${y.label}.`)
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function createUser(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    const fd = new FormData(form)
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const password = String(fd.get('password') || '').trim() || null
      const res = await api<{ user: AdminUser; temp_password: string | null }>('/users', {
        method: 'POST',
        json: {
          full_name: String(fd.get('full_name')),
          email: String(fd.get('email')),
          role: String(fd.get('role')) as Role,
          password,
          max_teams: Number(fd.get('max_teams') || 6),
        },
      })
      form.reset()
      await load()
      setNotice(
        res.temp_password
          ? `Created ${res.user.email}. Temporary password: ${res.temp_password}`
          : `Created ${res.user.email}.`,
      )
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function toggleStatus(u: AdminUser) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api(`/users/${u.id}/status`, { method: 'PATCH', json: { is_active: !u.is_active } })
      await load()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function resetPassword(u: AdminUser) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const res = await api<{ email: string; temp_password: string }>(`/users/${u.id}/reset-password`, {
        method: 'POST',
        json: {},
      })
      setNotice(`Password reset for ${res.email}. New temporary password: ${res.temp_password}`)
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <Alert text={error} />
      {notice && <p className="rounded bg-green-50 p-3 text-sm font-medium text-green-900">{notice}</p>}

      <section className="card">
        <h2 className="font-bold">Academic Years (Cohorts)</h2>
        <form className="grid gap-2 sm:grid-cols-4" onSubmit={createYear}>
          <input className="input" name="label" placeholder="e.g. 2019 E.C." required minLength={2} />
          <input className="input" type="date" name="start_date" required aria-label="Start date" />
          <input className="input" type="date" name="end_date" required aria-label="End date" />
          <button className="btn" disabled={busy}>Create Year</button>
        </form>
        <div className="space-y-2 pt-2">
          {years.map(y => (
            <div key={y.id} className="flex flex-wrap items-center justify-between gap-2 border-t pt-2 text-sm">
              <span>
                <strong>{y.label}</strong> ({y.start_date.slice(0, 10)} → {y.end_date.slice(0, 10)})
              </span>
              {y.is_active ? (
                <Badge value="APPROVED" />
              ) : (
                <button type="button" className="underline" disabled={busy} onClick={() => activateYear(y.id)}>
                  Activate
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      <CsvImportCard done={load} />

      <section className="card">
        <h2 className="font-bold">Create Single Account</h2>
        <form className="grid gap-2 sm:grid-cols-5" onSubmit={createUser}>
          <input className="input" name="full_name" placeholder="Full name" required minLength={2} />
          <input className="input" name="email" type="email" placeholder="user@amu.edu.et" required />
          <select className="input" name="role" aria-label="Account role" defaultValue="STUDENT">
            <option value="STUDENT">STUDENT</option>
            <option value="ADVISOR">ADVISOR</option>
            <option value="COORDINATOR">COORDINATOR</option>
          </select>
          <input className="input" name="password" placeholder="Password (blank = auto)" minLength={8} maxLength={72} />
          <input className="input" name="max_teams" type="number" min={1} max={30} defaultValue={6} aria-label="Max teams" />
          <button className="btn sm:col-span-5 sm:w-fit" disabled={busy}>Create Account</button>
        </form>
      </section>

      <section className="card overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-bold">Accounts Directory</h2>
          <div className="flex flex-wrap gap-2">
            <input className="input max-w-xs" placeholder="Search name or email…" value={search} onChange={e => setSearch(e.target.value)} />
            <select className="input max-w-xs" aria-label="Filter by role" value={roleFilter} onChange={e => setRoleFilter(e.target.value)}>
              <option value="">All Roles</option>
              <option value="STUDENT">STUDENT</option>
              <option value="ADVISOR">ADVISOR</option>
              <option value="COORDINATOR">COORDINATOR</option>
            </select>
          </div>
        </div>

        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b">
              <th className="p-2">Name</th>
              <th className="p-2">Email</th>
              <th className="p-2">Role</th>
              <th className="p-2">Status</th>
              <th className="p-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map(u => (
              <tr key={u.id} className="border-b">
                <td className="p-2 font-medium">{u.full_name}</td>
                <td className="p-2">{u.email}</td>
                <td className="p-2">{u.role}</td>
                <td className="p-2">
                  <Badge value={u.is_active ? 'APPROVED' : 'REJECTED'} />
                </td>
                <td className="p-2 space-x-3">
                  <button type="button" className="underline" disabled={busy} onClick={() => resetPassword(u)}>
                    Reset Password
                  </button>
                  <button type="button" className="underline" disabled={busy} onClick={() => toggleStatus(u)}>
                    {u.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}

function CsvImportCard({ done }: { done: () => Promise<void> }) {
  const [file, setFile] = useState<File | null>(null)
  const [report, setReport] = useState<ImportReport | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function runImport(dryRun: boolean) {
    if (!file) return
    setBusy(true)
    setError('')
    setReport(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await api<ImportReport>(`/users/import?dry_run=${dryRun}`, { method: 'POST', body: fd })
      setReport(res)
      if (!dryRun) await done()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-bold">Bulk CSV Import (Students &amp; Advisors)</h2>
        <a className="text-sm underline" href="/api/v1/users/import-template.csv">Download CSV Template</a>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input className="input max-w-sm" type="file" accept=".csv" onChange={e => setFile(e.target.files?.[0] ?? null)} />
        <button type="button" className="rounded border border-slate-300 bg-white px-4 py-2 text-sm" disabled={busy || !file} onClick={() => runImport(true)}>
          Validate (Dry Run)
        </button>
        <button type="button" className="btn" disabled={busy || !file} onClick={() => runImport(false)}>
          Import Accounts
        </button>
      </div>
      <Alert text={error} />
      {report && (
        <div className="rounded bg-green-50 p-3 text-sm text-green-900 space-y-1">
          <p className="font-semibold">
            {report.dry_run
              ? `Validation passed: ${report.total_rows} row(s) ready to import.`
              : `Imported ${report.created} of ${report.total_rows} account(s):`}
          </p>
          {report.users.map(u => (
            <p key={u.email}>
              {u.full_name} ({u.email}) — {u.role}
              {u.temp_password ? ` · Temp password: ${u.temp_password}` : ''}
            </p>
          ))}
        </div>
      )}
    </section>
  )
}
