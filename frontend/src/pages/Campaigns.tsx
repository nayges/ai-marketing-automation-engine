import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { CHANNEL_LABEL, day, money } from '../format'
import { useActor, useLoad } from '../hooks'
import type { Meta } from '../types'

const CHANNELS = ['email', 'linkedin', 'search_ad', 'social']

export default function Campaigns({ meta }: { meta: Meta | null }) {
  const { data, error, loading } = useLoad(api.campaigns)
  const [show, setShow] = useState(false)
  return (
    <div className="space-y-6">
      <PageHeader title="Campaigns & briefs" subtitle="A brief is the single source for every draft: product, message, proof point, offer, call to action, channels and landing page."
        actions={<button className="btn-primary" data-testid="new-campaign" onClick={() => setShow((v) => !v)}>{show ? 'Close' : 'New campaign brief'}</button>} />
      {show && <BriefForm meta={meta} />}
      {loading && !data ? <Loading /> : error ? <ErrorBox message={error} /> : !data?.length ? (
        <Empty title="No campaigns yet">Write a brief above, or load the synthetic scenario under Settings.</Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2" data-testid="campaign-list">
          {data.map((c) => (
            <Link key={c.id} to={`/campaigns/${c.id}`} className="card block transition hover:border-indigo-300 hover:shadow">
              <div className="flex items-start justify-between gap-2">
                <h2 className="font-semibold text-slate-900">{c.name}</h2><StatusBadge status={c.status} />
              </div>
              <p className="mt-1 text-sm text-slate-600">{c.key_message}</p>
              <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-500">
                <span>{day(c.start_date)} – {day(c.end_date)}</span><span>·</span><span>{c.objective}</span><span>·</span>
                <span>{c.channels.map((x) => CHANNEL_LABEL[x]).join(', ')}</span><span>·</span><span>budget {money(c.budget, c.currency)}</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1">
                {Object.entries(c.assets_by_status ?? {}).map(([k, v]) => <span key={k} className="text-xs text-slate-600"><StatusBadge status={k} /> {v}</span>)}
                {!c.assets && <span className="text-xs text-slate-400">no drafts yet</span>}
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}

function BriefForm({ meta }: { meta: Meta | null }) {
  const nav = useNavigate()
  const [actor, setActor] = useActor('Sam Marketer')
  const [f, setF] = useState({ name: '', objective: 'leads', product: '', key_message: '', proof_point: '', offer: '', cta: '', start_date: '', end_date: '',
    budget: '1000.00', currency: 'CAD', landing_url: meta ? `https://${meta.policy.allowed_link_domains.find((d) => d.startsWith('www')) ?? meta.policy.allowed_link_domains[0]}/` : '' })
  const [channels, setChannels] = useState<string[]>(['email'])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('')
    try {
      const c = await api.createCampaign({ ...f, proof_point: f.proof_point || null, offer: f.offer || null, channels, actor })
      nav(`/campaigns/${c.id}`)
    } catch (ex) { setErr((ex as Error).message) } finally { setBusy(false) }
  }
  const input = (k: keyof typeof f, lbl: string, props: Record<string, unknown> = {}) => (
    <div><label className="label" htmlFor={`f-${k}`}>{lbl}</label><input id={`f-${k}`} className="input" value={f[k]} onChange={set(k)} {...props} /></div>
  )
  return (
    <Section title="New campaign brief" subtitle="Brief text is treated as untrusted data: links, markup and braces are stripped before drafting, and every draft is brand-checked.">
      <form onSubmit={submit} className="grid gap-4 md:grid-cols-2" data-testid="brief-form">
        {input('name', 'Campaign name', { required: true, minLength: 3 })}
        <div><label className="label" htmlFor="f-objective">Objective</label>
          <select id="f-objective" className="input" value={f.objective} onChange={set('objective')}>{['awareness', 'leads', 'sales', 'retention'].map((o) => <option key={o}>{o}</option>)}</select></div>
        {input('product', 'Product', { required: true })}
        {input('cta', 'Call to action', { required: true, maxLength: 40 })}
        <div className="md:col-span-2">{input('key_message', 'Key message', { required: true, minLength: 5, maxLength: 300 })}</div>
        {input('proof_point', 'Proof point (optional, must be substantiated)', { maxLength: 200 })}
        {input('offer', 'Offer (optional)', { maxLength: 160 })}
        {input('start_date', 'Start date', { type: 'date', required: true })}
        {input('end_date', 'End date', { type: 'date', required: true })}
        {input('budget', 'Budget', { inputMode: 'decimal', pattern: '\\d+(\\.\\d{1,2})?', required: true })}
        <div><label className="label" htmlFor="f-currency">Currency</label>
          <select id="f-currency" className="input" value={f.currency} onChange={set('currency')}>{['CAD', 'USD', 'EUR', 'GBP'].map((o) => <option key={o}>{o}</option>)}</select></div>
        <div className="md:col-span-2">{input('landing_url', `Landing page (https, allowed domains: ${meta?.policy.allowed_link_domains.join(', ') ?? '…'})`, { required: true })}</div>
        <fieldset className="md:col-span-2"><legend className="label">Channels</legend>
          <div className="flex flex-wrap gap-4">{CHANNELS.map((c) => (
            <label key={c} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={channels.includes(c)} onChange={(e) => setChannels(e.target.checked ? [...channels, c] : channels.filter((x) => x !== c))} />{CHANNEL_LABEL[c]}</label>
          ))}</div>
        </fieldset>
        <div><label className="label" htmlFor="f-actor">Your name (demo identity, not authenticated)</label><input id="f-actor" className="input" value={actor} onChange={(e) => setActor(e.target.value)} required /></div>
        <div className="flex items-end"><button className="btn-primary" disabled={busy || !channels.length} data-testid="create-campaign">{busy ? 'Saving…' : 'Create campaign'}</button></div>
        <div className="md:col-span-2"><ErrorBox message={err} /></div>
      </form>
    </Section>
  )
}
