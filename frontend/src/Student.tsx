import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, ApiError, type Similar, type Submission, type Team, type Title } from './api'
import { Alert, Badge, message } from './ui'

const STAGES = ['PROPOSAL', 'CHAPTER_1', 'CHAPTER_2', 'CHAPTER_3', 'CHAPTER_4', 'CHAPTER_5', 'FINAL_REPORT']

/** Runs a form action once, shows its error, then reloads. */
function useAction(done: () => Promise<void>) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = (action: (data: FormData) => Promise<unknown>) => async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    setBusy(true)
    setError('')
    try {
      await action(new FormData(form))
      form.reset()
      await done()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, submit }
}

export default function Student() {
  const [team, setTeam] = useState<Team | null>()
  const [titles, setTitles] = useState<Title[]>([])
  const [subs, setSubs] = useState<Submission[]>([])
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const mine = await api<Team>('/teams/mine')
      const [t, s] = await Promise.all([api<Title[]>('/titles/mine'), api<Submission[]>('/submissions')])
      setTeam(mine)
      setTitles(t)
      setSubs(s)
      setError('')
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setTeam(null)
      else setError(message(err))
    }
  }, [])

  useEffect(() => { void load() }, [load])

  if (error) return <Alert text={error} />
  if (team === undefined) return <p>Loading…</p>
  if (team === null) return <CreateTeam done={load} />

  const approved = titles.find(t => t.status === 'APPROVED')
  return (
    <>
      <section className="card">
        <h2 className="font-bold">{team.team_name} · {team.year_label}</h2>
        <p>Advisor: {team.advisor_name ?? 'Not assigned yet'}</p>
        <p className="text-sm">{team.members.map(m => m.full_name).join(', ')}</p>
        {titles.map(t => (
          <div key={t.id}>
            <Badge value={t.status} /> {t.title_text}
            {t.decision_note && <p className="text-sm">Coordinator: {t.decision_note}</p>}
          </div>
        ))}
      </section>
      {!approved && <TitleForm done={load} />}
      <Submissions subs={subs} unlocked={!!team.advisor_name} done={load} />
    </>
  )
}

function CreateTeam({ done }: { done: () => Promise<void> }) {
  const { busy, error, submit } = useAction(done)
  return (
    <form className="card" onSubmit={submit(data => api('/teams', {
      method: 'POST',
      json: {
        team_name: data.get('team_name'),
        member_emails: String(data.get('emails')).split(/[\s,]+/).filter(Boolean),
      },
    }))}>
      <h2 className="font-bold">Create Your Team</h2>
      <label className="block">Team name<input className="input" name="team_name" required minLength={2} /></label>
      <label className="block">Other members’ emails (comma separated)<input className="input" name="emails" /></label>
      <Alert text={error} />
      <button className="btn" disabled={busy}>Create Team</button>
    </form>
  )
}

function TitleForm({ done }: { done: () => Promise<void> }) {
  const [title, setTitle] = useState('')
  const [matches, setMatches] = useState<Similar[]>([])
  const [searchError, setSearchError] = useState('')
  const { busy, error, submit } = useAction(async () => { setTitle(''); await done() })

  useEffect(() => {
    setMatches([])
    setSearchError('')
    const q = title.trim()
    if (q.length < 3) return
    const abort = new AbortController() // drops answers for old keystrokes
    const timer = setTimeout(() => {
      api<Similar[]>(`/titles/similar?q=${encodeURIComponent(q)}`, { signal: abort.signal })
        .then(setMatches)
        .catch(err => { if (!abort.signal.aborted) setSearchError(message(err)) })
    }, 400)
    return () => { clearTimeout(timer); abort.abort() }
  }, [title])

  return (
    <form className="card" onSubmit={submit(data => api('/titles', { method: 'POST', json: Object.fromEntries(data) }))}>
      <h2 className="font-bold">Submit Project Title</h2>
      <label className="block">Title
        <input className="input" name="title_text" value={title} onChange={e => setTitle(e.target.value)} required minLength={10} maxLength={255} />
      </label>
      <Alert text={searchError} />
      {matches.length > 0 && (
        <ul className="rounded bg-amber-50 p-2 text-sm">
          <li className="font-semibold">Similar titles</li>
          {matches.map(m => <li key={m.id}>{m.similarity_pct}% · {m.title_text} ({m.year_label})</li>)}
        </ul>
      )}
      <label className="block">Abstract (max 250 words)<textarea className="input" name="abstract" rows={4} required minLength={20} /></label>
      <label className="block">Keywords (comma separated)<input className="input" name="keywords" required minLength={3} /></label>
      <Alert text={error} />
      <button className="btn" disabled={busy}>Submit Title</button>
    </form>
  )
}

function Submissions({ subs, unlocked, done }: { subs: Submission[]; unlocked: boolean; done: () => Promise<void> }) {
  const { busy, error, submit } = useAction(done)

  function upload(data: FormData) {
    const file = data.get('file') as File
    if (!file.name) data.delete('file') // an empty file input still sends a blank file
    return api('/submissions', { method: 'POST', body: data })
  }

  return (
    <section className="card">
      <h2 className="font-bold">Versioned Submissions</h2>
      {unlocked ? (
        <form className="space-y-2" onSubmit={submit(upload)}>
          <label className="block">Milestone
            <select className="input" name="stage">
              {STAGES.map(s => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
            </select>
          </label>
          <label className="block">File (PDF or DOCX, max 20 MB)<input className="input" type="file" name="file" accept=".pdf,.docx" /></label>
          <label className="block">Or an HTTPS link<input className="input" type="url" name="external_url" /></label>
          <Alert text={error} />
          <button className="btn" disabled={busy}>{busy ? 'Uploading…' : 'Submit Draft'}</button>
        </form>
      ) : <p>Uploads unlock after an advisor is assigned.</p>}

      {subs.map(s => (
        <article key={s.id} className="border-t pt-2">
          <p className="font-medium">{s.stage.replace('_', ' ')} v{s.version_no} · {s.uploaded_by_name} · {new Date(s.created_at + 'Z').toLocaleString()}</p>
          {s.has_file && <a className="underline" href={`/api/v1/submissions/${s.id}/download`}>Download file</a>}
          {s.external_url?.startsWith('https://') && <a className="underline" href={s.external_url} target="_blank" rel="noreferrer">Open link</a>}
          {s.feedback ? (
            <div className="mt-1 rounded bg-slate-100 p-2">
              <Badge value={s.feedback.decision} /> {s.feedback.advisor_name} · {new Date(s.feedback.created_at + 'Z').toLocaleString()}
              <p className="whitespace-pre-wrap">{s.feedback.comment}</p>
            </div>
          ) : <p className="text-sm">Waiting for review</p>}
        </article>
      ))}
    </section>
  )
}
