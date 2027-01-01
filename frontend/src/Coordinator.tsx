import { useCallback, useEffect, useState } from 'react'
import AdminPanel from './AdminPanel'
import { api, type Similar, type Title } from './api'
import { ArchiveTab, MarksTab } from './MarksArchive'
import { Alert, Badge, message } from './ui'

interface QueueTitle extends Title { team_id: number; team_name: string; abstract: string; keywords: string }
interface Advisor { id: number; full_name: string; is_active: boolean; max_teams: number; assigned_count: number }
interface AssignableTeam { team_id: number; team_name: string; approved_title: string | null; advisor_id: number | null; eligible: boolean }

const TABS = ['Titles', 'Advisors', 'Marks & Defense', 'Archive & Exports', 'Cohorts & Users'] as const
type Tab = (typeof TABS)[number]

export default function Coordinator({ onYearChange }: { onYearChange: () => Promise<void> }) {
  const [tab, setTab] = useState<Tab>('Titles')
  return (
    <>
      <nav className="flex flex-wrap gap-2">
        {TABS.map(t => (
          <button key={t} aria-current={tab === t ? 'page' : undefined} onClick={() => setTab(t)}
            className={tab === t ? 'btn' : 'rounded border border-slate-300 bg-white px-4 py-2'}>{t}</button>
        ))}
      </nav>
      {tab === 'Titles' && <Titles />}
      {tab === 'Advisors' && <Advisors />}
      {tab === 'Marks & Defense' && <MarksTab />}
      {tab === 'Archive & Exports' && <ArchiveTab />}
      {tab === 'Cohorts & Users' && <AdminPanel onYearChange={onYearChange} />}
    </>
  )
}

function Titles() {
  const [titles, setTitles] = useState<QueueTitle[]>()
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setTitles(await api<QueueTitle[]>('/titles/queue?status_filter=PENDING'))
      setError('')
    } catch (err) {
      setError(message(err))
    }
  }, [])

  useEffect(() => { void load() }, [load])

  return (
    <>
      <Alert text={error} />
      {!titles ? !error && <p>Loading…</p>
        : titles.length === 0 ? <p className="card">No titles waiting for approval.</p>
        : titles.map(t => <TitleCard key={t.id} title={t} done={load} />)}
    </>
  )
}

function TitleCard({ title, done }: { title: QueueTitle; done: () => Promise<void> }) {
  const [note, setNote] = useState('')
  const [matches, setMatches] = useState<Similar[]>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  const decide = (status: string) => run(async () => {
    await api(`/titles/${title.id}/decision`, { method: 'PATCH', json: { status, decision_note: note.trim() || null } })
    await done()
  })

  const check = () => run(async () => {
    const q = encodeURIComponent(title.title_text)
    setMatches(await api<Similar[]>(`/titles/similar?q=${q}&exclude_team_id=${title.team_id}`))
  })

  return (
    <article className="card">
      <h2 className="font-bold">{title.title_text}</h2>
      <p className="text-sm">{title.team_name} · {title.keywords}</p>
      <p className="whitespace-pre-wrap">{title.abstract}</p>
      <button className="underline" disabled={busy} onClick={check}>Check similar titles</button>
      {matches && (
        <ul className="rounded bg-amber-50 p-2 text-sm">
          {matches.length === 0 && <li>No similar titles found.</li>}
          {matches.map(m => <li key={m.id}>{m.similarity_pct}% · {m.title_text} ({m.year_label})</li>)}
        </ul>
      )}
      <label className="block">Reason (required for Request Edit or Reject)
        <input className="input" value={note} onChange={e => setNote(e.target.value)} />
      </label>
      <Alert text={error} />
      <div className="flex flex-wrap gap-2">
        <button className="rounded bg-green-700 px-4 py-2 text-white disabled:opacity-50" disabled={busy} onClick={() => decide('APPROVED')}>Approve</button>
        <button className="rounded bg-amber-700 px-4 py-2 text-white disabled:opacity-50" disabled={busy || !note.trim()} onClick={() => decide('NEEDS_EDIT')}>Request Edit</button>
        <button className="rounded bg-red-700 px-4 py-2 text-white disabled:opacity-50" disabled={busy || !note.trim()} onClick={() => decide('REJECTED')}>Reject</button>
      </div>
    </article>
  )
}

function Advisors() {
  const [data, setData] = useState<{ teams: AssignableTeam[]; advisors: Advisor[] }>()
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const [teams, advisors] = await Promise.all([
        api<AssignableTeam[]>('/assignments/teams'),
        api<Advisor[]>('/advisors/workload'),
      ])
      setData({ teams, advisors })
      setError('')
    } catch (err) {
      setError(message(err))
    }
  }, [])

  useEffect(() => { void load() }, [load])

  async function updateCapacity(advisorId: number, currentMax: number) {
    const raw = window.prompt('Set maximum team capacity (1–30):', String(currentMax))
    if (!raw) return
    const max_teams = Number(raw)
    if (!Number.isInteger(max_teams) || max_teams < 1 || max_teams > 30) {
      setError('Capacity must be a whole number between 1 and 30.')
      return
    }
    try {
      await api(`/advisors/${advisorId}/capacity`, { method: 'PATCH', json: { max_teams } })
      await load()
    } catch (err) {
      setError(message(err))
    }
  }

  if (!data) return error ? <Alert text={error} /> : <p>Loading…</p>
  return (
    <section className="card">
      <h2 className="font-bold">Advisor Assignment</h2>
      <Alert text={error} />
      <ul className="flex flex-wrap gap-2 text-sm">
        {data.advisors.filter(a => a.is_active).map(a => (
          <li key={a.id} className={`flex items-center gap-2 rounded px-2 py-1 ${a.assigned_count >= a.max_teams ? 'bg-red-100' : 'bg-slate-100'}`}>
            <span>{a.full_name}: {a.assigned_count}/{a.max_teams}{a.assigned_count >= a.max_teams ? ' (full)' : ''}</span>
            <button type="button" className="text-xs underline" onClick={() => void updateCapacity(a.id, a.max_teams)}>
              Edit cap
            </button>
          </li>
        ))}
      </ul>
      {data.teams.length === 0 && <p>No teams yet.</p>}
      {data.teams.map(t => <TeamRow key={`${t.team_id}:${t.advisor_id}`} team={t} advisors={data.advisors} done={load} />)}
    </section>
  )
}

function TeamRow({ team, advisors, done }: { team: AssignableTeam; advisors: Advisor[]; done: () => Promise<void> }) {
  const [choice, setChoice] = useState(team.advisor_id ?? 0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const picked = advisors.find(a => a.id === choice)
  const changed = choice !== 0 && choice !== team.advisor_id

  async function assign() {
    setBusy(true)
    setError('')
    try {
      await api('/assignments', { method: 'POST', json: { team_id: team.team_id, advisor_id: choice } })
      await done()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-1 border-t pt-2">
      <p className="font-medium">{team.team_name} {!team.eligible && <Badge value="NO APPROVED TITLE" />}</p>
      <p className="text-sm">{team.approved_title}</p>
      <div className="flex flex-wrap gap-2">
        <select className="input max-w-xs" aria-label={`Advisor for ${team.team_name}`} value={choice}
          disabled={!team.eligible} onChange={e => setChoice(Number(e.target.value))}>
          <option value={0}>Choose advisor</option>
          {advisors.filter(a => a.is_active || a.id === team.advisor_id).map(a => (
            <option key={a.id} value={a.id}>{a.full_name} — {a.assigned_count}/{a.max_teams}</option>
          ))}
        </select>
        <button className="btn" disabled={busy || !changed} onClick={assign}>Assign Advisor</button>
      </div>
      {changed && picked && picked.assigned_count >= picked.max_teams && (
        <p className="text-sm text-red-800">Warning: {picked.full_name} is already at capacity.</p>
      )}
      <Alert text={error} />
    </div>
  )
}
