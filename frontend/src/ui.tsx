export function Badge({ value }: { value: string }) {
  const color =
    value === 'APPROVED' || value === 'FINALIZED' ? 'bg-green-100 text-green-900'
    : value === 'REWRITE' || value === 'REJECTED' ? 'bg-red-100 text-red-900'
    : 'bg-amber-100 text-amber-900'
  return <span className={`rounded-full px-2 py-1 text-xs font-semibold ${color}`}>{value.replace('_', ' ')}</span>
}

export function Alert({ text }: { text: string }) {
  return text ? <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-800">{text}</p> : null
}

export const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong.')
