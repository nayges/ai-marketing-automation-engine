import { useState } from 'react'
import { api } from '../api'
import { ErrorBox, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { useActor, useLoad } from '../hooks'
import type { Finding } from '../types'
import { Findings } from './AssetDetail'

export default function BrandRules() {
  const { data, error, loading, reload } = useLoad(api.brandRules)
  const [actor, setActor] = useActor('Ada Admin')
  const [err, setErr] = useState('')
  const [check, setCheck] = useState({ channel: 'email', headline: '', body: '', cta: '' })
  const [res, setRes] = useState<Finding[] | null>(null)
  const [rule, setRule] = useState({ code: '', kind: 'banned_phrase', pattern: '', severity: 'warning', message: '' })
  const run = async () => { setErr(''); try { setRes((await api.brandCheck(check)).findings.filter((f) => f.code !== 'tracked_allowed_link')) } catch (e) { setErr((e as Error).message) } }
  const add = async () => { setErr(''); try { await api.createRule({ ...rule, actor }); setRule({ ...rule, code: '', pattern: '', message: '' }); reload() } catch (e) { setErr((e as Error).message) } }
  return (
    <div className="space-y-6">
      <PageHeader title="Brand rules" subtitle="Checked on every draft and edit and again right before approval. Blocking findings stop submission and approval; warnings are shown to the reviewer." />
      <ErrorBox message={err} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Try a text" subtitle="No side effects (link checks skipped here)">
          <div className="grid gap-2">
            <select aria-label="Channel" className="input" value={check.channel} onChange={(e) => setCheck({ ...check, channel: e.target.value })}>{['email', 'linkedin', 'search_ad', 'social'].map((c) => <option key={c}>{c}</option>)}</select>
            <input aria-label="Headline" className="input" placeholder="Headline" value={check.headline} onChange={(e) => setCheck({ ...check, headline: e.target.value })} />
            <textarea aria-label="Body" className="input" rows={3} placeholder="Body" value={check.body} onChange={(e) => setCheck({ ...check, body: e.target.value })} />
            <input aria-label="Call to action" className="input" placeholder="Call to action" value={check.cta} onChange={(e) => setCheck({ ...check, cta: e.target.value })} />
            <button className="btn-primary" onClick={run} data-testid="brand-try">Check</button>
            {res && <Findings findings={res} />}
          </div>
        </Section>
        <Section title="Add a rule" subtitle="Admins only in production">
          <div className="grid gap-2 md:grid-cols-2">
            <input aria-label="Code" className="input" placeholder="code (a-z, 0-9, _)" value={rule.code} onChange={(e) => setRule({ ...rule, code: e.target.value })} />
            <select aria-label="Kind" className="input" value={rule.kind} onChange={(e) => setRule({ ...rule, kind: e.target.value })}>{['banned_phrase', 'sensitive_language', 'claim_needs_disclaimer', 'max_length', 'exclamations'].map((k) => <option key={k}>{k}</option>)}</select>
            <input aria-label="Pattern" className="input" placeholder="phrase / regex / number" value={rule.pattern} onChange={(e) => setRule({ ...rule, pattern: e.target.value })} />
            <select aria-label="Severity" className="input" value={rule.severity} onChange={(e) => setRule({ ...rule, severity: e.target.value })}><option>warning</option><option>blocking</option></select>
            <input aria-label="Message" className="input md:col-span-2" placeholder="Message shown to the writer" value={rule.message} onChange={(e) => setRule({ ...rule, message: e.target.value })} />
            <input aria-label="Your name" className="input" value={actor} onChange={(e) => setActor(e.target.value)} />
            <button className="btn-secondary" disabled={!rule.code || !rule.message} onClick={add}>Add rule</button>
          </div>
        </Section>
      </div>
      <Section title="Active rules">
        {loading && !data ? <Loading /> : error ? <ErrorBox message={error} /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200" data-testid="rules-table">
              <thead><tr><th className="th">Code</th><th className="th">Kind</th><th className="th">Scope</th><th className="th">Pattern</th><th className="th">Severity</th><th className="th">Message</th><th className="th">Active</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{data?.map((r) => (
                <tr key={r.id} className={r.active ? '' : 'opacity-50'}>
                  <td className="td"><code className="text-xs">{r.code}</code></td><td className="td">{r.kind.replace(/_/g, ' ')}</td><td className="td">{r.field}{r.channel ? ` · ${r.channel}` : ''}</td>
                  <td className="td max-w-xs break-words font-mono text-xs">{r.pattern || '—'}</td><td className="td"><StatusBadge status={r.severity} /></td><td className="td">{r.message}</td>
                  <td className="td"><input type="checkbox" aria-label={`Toggle ${r.code}`} checked={r.active} onChange={async (e) => { try { await api.toggleRule(r.id, e.target.checked, actor); reload() } catch (ex) { setErr((ex as Error).message) } }} /></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}
