import { useEffect, useState } from 'react'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, Success } from '../components/ui'
import { dt, label } from '../format'
import { useActor, useLoad } from '../hooks'
import type { Meta } from '../types'

type Rule = { attribute: string; op: string; value: string | string[] | number }

export default function Segments({ meta }: { meta: Meta | null }) {
  const { data, error, loading, reload } = useLoad(api.segments)
  const [actor, setActor] = useActor('Sam Marketer')
  const [name, setName] = useState('')
  const [rules, setRules] = useState<Rule[]>([{ attribute: 'industry', op: 'in', value: ['manufacturing'] }])
  const [preview, setPreview] = useState<{ matching_accounts: number; total_accounts: number; description: string } | null>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const attrs = meta?.segment_attributes ?? {}
  useEffect(() => {
    const t = setTimeout(() => { api.previewSegment(rules).then((p) => { setPreview(p); setErr('') }).catch((e) => { setPreview(null); setErr(e.message) }) }, 250)
    return () => clearTimeout(t)
  }, [rules])
  const update = (i: number, r: Partial<Rule>) => setRules(rules.map((x, j) => (j === i ? { ...x, ...r } : x)))
  const save = async () => {
    setErr(''); setMsg('')
    try { const s = await api.createSegment({ name, rules, actor }); setMsg(`Saved “${s.name}” (${s.size} accounts).`); setName(''); reload() } catch (e) { setErr((e as Error).message) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Audience segments" subtitle="Segments use company-level business attributes only. Protected or sensitive personal characteristics (age, gender, ethnicity, religion, health, …) are refused by the API, whatever they are called." />
      <Section title="Segment builder" subtitle="Rules are combined with AND. The audience is 800 synthetic B2B accounts — companies, not people.">
        <div className="space-y-3">
          {rules.map((r, i) => {
            const spec = attrs[r.attribute]
            return (
              <div key={i} className="grid gap-2 md:grid-cols-[1fr_8rem_2fr_auto]" data-testid={`rule-${i}`}>
                <select aria-label="Attribute" className="input" value={r.attribute} onChange={(e) => { const a = e.target.value; update(i, attrs[a]?.type === 'int' ? { attribute: a, op: 'gte', value: 30 } : { attribute: a, op: 'in', value: [attrs[a]?.values?.[0] ?? ''] }) }}>
                  {Object.keys(attrs).map((a) => <option key={a} value={a}>{label(a)}</option>)}
                </select>
                <select aria-label="Operator" className="input" value={r.op} onChange={(e) => update(i, { op: e.target.value, value: spec?.type === 'enum' ? (e.target.value === 'in' ? [String(Array.isArray(r.value) ? r.value[0] : r.value)] : String(Array.isArray(r.value) ? r.value[0] : r.value)) : r.value })}>
                  {(spec?.type === 'int' ? ['gte', 'gt', 'lte', 'lt', 'eq', 'neq'] : ['in', 'eq', 'neq']).map((o) => <option key={o}>{o}</option>)}
                </select>
                {spec?.type === 'int' ? (
                  <input aria-label="Value" type="number" className="input" min={spec.min} max={spec.max} value={Number(r.value)} onChange={(e) => update(i, { value: Number(e.target.value) })} />
                ) : r.op === 'in' ? (
                  <div className="flex flex-wrap gap-2 rounded-lg border border-slate-200 p-2">{spec?.values?.map((v) => (
                    <label key={v} className="flex items-center gap-1 text-xs"><input type="checkbox" checked={(r.value as string[]).includes(v)}
                      onChange={(e) => update(i, { value: e.target.checked ? [...(r.value as string[]), v] : (r.value as string[]).filter((x) => x !== v) })} />{label(v)}</label>
                  ))}</div>
                ) : (
                  <select aria-label="Value" className="input" value={String(r.value)} onChange={(e) => update(i, { value: e.target.value })}>{spec?.values?.map((v) => <option key={v} value={v}>{label(v)}</option>)}</select>
                )}
                <button className="btn-secondary px-3" aria-label="Remove rule" disabled={rules.length === 1} onClick={() => setRules(rules.filter((_, j) => j !== i))}>×</button>
              </div>
            )
          })}
          <button className="btn-secondary" onClick={() => setRules([...rules, { attribute: 'company_size', op: 'in', value: ['51-200'] }])}>Add rule</button>
          <div className="rounded-lg bg-indigo-50 px-4 py-3 text-sm text-indigo-900" data-testid="segment-preview" aria-live="polite">
            {preview ? <><strong>{preview.matching_accounts}</strong> of {preview.total_accounts} accounts · {preview.description}</> : 'Fix the rules to see a count.'}
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <div><label className="label" htmlFor="sg-name">Segment name</label><input id="sg-name" className="input" value={name} onChange={(e) => setName(e.target.value)} /></div>
            <div><label className="label" htmlFor="sg-actor">Your name (demo)</label><input id="sg-actor" className="input" value={actor} onChange={(e) => setActor(e.target.value)} /></div>
            <div className="flex items-end"><button className="btn-primary" disabled={name.length < 3 || !preview} onClick={save}>Save segment</button></div>
          </div>
          <ErrorBox message={err} /><Success message={msg} />
        </div>
      </Section>
      <Section title="Saved segments">
        {loading && !data ? <Loading /> : error ? <ErrorBox message={error} /> : !data?.length ? <Empty title="No segments yet" /> : (
          <ul className="divide-y divide-slate-100">{data.map((s) => (
            <li key={s.id} className="flex flex-wrap justify-between gap-2 py-2 text-sm"><div><strong>{s.name}</strong><div className="text-xs text-slate-500">{s.description}</div></div>
              <div className="text-right text-xs text-slate-500"><div className="text-sm font-semibold text-slate-900">{s.size} accounts</div>by {s.created_by} · {dt(s.created_at)}</div></li>
          ))}</ul>
        )}
      </Section>
    </div>
  )
}
