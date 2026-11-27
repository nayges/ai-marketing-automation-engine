import { useState } from 'react'
import { api } from '../api'
import { ErrorBox, PageHeader, Section } from '../components/ui'
import type { Meta } from '../types'

export default function Utm({ meta }: { meta: Meta | null }) {
  const domain = meta?.policy.allowed_link_domains.find((d) => d.startsWith('www')) ?? 'www.northwind-flow.example'
  const [f, setF] = useState({ base_url: `https://${domain}/flow-analytics`, source: 'newsletter', medium: 'email', campaign: '', content: '', term: '' })
  const [res, setRes] = useState<{ url: string; params: Record<string, string>; warnings: string[] } | null>(null)
  const [err, setErr] = useState('')
  const [copied, setCopied] = useState(false)
  const build = async () => {
    setErr(''); setRes(null); setCopied(false)
    try { setRes(await api.utm(Object.fromEntries(Object.entries(f).filter(([, v]) => v)))) } catch (e) { setErr((e as Error).message) }
  }
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  return (
    <div className="space-y-6">
      <PageHeader title="UTM builder" subtitle={`https links on allowed domains only (${meta?.policy.allowed_link_domains.join(', ') ?? '…'}). Values are normalised to lowercase slugs; anything that looks like personal data is refused because UTM values end up in analytics tools.`} />
      <Section title="Build a tracked link">
        <div className="grid gap-3 md:grid-cols-2">
          <div className="md:col-span-2"><label className="label" htmlFor="u-base">Destination URL</label><input id="u-base" className="input" value={f.base_url} onChange={set('base_url')} /></div>
          <div><label className="label" htmlFor="u-source">utm_source</label><input id="u-source" className="input" value={f.source} onChange={set('source')} /></div>
          <div><label className="label" htmlFor="u-medium">utm_medium</label><select id="u-medium" className="input" value={f.medium} onChange={set('medium')}>{meta?.utm.mediums.map((m) => <option key={m}>{m}</option>)}</select></div>
          <div><label className="label" htmlFor="u-campaign">utm_campaign</label><input id="u-campaign" className="input" value={f.campaign} onChange={set('campaign')} placeholder="e.g. Q4 Launch" /></div>
          <div><label className="label" htmlFor="u-content">utm_content (optional)</label><input id="u-content" className="input" value={f.content} onChange={set('content')} /></div>
          <div><label className="label" htmlFor="u-term">utm_term (optional)</label><input id="u-term" className="input" value={f.term} onChange={set('term')} /></div>
          <div className="flex items-end"><button className="btn-primary" disabled={!f.campaign} onClick={build} data-testid="utm-build">Build link</button></div>
        </div>
        <div className="mt-4 space-y-2">
          <ErrorBox message={err} />
          {res && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3" data-testid="utm-result">
              <div className="break-all font-mono text-sm text-slate-900" data-testid="utm-url">{res.url}</div>
              <div className="mt-2 flex flex-wrap gap-2">
                <button className="btn-secondary px-3 py-1" onClick={async () => { await navigator.clipboard.writeText(res.url); setCopied(true) }}>{copied ? 'Copied' : 'Copy'}</button>
                {Object.entries(res.params).map(([k, v]) => <span key={k} className="badge bg-white text-slate-700">{k}={v}</span>)}
              </div>
              {res.warnings.map((w) => <div key={w} className="mt-1 text-xs text-amber-800">{w}</div>)}
            </div>
          )}
        </div>
      </Section>
      <Section title="Channel defaults used for generated drafts">
        <ul className="grid gap-1 text-sm md:grid-cols-2">{meta && Object.entries(meta.utm.channel_defaults).map(([c, [s, m]]) => <li key={c}><strong>{c}</strong>: utm_source={s}, utm_medium={m}</li>)}</ul>
      </Section>
    </div>
  )
}
