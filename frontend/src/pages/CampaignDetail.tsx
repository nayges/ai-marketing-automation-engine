import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, Field, GeneratorBadge, Kpi, Loading, PageHeader, Section, StatusBadge, Success } from '../components/ui'
import { CHANNEL_LABEL, day, interval, int, money, pct } from '../format'
import { useActor, useLoad } from '../hooks'
import type { Asset } from '../types'

export default function CampaignDetail() {
  const { id = '' } = useParams()
  const { data: c, error, loading, reload } = useLoad(() => api.campaign(id), [id])
  const segs = useLoad(api.segments)
  const [actor, setActor] = useActor('Sam Marketer')
  const [channel, setChannel] = useState('')
  const [segment, setSegment] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  if (loading && !c) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!c) return null
  const ch = channel || c.channels[0]
  const generate = async () => {
    setBusy(true); setErr(''); setMsg('')
    try {
      const r = await api.generate({ campaign_id: c.id, channel: ch, segment_id: segment ? Number(segment) : null, variants: ['A', 'B'], actor })
      const made = r.items.filter((i) => i.created).length
      setMsg(made ? `Generated ${made} draft(s) with the ${r.generator === 'template' ? 'template generator (mock, not AI)' : 'LLM adapter'}; brand checks ran automatically.` : 'These drafts already exist — nothing was generated twice.')
      reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const byChannel: Record<string, Asset[]> = {}
  for (const a of c.assets) (byChannel[a.channel] ??= []).push(a)
  const p = c.performance
  return (
    <div className="space-y-6">
      <PageHeader title={c.name} subtitle={<><StatusBadge status={c.status} /> {c.objective} · {day(c.start_date)} – {day(c.end_date)} · utm_campaign <code>{c.slug}</code></>}
        actions={<Link className="btn-secondary" to="/campaigns">All campaigns</Link>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Section title="Brief" testId="brief">
          <dl className="grid gap-3">
            <Field label="Product">{c.product}</Field><Field label="Key message">{c.key_message}</Field>
            <Field label="Proof point">{c.proof_point}</Field><Field label="Offer">{c.offer}</Field><Field label="Call to action">{c.cta}</Field>
            <Field label="Channels">{c.channels.map((x) => CHANNEL_LABEL[x]).join(', ')}</Field>
            <Field label="Landing page"><span className="break-all">{c.landing_url}</span></Field>
            <Field label="Budget">{money(c.budget, c.currency)}</Field><Field label="Created by">{c.created_by}</Field>
          </dl>
        </Section>
        <div className="space-y-6 lg:col-span-2">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Kpi label="Impressions" value={int(p.impressions)} hint={p.rows ? `${p.rows} daily rows` : 'no metrics yet'} />
            <Kpi label="CTR" value={pct(p.ctr)} hint={interval(p.ctr_interval)} />
            <Kpi label="Conversion rate" value={pct(p.conversion_rate)} hint={interval(p.conversion_interval)} />
            <Kpi label="Data completeness" value={pct(p.completeness, 0)} hint="rows with all four values" />
          </div>
          <Section title="Generate drafts" subtitle="Creates variant A (benefit-led) and B (proof-led) for one channel and audience. Generating again returns the existing drafts.">
            <div className="grid gap-3 md:grid-cols-4">
              <div><label className="label" htmlFor="g-channel">Channel</label>
                <select id="g-channel" className="input" value={ch} onChange={(e) => setChannel(e.target.value)}>{c.channels.map((x) => <option key={x} value={x}>{CHANNEL_LABEL[x]}</option>)}</select></div>
              <div><label className="label" htmlFor="g-segment">Segment</label>
                <select id="g-segment" className="input" value={segment} onChange={(e) => setSegment(e.target.value)}>
                  <option value="">All (no segment)</option>{segs.data?.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.size})</option>)}</select></div>
              <div><label className="label" htmlFor="g-actor">Your name (demo)</label><input id="g-actor" className="input" value={actor} onChange={(e) => setActor(e.target.value)} /></div>
              <div className="flex items-end"><button className="btn-primary w-full" disabled={busy || !actor || c.status === 'completed'} onClick={generate} data-testid="generate">{busy ? 'Generating…' : 'Generate A/B drafts'}</button></div>
            </div>
            <div className="mt-3 space-y-2"><Success message={msg} /><ErrorBox message={err} /></div>
          </Section>
        </div>
      </div>
      <Section title="Drafts" subtitle="Brief → draft → brand checks → approval → schedule → analytics" testId="drafts">
        {!c.assets.length ? <Empty title="No drafts yet">Use “Generate A/B drafts” above.</Empty> : (
          <div className="space-y-5">
            {Object.entries(byChannel).map(([chn, list]) => (
              <div key={chn}>
                <h3 className="mb-2 text-sm font-semibold text-slate-700">{CHANNEL_LABEL[chn]}</h3>
                <div className="grid gap-3 md:grid-cols-2">
                  {list.map((a) => (
                    <Link key={a.id} to={`/assets/${a.id}`} className="rounded-lg border border-slate-200 p-3 hover:border-indigo-300" data-testid={`asset-card-${a.id}`}>
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="badge bg-slate-800 text-white">Variant {a.variant}</span><StatusBadge status={a.status} /><GeneratorBadge generator={a.generator} />
                        {a.blocking_findings > 0 && <span className="badge bg-rose-100 text-rose-800">{a.blocking_findings} blocking</span>}
                        <span className="text-slate-500">{a.segment_name ?? 'all audiences'}</span>
                      </div>
                      <div className="mt-2 font-medium text-slate-900">{a.headline}</div>
                      <p className="mt-1 line-clamp-2 whitespace-pre-line text-sm text-slate-600">{a.body}</p>
                    </Link>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>
      {c.experiments.length > 0 && (
        <Section title="Experiments">
          <ul className="list-disc pl-5 text-sm">{c.experiments.map((e) => <li key={e.id}><Link className="text-indigo-700 hover:underline" to={`/experiments/${e.id}`}>{e.name}</Link> <StatusBadge status={e.status} /></li>)}</ul>
        </Section>
      )}
    </div>
  )
}
