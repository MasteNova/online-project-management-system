import { useEffect, useState } from 'react'
import { api, type MarkRow, type User } from './api'
import { Alert, message } from './ui'

export default function PrintSignOff({ user }: { user: User }) {
  const [rows, setRows] = useState<MarkRow[]>()
  const [onlyFinalized, setOnlyFinalized] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const query = onlyFinalized ? '?status=FINALIZED' : ''
    api<MarkRow[]>(`/marks${query}`).then(setRows).catch(err => setError(message(err)))
  }, [onlyFinalized])

  if (user.role !== 'COORDINATOR') {
    return (
      <div className="p-6 space-y-2">
        <p className="text-red-800">Access denied: Coordinator role required.</p>
        <a className="underline" href="/">Back to Workspace</a>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-6xl bg-white p-6 text-slate-900">
      <div className="no-print mb-4 flex flex-wrap items-center justify-between gap-2 border-b pb-3">
        <div className="flex items-center gap-4">
          <a className="underline text-sm" href="/">← Back to Workspace</a>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={onlyFinalized} onChange={e => setOnlyFinalized(e.target.checked)} />
            Finalized teams only
          </label>
        </div>
        <button type="button" className="btn" onClick={() => window.print()}>
          Print / Save PDF (A4)
        </button>
      </div>

      <header className="mb-4 border-b-2 border-slate-900 pb-3">
        <p className="text-xs font-semibold uppercase tracking-wider">
          Arba Minch University • Faculty of Computing and Software Engineering
        </p>
        <h1 className="text-xl font-bold">Final-Year Project Defense Mark Sign-Off Sheet</h1>
        <p className="text-sm">
          Academic Year: <strong>{user.active_year?.label ?? '—'}</strong> · Prepared by: {user.full_name} · Date: {new Date().toLocaleDateString()}
        </p>
      </header>

      <Alert text={error} />
      {!rows ? !error && <p>Loading marks…</p> : (
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr className="bg-slate-100">
              {['#', 'Team', 'Project Title', 'Students', 'Advisor', 'Advisor (40)', 'Internal (30)', 'External (30)', 'Total (100)', 'Status'].map(h => (
                <th key={h} className="border border-slate-400 px-2 py-1.5 text-left font-semibold">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.team_id}>
                <td className="border border-slate-400 px-2 py-1.5">{i + 1}</td>
                <td className="border border-slate-400 px-2 py-1.5 font-medium">{r.team_name}</td>
                <td className="border border-slate-400 px-2 py-1.5">{r.title ?? '—'}</td>
                <td className="border border-slate-400 px-2 py-1.5">{r.members.join(', ')}</td>
                <td className="border border-slate-400 px-2 py-1.5">{r.advisor_name ?? '—'}</td>
                <td className="border border-slate-400 px-2 py-1.5 text-right">{r.advisor_score ?? '—'}</td>
                <td className="border border-slate-400 px-2 py-1.5 text-right">{r.internal_score ?? '—'}</td>
                <td className="border border-slate-400 px-2 py-1.5 text-right">{r.external_score ?? '—'}</td>
                <td className="border border-slate-400 px-2 py-1.5 text-right font-bold">{r.total_score ?? '—'}</td>
                <td className="border border-slate-400 px-2 py-1.5">{r.status ?? 'PENDING'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <section className="avoid-break mt-10 grid grid-cols-2 gap-8 text-xs sm:grid-cols-4">
        {['Advisor', 'Internal Examiner', 'External Examiner', 'Coordinator & Dept. Stamp'].map(role => (
          <div key={role} className="space-y-6">
            <p className="font-semibold">{role}</p>
            <div className="border-b border-slate-700" />
            <p className="text-slate-600">Name / Signature / Date</p>
          </div>
        ))}
      </section>
    </div>
  )
}
