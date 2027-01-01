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
