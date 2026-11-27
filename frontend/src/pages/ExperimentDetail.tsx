import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ErrorBar, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { ErrorBox, Field, Kpi, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { int, interval, pct, pts } from '../format'
import { useActor, useLoad } from '../hooks'

export default function ExperimentDetail() {
  const { id = '' } = useParams()
  const { data: e, error, loading, setData } = useLoad(() => api.experiment(id), [id])
  const [actor, setActor] = useActor('Priya Approver')
  const [decision, setDecision] = useState('')
  const [ack, setAck] = useState(false)
  const [err, setErr] = useState('')
  if (loading && !e) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!e) return null
  const x = e.analysis
  const conf = Math.round(x.confidence * 100)
  const bar = (v: typeof x.a, name: string) => ({ name, rate: v.rate ? Number(v.rate) * 100 : 0,
    err: v.interval && v.rate ? [Number(v.rate) * 100 - v.interval[0] * 100, v.interval[1] * 100 - Number(v.rate) * 100] : [0, 0] })
  const conclude = async () => {
    setErr('')
    try { setData(await api.conclude(e.id, { decision, acknowledge_insufficient: ack, actor })) } catch (ex) { setErr((ex as Error).message) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title={e.name} subtitle={<>{e.campaign_name} · {e.metric === 'ctr' ? 'click-through rate (clicks ÷ impressions)' : 'conversion rate (conversions ÷ clicks)'} · <StatusBadge status={e.status} /></>}
        actions={<Link className="btn-secondary" to="/experiments">All experiments</Link>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Variant A" value={pct(x.a.rate)} hint={`${int(x.a.successes)} / ${int(x.a.trials)} ${x.trial_unit} · ${interval(x.a.interval)}`} />
        <Kpi label="Variant B" value={pct(x.b.rate)} hint={`${int(x.b.successes)} / ${int(x.b.trials)} ${x.trial_unit} · ${interval(x.b.interval)}`} />
        <Kpi testId="kpi-diff" label={`B − A (${conf}% CI)`} value={pts(x.difference?.b_minus_a)} hint={x.difference ? `${pts(x.difference.low)} to ${pts(x.difference.high)}` : 'no data'} />
        <Kpi testId="kpi-verdict" label="Verdict" value={<StatusBadge status={x.verdict} />} hint={`p = ${x.p_value === null ? '—' : x.p_value < 0.0001 ? '< 0.0001' : x.p_value.toFixed(4)} (reference only)`} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Rates with intervals" subtitle={`${conf}% Wilson intervals`}>
          <div className="h-64" data-testid="experiment-chart">
            <ResponsiveContainer>
              <BarChart data={[bar(x.a, 'A'), bar(x.b, 'B')]} margin={{ top: 10, right: 10 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="name" /><YAxis tickFormatter={(v) => `${v}%`} />
                <Tooltip formatter={(v: number) => `${v.toFixed(3)}%`} />
                <Bar dataKey="rate" fill="#4f46e5" isAnimationActive={false}><ErrorBar dataKey="err" width={14} stroke="#0f172a" /></Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Section>
        <Section title="What this means" testId="explanation">
          <p className="text-sm text-slate-700">{x.explanation}</p>
          {x.warnings.map((w) => <p key={w} className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{w}</p>)}
          <dl className="mt-4 grid grid-cols-2 gap-3">
            <Field label="Hypothesis">{e.hypothesis}</Field><Field label="Minimum sample per variant">{int(e.min_sample)} {x.trial_unit}</Field>
            <Field label="Sample ratio (B/A)">{x.sample_ratio ?? '—'}</Field><Field label="Relative lift">{x.difference?.relative_lift == null ? '—' : pct(x.difference.relative_lift, 1)}</Field>
            <Field label="Days used A / B">{x.data.a.rows_used} / {x.data.b.rows_used}</Field><Field label="Days excluded (missing)">{x.data.a.rows_excluded_missing} / {x.data.b.rows_excluded_missing}</Field>
          </dl>
          <p className="mt-3 text-xs text-slate-500">Variant A: <Link className="text-indigo-700 hover:underline" to={`/assets/${e.variant_a.id}`}>{e.variant_a.headline}</Link> · Variant B: <Link className="text-indigo-700 hover:underline" to={`/assets/${e.variant_b.id}`}>{e.variant_b.headline}</Link></p>
        </Section>
      </div>
      <Section title="Decision" subtitle="A person records what to do; the system only reports the evidence">
        {e.status === 'concluded' ? <p className="text-sm" data-testid="concluded">Concluded by <strong>{e.decided_by}</strong>: {e.decision}</p> : (
          <div className="grid gap-3 md:grid-cols-3">
            <div className="md:col-span-2"><label className="label" htmlFor="c-dec">Decision</label><input id="c-dec" className="input" value={decision} onChange={(ev) => setDecision(ev.target.value)} placeholder="e.g. Roll out variant B for the rest of the campaign" /></div>
            <div><label className="label" htmlFor="c-actor">Your name (demo)</label><input id="c-actor" className="input" value={actor} onChange={(ev) => setActor(ev.target.value)} /></div>
            {x.verdict === 'insufficient_data' && <label className="flex items-center gap-2 text-sm md:col-span-2"><input type="checkbox" checked={ack} onChange={(ev) => setAck(ev.target.checked)} />I understand there is not enough data for a reliable decision</label>}
            <div><button className="btn-primary" disabled={decision.length < 3 || !actor} onClick={conclude} data-testid="conclude">Record decision</button></div>
            <div className="md:col-span-3"><ErrorBox message={err} /></div>
          </div>
        )}
      </Section>
    </div>
  )
}
