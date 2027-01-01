import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, type Submission } from './api'
import { Alert, Badge, message } from './ui'

interface AdvisorTeam { team_id: number; team_name: string; approved_title: string | null }
type Sub = Submission & { team_id: number }
interface Row { team: AdvisorTeam; latest?: Sub }

const DECISIONS = [
  { value: 'APPROVED', label: 'Approved', color: 'bg-green-700' },
  { value: 'MINOR_FIX', label: 'Minor Fix', color: 'bg-amber-700' },
  { value: 'REWRITE', label: 'Rewrite', color: 'bg-red-700' },
]

/** One row per team and stage (latest version only). Unreviewed first, newest first. */
function buildRows(teams: AdvisorTeam[], subs: Sub[]): Row[] {
  const latest = new Map<string, Sub>()
  for (const s of subs) {
    const key = `${s.team_id}:${s.stage}`
    const seen = latest.get(key)
    if (!seen || s.version_no > seen.version_no) latest.set(key, s)
  }
  const rows: Row[] = teams.flatMap(team => {
    const mine = [...latest.values()].filter(s => s.team_id === team.team_id)
    return mine.length ? mine.map(s => ({ team, latest: s })) : [{ team }]
  })
  const rank = (r: Row) => (!r.latest ? 2 : r.latest.feedback ? 1 : 0)
  return rows.sort((a, b) => rank(a) - rank(b) || (b.latest?.created_at ?? '').localeCompare(a.latest?.created_at ?? ''))
}

export default function Advisor() {
  const [rows, setRows] = useState<Row[]>()
  const [selected, setSelected] = useState<number>()
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const [teams, subs] = await Promise.all([
        api<AdvisorTeam[]>('/assignments/my-teams'),
        api<Sub[]>('/submissions'),
      ])
      setRows(buildRows(teams, subs))
      setError('')
    } catch (err) {
      setError(message(err))
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const open = rows?.find(r => r.latest && r.latest.id === selected)

  return (
    <>
      <section className="card overflow-x-auto">
        <div className="flex justify-between">
          <h2 className="font-bold">Review Queue</h2>
          <button className="underline" onClick={() => void load()}>Refresh</button>
        </div>
        <Alert text={error} />
        {!rows ? !error && <p>Loading…</p> : rows.length === 0 ? <p>No teams assigned to you yet.</p> : (
          <table className="w-full text-left text-sm">
            <thead>
              <tr>{['Team', 'Title', 'Stage', 'Latest', 'Status'].map(h => <th key={h} className="p-2">{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map(({ team, latest }) => (
                <tr key={`${team.team_id}:${latest?.stage ?? ''}`} className="border-t">
                  <td className="p-2">
                    {latest
                      ? <button className="font-medium underline" onClick={() => setSelected(latest.id)}>{team.team_name}</button>
                      : team.team_name}
                  </td>
                  <td className="p-2">{team.approved_title ?? '—'}</td>
                  <td className="p-2">{latest?.stage.replace('_', ' ') ?? '—'}</td>
                  <td className="p-2">{latest ? `v${latest.version_no}` : '—'}</td>
                  <td className="p-2">
                    {!latest ? 'No submission' : <Badge value={latest.feedback?.decision ?? 'UNREVIEWED'} />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {open?.latest && <Review key={open.latest.id} teamName={open.team.team_name} sub={open.latest} done={load} />}
    </>
  )
}

function Review({ teamName, sub, done }: { teamName: string; sub: Sub; done: () => Promise<void> }) {
  const [decision, setDecision] = useState('')
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api(`/submissions/${sub.id}/feedback`, { method: 'PATCH', json: { decision, comment } })
      await done()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2 className="font-bold">{teamName} · {sub.stage.replace('_', ' ')} v{sub.version_no}</h2>
      {sub.has_file && <a className="underline" href={`/api/v1/submissions/${sub.id}/download`}>Download draft</a>}
      {sub.external_url?.startsWith('https://') && <a className="underline" href={sub.external_url} target="_blank" rel="noreferrer">Open link</a>}
      {sub.feedback ? (
        <div className="rounded bg-slate-100 p-2">
          <Badge value={sub.feedback.decision} />
          <p className="whitespace-pre-wrap">{sub.feedback.comment}</p>
        </div>
      ) : (
        <form className="space-y-3" onSubmit={save}>
          <div className="flex flex-wrap gap-2">
            {DECISIONS.map(d => (
              <button key={d.value} type="button" aria-pressed={decision === d.value}
                onClick={() => setDecision(d.value)}
                className={`rounded px-4 py-2 font-medium text-white ${d.color} ${decision === d.value ? 'ring-4 ring-slate-900' : ''}`}>
                {decision === d.value ? '✓ ' : ''}{d.label}
              </button>
            ))}
          </div>
          <label className="block">Revision notes
            <textarea className="input" rows={4} value={comment} onChange={e => setComment(e.target.value)} required maxLength={5000} />
          </label>
          <p className="text-sm">Saved feedback cannot be changed.</p>
          <Alert text={error} />
          <button className="btn" disabled={busy || !decision || !comment.trim()}>Save Feedback</button>
        </form>
      )}
    </section>
  )
}
