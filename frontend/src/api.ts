export type Role = 'STUDENT' | 'ADVISOR' | 'COORDINATOR'
export interface User { id: number; full_name: string; email: string; role: Role; active_year: { id: number; label: string } | null }
export interface Team { id: number; team_name: string; year_label: string; advisor_name: string | null; members: { id: number; full_name: string; email: string }[] }
export interface Title { id: number; title_text: string; status: string; decision_note: string | null }
export interface Similar { id: number; title_text: string; year_label: string; similarity_pct: number }
export interface Submission {
  id: number; stage: string; version_no: number; has_file: boolean; external_url: string | null
  uploaded_by_name: string; created_at: string
  feedback: { decision: string; comment: string; advisor_name: string; created_at: string } | null
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init
  if (json !== undefined) {
    rest.body = JSON.stringify(json)
    rest.headers = { 'Content-Type': 'application/json' }
  }
  const res = await fetch(`/api/v1${path}`, rest)
  if (!res.ok) {
    const body: { detail?: string | { msg: string }[] } = await res.json().catch(() => ({}))
    const detail = Array.isArray(body.detail) ? body.detail.map(d => d.msg).join(' ') : body.detail
    throw new ApiError(res.status, detail || 'Something went wrong. Check your connection and try again.')
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}


export interface AcademicYear {
  id: number
  label: string
  start_date: string
  end_date: string
  is_active: boolean
}

export interface MarkRow {
  team_id: number
  team_name: string
  title: string | null
  advisor_name: string | null
  members: string[]
  start_time: string | null
  room: string | null
  internal_examiner: string | null
  external_examiner: string | null
  advisor_score: number | null
  internal_score: number | null
  external_score: number | null
  total_score: number | null
  status: string | null
  finalized_at: string | null
}

export interface ArchiveItem {
  team_id: number
  team_name: string
  year_label: string
  title: string | null
  abstract: string | null
  keywords: string | null
  advisor_name: string | null
  members: string[]
  total_score: number
  finalized_at: string
  final_url: string | null
  final_submission_id: number | null
}
