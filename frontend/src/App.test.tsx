import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Advisor from './Advisor'
import { MarksTab } from './MarksArchive'
import Student from './Student'

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('SRD §15 Critical UI Flows', () => {
  it('updates live similarity matches as a student types a title', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      const url = String(input)
      if (url.endsWith('/teams/mine')) {
        return jsonResponse({
          id: 1,
          team_name: 'Team Alpha',
          year_label: '2019 E.C.',
          advisor_name: null,
          members: [{ id: 1, full_name: 'Abebe Kebede', email: 's1@amu.edu.et' }],
        })
      }
      if (url.endsWith('/titles/mine')) return jsonResponse([])
      if (url.endsWith('/submissions')) return jsonResponse([])
      if (url.endsWith('/defenses')) return jsonResponse([])
      if (url.endsWith('/marks/1')) return jsonResponse({ detail: 'Not found' }, 404)
      if (url.includes('/titles/similar?q=')) {
        return jsonResponse([
          {
            id: 9,
            title_text: 'AI-Based Coffee Leaf Disease Detection System',
            year_label: '2018 E.C.',
            similarity_pct: 78.4,
          },
        ])
      }
      throw new Error(`Unexpected fetch: ${url}`)
    })

    render(<Student />)
    const input = await screen.findByLabelText('Title')
    fireEvent.change(input, { target: { value: 'Coffee Leaf Disease' } })

    expect(await screen.findByText(/78\.4% · AI-Based Coffee Leaf Disease Detection System \(2018 E\.C\.\)/, {}, { timeout: 2000 })).toBeTruthy()
  })

  it('transitions advisor 3-button feedback and saves immutable decision', async () => {
    let saved = false
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/assignments/my-teams')) {
        return jsonResponse([{ team_id: 2, team_name: 'Team Beta', approved_title: 'Smart Irrigation' }])
      }
      if (url.endsWith('/submissions')) {
        return jsonResponse([
          {
            id: 10,
            team_id: 2,
            stage: 'PROPOSAL',
            version_no: 1,
            has_file: false,
            external_url: 'https://example.com/prop',
            uploaded_by_name: 'Sara',
            created_at: '2027-01-01T09:00:00',
            feedback: saved
              ? { decision: 'MINOR_FIX', comment: 'Clarify dataset size.', advisor_name: 'Dr. Alemu', created_at: '2027-01-01T10:00:00' }
              : null,
          },
        ])
      }
      if (url.endsWith('/submissions/10/feedback') && init?.method === 'PATCH') {
        saved = true
        return jsonResponse({ id: 10 })
      }
      throw new Error(`Unexpected fetch: ${url}`)
    })

    render(<Advisor />)
    fireEvent.click(await screen.findByRole('button', { name: 'Team Beta' }))

    const minorFix = screen.getByRole('button', { name: 'Minor Fix' })
    const saveBtn = screen.getByRole('button', { name: 'Save Feedback' }) as HTMLButtonElement
    expect(saveBtn.disabled).toBe(true)

    fireEvent.click(minorFix)
    expect(minorFix.getAttribute('aria-pressed')).toBe('true')

    fireEvent.change(screen.getByLabelText('Revision notes'), { target: { value: 'Clarify dataset size.' } })
    expect(saveBtn.disabled).toBe(false)
    fireEvent.click(saveBtn)

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/submissions/10/feedback',
      expect.objectContaining({ method: 'PATCH' }),
    ))
    expect(await screen.findByText('Clarify dataset size.')).toBeTruthy()
  })

  it('auto-calculates total marks inline and keeps Finalize gated until saved', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      const url = String(input)
      if (url.endsWith('/marks')) {
        return jsonResponse([
          {
            team_id: 5,
            team_name: 'Team Gamma',
            title: 'Amharic NLP',
            advisor_name: 'Dr. Alemu',
            members: ['Abebe'],
            start_time: '2027-06-15T09:00:00',
            room: 'Hall A',
            internal_examiner: 'Dr. Tadesse',
            external_examiner: 'Dr. Mekonnen',
            advisor_score: null,
            internal_score: null,
            external_score: null,
            total_score: null,
            status: null,
            finalized_at: null,
          },
        ])
      }
      throw new Error(`Unexpected fetch: ${url}`)
    })

    render(<MarksTab />)
    fireEvent.change(await screen.findByLabelText('Team Gamma advisor mark'), { target: { value: '35' } })
    fireEvent.change(screen.getByLabelText('Team Gamma internal mark'), { target: { value: '26' } })
    fireEvent.change(screen.getByLabelText('Team Gamma external mark'), { target: { value: '24' } })

    expect(screen.getByText('85')).toBeTruthy()
    expect((screen.getByRole('button', { name: /Save Draft \(1\)/ }) as HTMLButtonElement).disabled).toBe(false)
    expect((screen.getByRole('button', { name: /Finalize & Lock \(0\)/ }) as HTMLButtonElement).disabled).toBe(true)
  })
})
