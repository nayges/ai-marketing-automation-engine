import { useState } from 'react'
import { api } from '../api'
import { ErrorBox, Field, PageHeader, Section, Success } from '../components/ui'
import type { Meta } from '../types'

export default function Settings({ meta }: { meta: Meta | null }) {
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true); setErr(''); setMsg('')
    try { const r = await fn(); setMsg(`${ok} ${JSON.stringify(r)}`) } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Settings & demo" />
      {meta && (
        <Section title="Policy (from server configuration)">
          <dl className="grid gap-3 md:grid-cols-2">
            <Field label="Mode">{meta.mode}</Field>
            <Field label="Draft generator">{meta.generator.label}</Field>
            <Field label="Publishing">{meta.publishing}</Field>
            <Field label="Analytics adapters">{meta.analytics_adapters.join(' · ')}</Field>
            <Field label="Allowed link domains">{meta.policy.allowed_link_domains.join(', ')}</Field>
            <Field label="Approval lead time">{meta.policy.approval_lead_days} days before a slot</Field>
            <Field label="Confidence level">{Math.round(meta.policy.confidence_level * 100)}%</Field>
            <Field label="Default minimum sample per variant">{meta.policy.min_sample_per_variant}</Field>
          </dl>
        </Section>
      )}
      {meta?.demo && (
        <Section title="Demo data" subtitle="Synthetic scenario: 4 campaigns, 4 segments, 14 drafts with review history, 14 calendar slots, 3 metric files (one with invalid rows), 5 experiments.">
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={busy} data-testid="load-demo" onClick={() => run(api.loadDemo, 'Loaded:')}>Load demo scenario</button>
            <button className="btn-danger" disabled={busy} data-testid="reset-demo" onClick={() => { if (confirm('Delete all data, including the audit trail?')) run(api.resetDemo, 'Reset:') }}>Reset everything</button>
          </div>
          <div className="mt-3 space-y-2"><Success message={msg} /><ErrorBox message={err} /></div>
        </Section>
      )}
    </div>
  )
}
