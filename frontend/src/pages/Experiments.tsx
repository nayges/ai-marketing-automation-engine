import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { int, pct, pts } from '../format'
import { useActor, useLoad } from '../hooks'

export default function Experiments() {
  const { data, error, loading, reload } = useLoad(api.experiments)
  const camps = useLoad(api.campaigns)
  const [show, setShow] = useState(false)
  if (loading && !data) return <Loading />
  if (error) return <ErrorBox message={error} />
  return (
    <div className="space-y-6">
      <PageHeader title="A/B experiments" subtitle="Each variant's rate gets a Wilson interval; the difference B − A gets Newcombe's interval, which handles unequal sample sizes. A verdict needs the minimum sample on both sides."
        actions={<button className="btn-secondary" onClick={() => setShow((v) => !v)}>{show ? 'Close' : 'New experiment'}</button>} />
      {show && camps.data && <NewExperiment campaigns={camps.data.map((c) => ({ id: c.id, name: c.name }))} onDone={() => { setShow(false); reload() }} />}
      {!data?.length ? <Empty title="No experiments yet" /> : (
        <div className="overflow-x-auto card p-0">
          <table className="min-w-full divide-y divide-slate-200" data-testid="experiments-table">
            <thead><tr><th className="th">Experiment</th><th className="th">Metric</th><th className="th">A</th><th className="th">B</th><th className="th">B − A (95% CI)</th><th className="th">Verdict</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{data.map((e) => {
              const x = e.analysis
              return (
                <tr key={e.id}>
                  <td className="td"><Link className="font-medium text-indigo-700 hover:underline" to={`/experiments/${e.id}`}>{e.name}</Link><div className="text-xs text-slate-500">{e.campaign_name} · <StatusBadge status={e.status} /></div></td>
                  <td className="td">{e.metric === 'ctr' ? 'CTR' : 'Conversion'}</td>
                  <td className="td">{pct(x.a.rate)}<div className="text-xs text-slate-500">n {int(x.a.trials)}</div></td>
                  <td className="td">{pct(x.b.rate)}<div className="text-xs text-slate-500">n {int(x.b.trials)}</div></td>
                  <td className="td">{pts(x.difference?.b_minus_a)}<div className="text-xs text-slate-500">{x.difference ? `${pts(x.difference.low)} to ${pts(x.difference.high)}` : '—'}</div></td>
                  <td className="td"><StatusBadge status={x.verdict} />{x.warnings.length > 0 && <div className="text-xs text-amber-700">{x.warnings.length} warning(s)</div>}</td>
                </tr>
              )
            })}</tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function NewExperiment({ campaigns, onDone }: { campaigns: { id: number; name: string }[]; onDone: () => void }) {
  const [actor] = useActor('Sam Marketer')
  const [campaign, setCampaign] = useState(campaigns[0]?.id ?? 0)
  const assets = useLoad(() => api.assets(`?campaign_id=${campaign}`), [campaign])
  const [f, setF] = useState({ name: '', hypothesis: '', metric: 'ctr', a: '', b: '' })
  const [err, setErr] = useState('')
  const save = async () => {
    setErr('')
    try { await api.createExperiment({ campaign_id: campaign, name: f.name, hypothesis: f.hypothesis, metric: f.metric, variant_a_id: Number(f.a), variant_b_id: Number(f.b), actor }); onDone() } catch (e) { setErr((e as Error).message) }
  }
  const opts = assets.data?.map((a) => <option key={a.id} value={a.id}>#{a.id} {a.channel} {a.variant}: {a.headline.slice(0, 40)}</option>)
  return (
    <Section title="New experiment">
      <div className="grid gap-3 md:grid-cols-3">
        <div><label className="label" htmlFor="x-c">Campaign</label><select id="x-c" className="input" value={campaign} onChange={(e) => setCampaign(Number(e.target.value))}>{campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
        <div><label className="label" htmlFor="x-n">Name</label><input id="x-n" className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
        <div><label className="label" htmlFor="x-m">Metric</label><select id="x-m" className="input" value={f.metric} onChange={(e) => setF({ ...f, metric: e.target.value })}><option value="ctr">Click-through rate</option><option value="conversion_rate">Conversion rate</option></select></div>
        <div className="md:col-span-3"><label className="label" htmlFor="x-h">Hypothesis</label><input id="x-h" className="input" value={f.hypothesis} onChange={(e) => setF({ ...f, hypothesis: e.target.value })} /></div>
        <div><label className="label" htmlFor="x-a">Variant A</label><select id="x-a" className="input" value={f.a} onChange={(e) => setF({ ...f, a: e.target.value })}><option value="">—</option>{opts}</select></div>
        <div><label className="label" htmlFor="x-b">Variant B</label><select id="x-b" className="input" value={f.b} onChange={(e) => setF({ ...f, b: e.target.value })}><option value="">—</option>{opts}</select></div>
        <div className="flex items-end"><button className="btn-primary w-full" disabled={!f.a || !f.b || !f.name} onClick={save}>Create</button></div>
      </div>
      <ErrorBox message={err} />
    </Section>
  )
}
