import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, type AcademicYear, type ArchiveItem, type MarkRow } from './api'
import { Alert, Badge, message } from './ui'

interface ScoreDraft { advisor: string; internal: string; external: string }

const numOrZero = (v: string) => {
  const x = Number(v)
  return v.trim() !== '' && Number.isFinite(x) ? x : 0
}

function isDirty(r: MarkRow, d: ScoreDraft | undefined): boolean {
  if (!d || r.status === 'FINALIZED' || !r.start_time) return false
  if (r.status === null) return d.advisor !== '' || d.internal !== '' || d.external !== ''
  return (
    d.advisor.trim() === '' || Number(d.advisor) !== r.advisor_score ||
    d.internal.trim() === '' || Number(d.internal) !== r.internal_score ||
    d.external.trim() === '' || Number(d.external) !== r.external_score
  )
}

export function MarksTab() {
  const [rows, setRows] = useState<MarkRow[]>()
  const [drafts, setDrafts] = useState<Record<number, ScoreDraft>>({})
  const [selected, setSelected] = useState<number[]>([])
  const [editingDefense, setEditingDefense] = useState<number | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    try {
      const data = await api<MarkRow[]>('/marks')
      const next: Record<number, ScoreDraft> = {}
      for (const r of data) {
        next[r.team_id] = {
          advisor: r.advisor_score?.toString() ?? '',
          internal: r.internal_score?.toString() ?? '',
          external: r.external_score?.toString() ?? '',
        }
      }
      setRows(data)
      setDrafts(next)
      setSelected([])
      setConfirming(false)
      setError('')
    } catch (err) {
      setError(message(err))
    }
  }, [])

  useEffect(() => { void load() }, [load])

  function setScore(teamId: number, field: keyof ScoreDraft, value: string) {
    setDrafts(prev => ({ ...prev, [teamId]: { ...prev[teamId], [field]: value } }))
    setNotice('')
    setConfirming(false)
  }

  function toggleSelect(teamId: number) {
    setSelected(prev => (prev.includes(teamId) ? prev.filter(id => id !== teamId) : [...prev, teamId]))
    setConfirming(false)
  }

  async function saveDraft() {
    if (!rows) return
    const dirty = rows.filter(r => isDirty(r, drafts[r.team_id]))
    if (dirty.length === 0) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api('/marks/bulk', {
        method: 'PUT',
        json: {
          rows: dirty.map(r => ({
            team_id: r.team_id,
            advisor_score: numOrZero(drafts[r.team_id].advisor),
            internal_score: numOrZero(drafts[r.team_id].internal),
            external_score: numOrZero(drafts[r.team_id].external),
          })),
        },
      })
      await load()
      setNotice(`Saved draft marks for ${dirty.length} team(s).`)
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  async function finalizeSelected() {
    if (selected.length === 0) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api('/marks/finalize', {
        method: 'POST',
        json: { team_ids: selected, confirm: true },
      })
      await load()
      setNotice(`Finalized and locked ${selected.length} team(s). Promoted to Archive.`)
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  if (!rows) return error ? <Alert text={error} /> : <p>Loading…</p>

  const dirtyCount = rows.filter(r => isDirty(r, drafts[r.team_id])).length
  const scheduleTarget = rows.find(r => r.team_id === editingDefense)

  return (
    <>
      <section className="card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-bold">Defense Schedule &amp; Marks (40 / 30 / 30)</h2>
          <div className="flex flex-wrap gap-2 text-sm">
            <a className="rounded border border-slate-300 bg-white px-3 py-1.5" href="/api/v1/exports/marks.csv">
              Download CSV / Excel
            </a>
            <a className="rounded border border-slate-300 bg-white px-3 py-1.5" href="/print/marks" target="_blank" rel="noreferrer">
              Print PDF Sign-Off Sheet
            </a>
          </div>
        </div>

        <Alert text={error} />
        {notice && <p className="rounded bg-green-50 p-2 text-sm text-green-900">{notice}</p>}

        {rows.length === 0 ? (
          <p className="text-sm text-slate-600">No eligible teams yet (teams need an approved title and an assigned advisor).</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b">
                  <th className="p-2">Lock</th>
                  <th className="p-2">Team &amp; Title</th>
                  <th className="p-2">Defense Slot</th>
                  <th className="p-2">Advisor (40)</th>
                  <th className="p-2">Internal (30)</th>
                  <th className="p-2">External (30)</th>
                  <th className="p-2">Total</th>
                  <th className="p-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(r => {
                  const d = drafts[r.team_id] ?? { advisor: '', internal: '', external: '' }
                  const locked = r.status === 'FINALIZED'
                  const scheduled = !!r.start_time
                  const dirty = isDirty(r, d)
                  const total = Math.round((numOrZero(d.advisor) + numOrZero(d.internal) + numOrZero(d.external)) * 100) / 100
                  const canSelect = r.status === 'DRAFT' && !dirty

                  return (
                    <tr key={r.team_id} className="border-b align-top">
                      <td className="p-2">
                        <input
                          type="checkbox"
                          aria-label={`Select ${r.team_name} to finalize`}
                          disabled={!canSelect}
                          checked={selected.includes(r.team_id)}
                          onChange={() => toggleSelect(r.team_id)}
                        />
                      </td>
                      <td className="p-2">
                        <p className="font-medium">{r.team_name}</p>
                        <p className="text-xs text-slate-600">{r.title}</p>
                        <p className="text-xs text-slate-500">Advisor: {r.advisor_name}</p>
                      </td>
                      <td className="p-2 text-xs">
                        {scheduled ? (
                          <>
                            <p>{new Date(r.start_time!).toLocaleString()} · {r.room}</p>
                            <p className="text-slate-600">Int: {r.internal_examiner}</p>
                            <p className="text-slate-600">Ext: {r.external_examiner}</p>
                          </>
                        ) : (
                          <p className="text-amber-800">Not scheduled</p>
                        )}
                        {!locked && (
                          <button type="button" className="mt-1 underline" onClick={() => setEditingDefense(r.team_id)}>
                            {scheduled ? 'Edit slot' : 'Schedule defense'}
                          </button>
                        )}
                      </td>
                      <td className="p-2">
                        <input
                          type="number" min={0} max={40} step="0.5"
                          aria-label={`${r.team_name} advisor mark`}
                          className="input w-20"
                          disabled={!scheduled || locked}
                          value={d.advisor}
                          onChange={e => setScore(r.team_id, 'advisor', e.target.value)}
                        />
                      </td>
                      <td className="p-2">
                        <input
                          type="number" min={0} max={30} step="0.5"
                          aria-label={`${r.team_name} internal mark`}
                          className="input w-20"
                          disabled={!scheduled || locked}
                          value={d.internal}
                          onChange={e => setScore(r.team_id, 'internal', e.target.value)}
                        />
                      </td>
                      <td className="p-2">
                        <input
                          type="number" min={0} max={30} step="0.5"
                          aria-label={`${r.team_name} external mark`}
                          className="input w-20"
                          disabled={!scheduled || locked}
                          value={d.external}
                          onChange={e => setScore(r.team_id, 'external', e.target.value)}
                        />
                      </td>
                      <td className="p-2 font-semibold">{scheduled ? total : '—'}</td>
                      <td className="p-2">
                        {r.status ? <Badge value={r.status} /> : <span className="text-xs text-slate-500">NONE</span>}
                        {dirty && <p className="mt-1 text-xs text-amber-800">Unsaved</p>}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <button type="button" className="btn" disabled={busy || dirtyCount === 0} onClick={saveDraft}>
            {busy ? 'Saving…' : `Save Draft${dirtyCount > 0 ? ` (${dirtyCount})` : ''}`}
          </button>

          {!confirming ? (
            <button
              type="button"
              className="rounded bg-slate-900 px-4 py-2 font-medium text-white disabled:opacity-50"
              disabled={busy || selected.length === 0}
              onClick={() => setConfirming(true)}
            >
              Finalize &amp; Lock ({selected.length})
            </button>
          ) : (
            <div className="flex flex-wrap items-center gap-2 rounded border border-red-300 bg-red-50 px-3 py-2 text-sm">
              <span className="font-medium text-red-900">Lock {selected.length} team(s) permanently?</span>
              <button type="button" className="rounded bg-red-700 px-3 py-1 text-white" disabled={busy} onClick={finalizeSelected}>
                Confirm Lock
              </button>
              <button type="button" className="underline" disabled={busy} onClick={() => setConfirming(false)}>
                Cancel
              </button>
            </div>
          )}
        </div>
      </section>

      {scheduleTarget && (
        <ScheduleForm
          key={scheduleTarget.team_id}
          row={scheduleTarget}
          close={() => setEditingDefense(null)}
          done={async () => { setEditingDefense(null); await load() }}
        />
      )}
    </>
  )
}

function ScheduleForm({ row, close, done }: { row: MarkRow; close: () => void; done: () => Promise<void> }) {
  const [startTime, setStartTime] = useState(row.start_time ? row.start_time.slice(0, 16) : '')
  const [room, setRoom] = useState(row.room ?? '')
  const [internalExaminer, setInternalExaminer] = useState(row.internal_examiner ?? '')
  const [externalExaminer, setExternalExaminer] = useState(row.external_examiner ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api(`/defenses/${row.team_id}`, {
        method: 'PUT',
        json: {
          start_time: startTime,
          room,
          internal_examiner: internalExaminer,
          external_examiner: externalExaminer,
        },
      })
      await done()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card" onSubmit={save}>
      <div className="flex items-center justify-between">
        <h3 className="font-bold">Schedule Defense — {row.team_name}</h3>
        <button type="button" className="underline text-sm" onClick={close}>Cancel</button>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm">Date &amp; Time
          <input className="input" type="datetime-local" required value={startTime} onChange={e => setStartTime(e.target.value)} />
        </label>
        <label className="block text-sm">Room / Venue
          <input className="input" required maxLength={50} value={room} onChange={e => setRoom(e.target.value)} />
        </label>
        <label className="block text-sm">Internal Examiner Name
          <input className="input" required maxLength={100} value={internalExaminer} onChange={e => setInternalExaminer(e.target.value)} />
        </label>
        <label className="block text-sm">External Examiner Name
          <input className="input" required maxLength={100} value={externalExaminer} onChange={e => setExternalExaminer(e.target.value)} />
        </label>
      </div>
      <Alert text={error} />
      <button className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save Defense Slot'}</button>
    </form>
  )
}

export function ArchiveTab() {
  const [items, setItems] = useState<ArchiveItem[]>()
  const [years, setYears] = useState<AcademicYear[]>([])
  const [q, setQ] = useState('')
  const [yearId, setYearId] = useState('')
  const [error, setError] = useState('')

  const queryString = (() => {
    const p = new URLSearchParams()
    if (q.trim()) p.set('q', q.trim())
    if (yearId) p.set('year_id', yearId)
    const s = p.toString()
    return s ? `?${s}` : ''
  })()

  const load = useCallback(async () => {
    try {
      const [arch, yrs] = await Promise.all([
        api<ArchiveItem[]>(`/archive${queryString}`),
        api<AcademicYear[]>('/academic-years'),
      ])
      setItems(arch)
      setYears(yrs)
      setError('')
    } catch (err) {
      setError(message(err))
    }
  }, [queryString])

  useEffect(() => { void load() }, [load])

  return (
    <section className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-bold">Academic Year Project Archive</h2>
        <div className="flex flex-wrap gap-2 text-sm">
          <a className="rounded border border-slate-300 bg-white px-3 py-1.5" href={`/api/v1/exports/archive.csv${queryString}`}>
            Download CSV / Excel
          </a>
          <a className="rounded border border-slate-300 bg-white px-3 py-1.5" href="/print/marks" target="_blank" rel="noreferrer">
            Print PDF Sign-Off Sheet
          </a>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <input
          className="input max-w-xs"
          placeholder="Search title or keywords…"
          value={q}
          onChange={e => setQ(e.target.value)}
        />
        <select className="input max-w-xs" aria-label="Filter by academic year" value={yearId} onChange={e => setYearId(e.target.value)}>
          <option value="">All Academic Years</option>
          {years.map(y => <option key={y.id} value={y.id}>{y.label}</option>)}
        </select>
      </div>

      <Alert text={error} />
      {!items ? !error && <p>Loading…</p> : items.length === 0 ? (
        <p className="text-sm text-slate-600">No finalized projects match this filter yet.</p>
      ) : (
        <div className="space-y-3">
          {items.map(item => (
            <article key={item.team_id} className="border-t pt-3 space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold">{item.title ?? item.team_name}</h3>
                <span className="rounded bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-900">
                  {item.year_label} · {item.total_score}/100
                </span>
              </div>
              <p className="text-sm text-slate-700">
                Team: {item.team_name} · Advisor: {item.advisor_name ?? '—'} · Members: {item.members.join(', ')}
              </p>
              {item.keywords && <p className="text-xs text-slate-500">Keywords: {item.keywords}</p>}
              {item.abstract && <p className="text-sm text-slate-700">{item.abstract}</p>}
              <div className="flex flex-wrap gap-3 text-sm pt-1">
                {item.final_submission_id && (
                  <a className="underline" href={`/api/v1/submissions/${item.final_submission_id}/download`}>
                    Download Final Report
                  </a>
                )}
                {item.final_url?.startsWith('https://') && (
                  <a className="underline" href={item.final_url} target="_blank" rel="noreferrer">
                    Open External Artifact
                  </a>
                )}
                <span className="text-xs text-slate-500">
                  Finalized {new Date(item.finalized_at + 'Z').toLocaleDateString()}
                </span>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
