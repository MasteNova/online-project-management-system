import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, ApiError, type MarkRow, type Similar, type Submission, type Team, type Title } from './api'
import { Alert, Badge, message } from './ui'

const STAGES = ['PROPOSAL', 'CHAPTER_1', 'CHAPTER_2', 'CHAPTER_3', 'CHAPTER_4', 'CHAPTER_5', 'FINAL_REPORT']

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

function stageBadge(titles: Title[], subs: Submission[], marks: MarkRow | null): { label: string; status: string } {
  if (marks?.status === 'FINALIZED') {
    return { label: `Final Grade: ${marks.total_score}/100`, status: 'FINALIZED' }
  }
  if (subs.length > 0) {
    const latest = subs[0]
    return {
      label: `${latest.stage.replace('_', ' ')} v${latest.version_no}`,
      status: latest.feedback?.decision ?? 'PENDING',
    }
  }
  const approved = titles.find(t => t.status === 'APPROVED')
  if (approved) return { label: 'Title', status: 'APPROVED' }
  if (titles.length > 0) return { label: 'Title', status: titles[0].status }
  return { label: 'No Title Yet', status: 'PENDING' }
}

export default function Student() {
  const [team, setTeam] = useState<Team | null>()
  const [titles, setTitles] = useState<Title[]>([])
  const [subs, setSubs] = useState<Submission[]>([])
  const [defense, setDefense] = useState<MarkRow | null>(null)
  const [marks, setMarks] = useState<MarkRow | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const mine = await api<Team>('/teams/mine')
      const [t, s, defs, m] = await Promise.all([
        api<Title[]>('/titles/mine'),
        api<Submission[]>('/submissions'),
        api<MarkRow[]>('/defenses'),
        api<MarkRow>(`/marks/${mine.id}`).catch(err =>
          err instanceof ApiError && err.status === 404 ? null : Promise.reject(err),
        ),
      ])
      setTeam(mine)
      setTitles(t)
      setSubs(s)
      setDefense(defs[0] ?? null)
      setMarks(m)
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
  const stage = stageBadge(titles, subs, marks)

  return (
    <>
      <section className="card">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-bold">{team.team_name} · {team.year_label}</h2>
            <p className="text-sm">Advisor: <strong>{team.advisor_name ?? 'Not assigned yet'}</strong></p>
            <p className="text-sm text-slate-600">Members: {team.members.map(m => m.full_name).join(', ')}</p>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <span className="font-medium">{stage.label}</span>
            <Badge value={stage.status} />
          </div>
        </div>
        {titles.map(t => (
          <div key={t.id} className="border-t pt-2">
            <Badge value={t.status} /> <span className="font-medium">{t.title_text}</span>
            {t.decision_note && <p className="text-sm text-slate-700">Coordinator: {t.decision_note}</p>}
          </div>
        ))}
      </section>

      {(defense || marks) && (
        <section className="card">
          <h2 className="font-bold">Defense &amp; Final Result</h2>
          {defense?.start_time && (
            <p className="text-sm">
              <strong>Defense Slot:</strong> {new Date(defense.start_time).toLocaleString()} · Room: <strong>{defense.room}</strong>
              {' · '}Examiners: {defense.internal_examiner} (Internal), {defense.external_examiner} (External)
            </p>
          )}
          {marks ? (
            <div className="rounded bg-green-50 p-3 text-sm space-y-1">
              <p className="font-semibold text-green-900">
                Finalized Total: {marks.total_score} / 100
              </p>
              <p className="text-green-900">
                Advisor: {marks.advisor_score} · Internal Examiner: {marks.internal_score} · External Examiner: {marks.external_score}
              </p>
            </div>
          ) : (
            <p className="text-sm text-slate-600">Finalized marks will appear here after Coordinator sign-off.</p>
          )}
        </section>
      )}

      {!approved && <TitleForm done={load} />}
      <Submissions subs={subs} unlocked={!!team.advisor_name} locked={marks?.status === 'FINALIZED'} done={load} />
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
    const abort = new AbortController()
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

function Submissions({
  subs,
  unlocked,
  locked,
  done,
}: {
  subs: Submission[]
  unlocked: boolean
  locked: boolean
  done: () => Promise<void>
}) {
  const { busy, error, submit } = useAction(done)

  function upload(data: FormData) {
    const file = data.get('file') as File
    if (!file || !file.name) data.delete('file')
    return api('/submissions', { method: 'POST', body: data })
  }

  return (
    <section className="card">
      <h2 className="font-bold">Versioned Submissions</h2>
      {locked ? (
        <p className="text-sm text-slate-600">Project finalized and archived — new uploads are locked.</p>
      ) : unlocked ? (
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
      ) : <p className="text-sm text-slate-600">Uploads unlock after an advisor is assigned.</p>}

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
          ) : <p className="text-sm text-slate-600">Waiting for review</p>}
        </article>
      ))}
    </section>
  )
}
