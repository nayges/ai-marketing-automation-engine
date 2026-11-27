import { Link } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, GeneratorBadge, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { CHANNEL_LABEL, dt } from '../format'
import { useLoad } from '../hooks'

export default function Approvals() {
  const { data, error, loading } = useLoad(api.approvals)
  if (loading && !data) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!data) return null
  return (
    <div className="space-y-6">
      <PageHeader title="Approval queue" subtitle="Every asset needs a human decision on its exact current version. Authors and editors cannot approve their own work; blocking brand findings must be fixed first." />
      <Section title={`Awaiting review (${data.queue.length})`} testId="queue">
        {!data.queue.length ? <Empty title="Nothing waiting for review" /> : (
          <ul className="divide-y divide-slate-100">
            {data.queue.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <Link to={`/assets/${a.id}`} className="font-medium text-indigo-700 hover:underline">{a.headline}</Link>
                  <div className="text-xs text-slate-500">{a.campaign_name} · {CHANNEL_LABEL[a.channel]} {a.variant} · v{a.version} · by {a.editors.join(', ')} · submitted {dt(a.submitted_at)}</div>
                </div>
                <div className="flex items-center gap-2"><GeneratorBadge generator={a.generator} />{a.brand_findings.length > 0 && <span className="badge bg-amber-100 text-amber-800">{a.brand_findings.length} finding(s)</span>}
                  <Link className="btn-secondary px-3 py-1" to={`/assets/${a.id}`}>Review</Link></div>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title="Decision history">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200">
            <thead><tr><th className="th">When</th><th className="th">Decision</th><th className="th">Reviewer</th><th className="th">Asset</th><th className="th">Comment</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{data.history.map((h) => (
              <tr key={h.id} className={h.valid ? '' : 'opacity-60'}>
                <td className="td whitespace-nowrap">{dt(h.created_at)}</td><td className="td"><StatusBadge status={h.decision} />{!h.valid && <div className="text-xs text-rose-700">invalidated by edit</div>}</td>
                <td className="td">{h.approver}</td><td className="td"><Link className="text-indigo-700 hover:underline" to={`/assets/${h.asset_id}`}>{h.headline}</Link><div className="text-xs text-slate-500">{h.campaign_name} · v{h.asset_version}</div></td>
                <td className="td">{h.comment ?? '—'}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Section>
    </div>
  )
}
