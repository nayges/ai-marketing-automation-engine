import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, saveBlob } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { CHANNEL_LABEL, dt } from '../format'
import { useActor, useLoad } from '../hooks'
import type { ScheduleRec } from '../types'

const DOT: Record<string, string> = { ready: 'border-emerald-300 bg-emerald-50', awaiting_approval: 'border-sky-300 bg-sky-50', at_risk: 'border-rose-300 bg-rose-50',
  missed: 'border-rose-400 bg-rose-100', published_manually: 'border-indigo-300 bg-indigo-50', cancelled: 'border-slate-200 bg-slate-50 line-through' }

function monthGrid(year: number, month: number) {
  const first = new Date(year, month, 1)
  const start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7))
  return Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d })
}
const key = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`

export default function Calendar() {
  const { data, error, loading, reload } = useLoad(api.schedules)
  const [cursor, setCursor] = useState(() => { const n = new Date(); return { y: n.getFullYear(), m: n.getMonth() } })
  const [actor, setActor] = useActor('Sam Marketer')
  const [err, setErr] = useState('')
  const byDay = useMemo(() => {
    const m: Record<string, ScheduleRec[]> = {}
    for (const s of data ?? []) (m[key(new Date(s.publish_at))] ??= []).push(s)
    return m
  }, [data])
  if (loading && !data) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!data) return null
  const days = monthGrid(cursor.y, cursor.m)
  const title = new Date(cursor.y, cursor.m, 1).toLocaleDateString('en-CA', { month: 'long', year: 'numeric' })
  const shift = (n: number) => setCursor(({ y, m }) => { const d = new Date(y, m + n, 1); return { y: d.getFullYear(), m: d.getMonth() } })
  const act = async (fn: () => Promise<unknown>) => { setErr(''); try { await fn(); reload() } catch (e) { setErr((e as Error).message) } }
  const upcoming = data.filter((s) => s.status === 'planned').sort((a, b) => a.publish_at.localeCompare(b.publish_at))
  return (
    <div className="space-y-6">
      <PageHeader title="Approval calendar" subtitle="Planned slots with their approval deadline. Nothing is posted automatically: after posting by hand, a person marks the slot as published (only possible while the approved version is unchanged)."
        actions={<button className="btn-secondary" onClick={async () => saveBlob(await api.calendarIcs(), 'marketing-calendar.ics')}>Download .ics</button>} />
      <div className="flex flex-wrap gap-3 text-xs">{Object.keys(DOT).map((k) => <span key={k} className={`rounded border px-2 py-0.5 ${DOT[k]}`}>{k.replace(/_/g, ' ')}</span>)}</div>
      <Section title={title} actions={<div className="flex gap-2"><button className="btn-secondary px-3 py-1" aria-label="Previous month" onClick={() => shift(-1)}>←</button><button className="btn-secondary px-3 py-1" aria-label="Next month" onClick={() => shift(1)}>→</button></div>} testId="calendar">
        <div className="grid grid-cols-7 gap-px overflow-hidden rounded-lg border border-slate-200 bg-slate-200 text-xs">
          {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => <div key={d} className="bg-slate-50 px-2 py-1 font-semibold text-slate-500">{d}</div>)}
          {days.map((d) => (
            <div key={key(d)} className={`min-h-20 bg-white p-1 ${d.getMonth() !== cursor.m ? 'text-slate-300' : ''}`}>
              <div className={`mb-1 ${key(d) === key(new Date()) ? 'font-bold text-indigo-700' : ''}`}>{d.getDate()}</div>
              {(byDay[key(d)] ?? []).map((s) => (
                <Link key={s.id} to={`/assets/${s.asset_id}`} title={`${s.state.replace(/_/g, ' ')} · ${s.headline}`} className={`mb-0.5 block truncate rounded border px-1 ${DOT[s.state] ?? ''}`} data-testid={`slot-${s.id}`}>
                  {new Date(s.publish_at).toLocaleTimeString('en-CA', { hour: '2-digit', minute: '2-digit' })} {CHANNEL_LABEL[s.channel]} {s.variant}
                </Link>
              ))}
            </div>
          ))}
        </div>
      </Section>
      <Section title="Upcoming slots" subtitle="Approval is due before the deadline; slots past it without approval are at risk">
        <div className="mb-3 flex items-center gap-2 text-sm"><label htmlFor="c-actor">Your name (demo)</label><input id="c-actor" className="input w-56" value={actor} onChange={(e) => setActor(e.target.value)} /></div>
        <ErrorBox message={err} />
        {!upcoming.length ? <Empty title="No planned slots" /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200" data-testid="upcoming">
              <thead><tr><th className="th">Publish at</th><th className="th">State</th><th className="th">Approval due</th><th className="th">Asset</th><th className="th">Actions</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{upcoming.map((s) => (
                <tr key={s.id}>
                  <td className="td whitespace-nowrap">{dt(s.publish_at)}</td><td className="td"><StatusBadge status={s.state} /></td><td className="td whitespace-nowrap">{dt(s.approval_due)}</td>
                  <td className="td"><Link className="text-indigo-700 hover:underline" to={`/assets/${s.asset_id}`}>{s.headline}</Link><div className="text-xs text-slate-500">{s.campaign_name} · {CHANNEL_LABEL[s.channel]} {s.variant} · asset {s.asset_status.replace(/_/g, ' ')}</div></td>
                  <td className="td"><div className="flex flex-wrap gap-1">
                    <button className="btn-secondary px-2 py-1 text-xs" disabled={!s.approved || !actor} title={s.approved ? 'Record that you posted it' : 'Only approved, unchanged content'} onClick={() => act(() => api.markPublished(s.id, actor))} data-testid={`mark-${s.id}`}>Mark posted</button>
                    <button className="btn-danger px-2 py-1 text-xs" disabled={!actor} onClick={() => act(() => api.cancelSchedule(s.id, actor, 'Cancelled from calendar'))}>Cancel</button>
                  </div></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}
