import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, ApiError } from '../api'
import { ErrorBox, Field, GeneratorBadge, Loading, PageHeader, Section, StatusBadge, Success } from '../components/ui'
import { CHANNEL_LABEL, dt, label } from '../format'
import { useActor, useLoad } from '../hooks'
import type { Asset, Finding } from '../types'

export function Findings({ findings }: { findings: Finding[] }) {
  if (!findings.length) return <p className="text-sm text-emerald-700" data-testid="brand-clean">No brand findings.</p>
  return (
    <ul className="space-y-2" data-testid="brand-findings">
      {findings.map((f, i) => (
        <li key={i} className="rounded-lg border border-slate-200 p-2 text-sm">
          <div className="flex flex-wrap items-center gap-2"><StatusBadge status={f.severity} /><code className="text-xs">{f.code}</code><span className="text-xs text-slate-500">{f.field}</span></div>
          <div className="mt-1 text-slate-700">{f.message}</div>
          {f.excerpt && <div className="mt-1 break-words text-xs text-slate-500">“{f.excerpt}”</div>}
        </li>
      ))}
    </ul>
  )
}

export default function AssetDetail() {
  const { id = '' } = useParams()
  const { data: a, error, loading, setData, reload } = useLoad(() => api.asset(id), [id])
  if (loading && !a) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!a) return null
  return (
    <div className="space-y-6">
      <PageHeader title={`${CHANNEL_LABEL[a.channel]} · variant ${a.variant}`}
        subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={a.status} /><GeneratorBadge generator={a.generator} /> <Link className="text-indigo-700 hover:underline" to={`/campaigns/${a.campaign_id}`}>{a.campaign_name}</Link> · {a.segment_name ?? 'all audiences'} · version {a.version}</span>}
        actions={<Link className="btn-secondary" to={`/campaigns/${a.campaign_id}`}>Back to campaign</Link>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Section title="Content" subtitle="Rendered as plain text — content is never interpreted as HTML" testId="content">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="text-xs uppercase tracking-wide text-slate-500">{a.channel === 'email' ? 'Subject' : 'Headline'}</div>
              <div className="font-semibold text-slate-900" data-testid="asset-headline">{a.headline}</div>
              <div className="mt-3 whitespace-pre-line text-sm text-slate-700" data-testid="asset-body">{a.body}</div>
              <div className="mt-3"><span className="badge bg-indigo-600 text-white">{a.cta}</span></div>
            </div>
            <dl className="mt-4 grid gap-3 md:grid-cols-2">
              <Field label="Tracked link"><span className="break-all font-mono text-xs" data-testid="asset-link">{a.link_url}</span></Field>
              <Field label="utm_content">{a.utm_content}</Field>
              <Field label="Content hash">{a.content_hash.slice(0, 16)}…</Field>
              <Field label="Generation time">{a.generation_ms === null ? '—' : `${a.generation_ms} ms (${a.generator.startsWith('template') ? 'template, no AI' : a.generator})`}</Field>
            </dl>
          </Section>
          <EditForm asset={a} onSaved={setData} />
          <Section title="Audit trail" subtitle="Append-only">
            <ol className="space-y-1 text-sm">{a.audit?.map((e, i) => <li key={i}><span className="text-slate-500">{dt(e.at)}</span> · <strong>{e.action}</strong> by {e.actor}</li>)}</ol>
          </Section>
        </div>
        <div className="space-y-6">
          <Section title="Brand checks" subtitle={`${a.blocking_findings} blocking`}><Findings findings={a.brand_findings} /></Section>
          <Decision asset={a} onChange={setData} />
          <ScheduleBox asset={a} onChange={reload} />
          <Section title="Review history">
            {!a.approvals.length ? <p className="text-sm text-slate-500">No decisions yet.</p> : (
              <ul className="space-y-2 text-sm">{a.approvals.map((x) => (
                <li key={x.id} className={x.valid ? '' : 'opacity-60'}><StatusBadge status={x.decision} /> by <strong>{x.approver}</strong> on v{x.asset_version} · {dt(x.created_at)}
                  {!x.valid && <span className="ml-1 text-xs text-rose-700">(invalidated by a later edit)</span>}
                  {x.comment && <div className="text-xs text-slate-600">“{x.comment}”</div>}</li>
              ))}</ul>
            )}
          </Section>
        </div>
      </div>
    </div>
  )
}

function EditForm({ asset: a, onSaved }: { asset: Asset; onSaved: (a: Asset) => void }) {
  const [actor, setActor] = useActor('Sam Marketer')
  const [f, setF] = useState({ headline: a.headline, body: a.body, cta: a.cta })
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const editable = a.status !== 'rejected'
  const save = async () => {
    setErr(''); setMsg('')
    try {
      const r = await api.editAsset(a.id, { ...f, actor })
      onSaved({ ...r, audit: (await api.asset(a.id)).audit })
      setMsg(a.status === 'approved' ? 'Saved. The earlier approval no longer applies — the asset is back in draft.' : 'Saved; brand checks re-ran.')
    } catch (e) { setErr((e as Error).message) }
  }
  return (
    <Section title="Edit" subtitle={a.status === 'approved' ? 'Editing approved content invalidates the approval.' : 'Edits create a new version and re-run brand checks.'}>
      <div className="grid gap-3">
        <div><label className="label" htmlFor="e-headline">{a.channel === 'email' ? 'Subject' : 'Headline'} ({f.headline.length} chars)</label><input id="e-headline" className="input" value={f.headline} disabled={!editable} onChange={(e) => setF({ ...f, headline: e.target.value })} /></div>
        <div><label className="label" htmlFor="e-body">Body ({f.body.length} chars)</label><textarea id="e-body" rows={6} className="input" value={f.body} disabled={!editable} onChange={(e) => setF({ ...f, body: e.target.value })} /></div>
        <div className="grid gap-3 md:grid-cols-3">
          <div><label className="label" htmlFor="e-cta">Call to action</label><input id="e-cta" className="input" value={f.cta} disabled={!editable} onChange={(e) => setF({ ...f, cta: e.target.value })} /></div>
          <div><label className="label" htmlFor="e-actor">Your name (demo)</label><input id="e-actor" className="input" value={actor} onChange={(e) => setActor(e.target.value)} /></div>
          <div className="flex items-end"><button className="btn-secondary w-full" disabled={!editable || !actor} onClick={save} data-testid="save-edit">Save new version</button></div>
        </div>
        <Success message={msg} /><ErrorBox message={err} />
      </div>
    </Section>
  )
}

function Decision({ asset: a, onChange }: { asset: Asset; onChange: (a: Asset) => void }) {
  const [author] = useActor('Sam Marketer')
  const [reviewer, setReviewer] = useActor('Priya Approver')
  const [comment, setComment] = useState('')
  const [err, setErr] = useState('')
  const [findings, setFindings] = useState<Finding[]>([])
  const run = async (fn: () => Promise<Asset>) => {
    setErr(''); setFindings([])
    try { const r = await fn(); onChange({ ...r, audit: (await api.asset(a.id)).audit }) } catch (e) { setErr((e as Error).message); if (e instanceof ApiError) setFindings(e.findings) }
  }
  return (
    <Section title="Review" subtitle="A different person from the author must decide" testId="decision">
      {(a.status === 'draft' || a.status === 'changes_requested') && (
        <div className="space-y-2">
          <p className="text-sm text-slate-600">Submit this version for review as <strong>{author}</strong>.</p>
          <button className="btn-primary w-full" data-testid="submit-review" onClick={() => run(() => api.submit(a.id, author))}>Submit for review</button>
        </div>
      )}
      {a.status === 'in_review' && (
        <div className="space-y-2">
          <div><label className="label" htmlFor="d-reviewer">Reviewer (demo identity)</label><input id="d-reviewer" className="input" value={reviewer} onChange={(e) => setReviewer(e.target.value)} /></div>
          <div><label className="label" htmlFor="d-comment">Comment (required to request changes or reject)</label><textarea id="d-comment" className="input" rows={2} value={comment} onChange={(e) => setComment(e.target.value)} /></div>
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" data-testid="approve" disabled={!reviewer} onClick={() => run(async () => (await api.approve(a.id, reviewer, comment || undefined)).asset)}>Approve v{a.version}</button>
            <button className="btn-secondary" data-testid="request-changes" disabled={!reviewer || comment.length < 3} onClick={() => run(async () => (await api.reject(a.id, 'changes_requested', comment, reviewer)).asset)}>Request changes</button>
            <button className="btn-danger" disabled={!reviewer || comment.length < 3} onClick={() => run(async () => (await api.reject(a.id, 'rejected', comment, reviewer)).asset)}>Reject</button>
          </div>
        </div>
      )}
      {a.status === 'approved' && <p className="text-sm text-emerald-700" data-testid="approved-note">Approved — v{a.version} ({a.content_hash.slice(0, 10)}…) can be scheduled and posted by a person.</p>}
      {a.status === 'rejected' && <p className="text-sm text-rose-700">Rejected. Generate a new variant instead.</p>}
      <div className="mt-2 space-y-2"><ErrorBox message={err} />{findings.length > 0 && <Findings findings={findings} />}</div>
    </Section>
  )
}

function ScheduleBox({ asset: a, onChange }: { asset: Asset; onChange: () => void }) {
  const [actor] = useActor('Sam Marketer')
  const [when, setWhen] = useState('')
  const [err, setErr] = useState('')
  const plan = async () => {
    setErr('')
    try { await api.schedule({ asset_id: a.id, publish_at: new Date(when).toISOString(), actor }); setWhen(''); onChange() } catch (e) { setErr((e as Error).message) }
  }
  return (
    <Section title="Schedule" subtitle="A plan for a person to post — the app never publishes">
      <ul className="mb-3 space-y-1 text-sm">{a.schedules.map((x) => <li key={x.id}>{dt(x.publish_at)} <StatusBadge status={x.state} /> {x.published_by && <span className="text-xs text-slate-500">by {x.published_by}</span>}</li>)}
        {!a.schedules.length && <li className="text-slate-500">No slots planned.</li>}</ul>
      {a.status !== 'rejected' && (
        <div className="flex gap-2">
          <label className="sr-only" htmlFor="s-when">Publish at</label>
          <input id="s-when" type="datetime-local" className="input" value={when} onChange={(e) => setWhen(e.target.value)} />
          <button className="btn-secondary" disabled={!when} onClick={plan} data-testid="plan-slot">Plan</button>
        </div>
      )}
      <p className="mt-2 text-xs text-slate-500">Slots for unapproved content show as {label('awaiting_approval')} or {label('at_risk')} on the calendar.</p>
      <ErrorBox message={err} />
    </Section>
  )
}
