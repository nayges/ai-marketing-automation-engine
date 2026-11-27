import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ErrorBar, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Empty, ErrorBox, Kpi, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { interval, int, label, money, pct, pts } from '../format'
import { useLoad } from '../hooks'

const COLORS: Record<string, string> = { approved: '#059669', in_review: '#0284c7', draft: '#94a3b8', changes_requested: '#d97706', rejected: '#e11d48' }

export default function Dashboard() {
  const { data: d, error, loading } = useLoad(api.dashboard)
  if (loading && !d) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!d) return null
  if (!d.campaigns) return <Empty title="No campaigns yet" action={<Link className="btn-primary" to="/settings">Load the demo scenario</Link>}>Create a campaign brief or load the synthetic demo scenario.</Empty>
  const perf = d.performance.filter((p) => p.ctr !== null)
  const ctrData = perf.map((p) => ({ name: p.name, ctr: Number(p.ctr) * 100, err: p.ctr_interval ? [Number(p.ctr) * 100 - p.ctr_interval[0] * 100, p.ctr_interval[1] * 100 - Number(p.ctr) * 100] : [0, 0] }))
  const statusData = Object.entries(d.assets_by_status).map(([k, v]) => ({ name: label(k), key: k, value: v }))
  const conf = Math.round(d.confidence_level * 100)
  return (
    <div className="space-y-6">
      <PageHeader title="Performance dashboard" subtitle={<>Computed from stored campaigns, assets, approvals, schedules and imported metric rows. Intervals are {conf}% Wilson intervals; missing values are excluded, never counted as zero.</>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi testId="kpi-turnaround" label="Draft turnaround (median)" value={d.draft_turnaround_hours.median === null ? '—' : `${d.draft_turnaround_hours.median} h`} hint={`created → approved · n = ${d.draft_turnaround_hours.n}`} />
        <Kpi testId="kpi-approval" label="First-time approval rate" value={pct(d.approval.first_time_approval_rate, 1)} hint={`${d.approval.approved_first_time} of ${d.approval.assets_reviewed} reviewed assets`} />
        <Kpi testId="kpi-review" label="Awaiting review" value={d.approval.awaiting_review} hint={`${d.assets_blocked_by_brand_rules} draft(s) blocked by brand rules`} />
        <Kpi testId="kpi-at-risk" label="Slots at risk" value={d.schedule_states.at_risk ?? 0} hint={`not approved before the deadline · ${d.schedules} slots planned`} />
        <Kpi label="Impressions (imported)" value={int(d.performance.reduce((s, p) => s + p.impressions, 0))} hint={`${d.metric_rows} daily rows from ${d.metric_imports} imports`} />
        <Kpi label="Experiments" value={d.experiments.length} hint={`${d.experiments.filter((e) => e.verdict === 'insufficient_data').length} still need more data`} />
        <Kpi testId="kpi-capacity" label="Drafting capacity (estimate)" value={`${d.capacity_estimate.hours} h`} hint="Capacity, not cash savings" />
        <Kpi testId="kpi-publications" label="Automatic publications" value={d.publications.automatic} hint={`${d.publications.marked_published_by_people} posted by people and marked`} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Click-through rate by campaign" subtitle={`Observed CTR with ${conf}% interval (rows where both impressions and clicks are known)`}>
          {ctrData.length ? (
            <div className="h-64" data-testid="ctr-chart">
              <ResponsiveContainer>
                <BarChart data={ctrData} margin={{ left: 0, right: 10, top: 10, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} />
                  <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(v: number) => `${v.toFixed(2)}%`} />
                  <Bar dataKey="ctr" fill="#4f46e5" isAnimationActive={false}><ErrorBar dataKey="err" width={8} stroke="#0f172a" /></Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <Empty title="No metrics imported yet" action={<Link className="btn-secondary" to="/metrics">Import metrics</Link>} />}
        </Section>
        <Section title="Assets by status" subtitle={`${d.assets} drafts · ${Object.entries(d.assets_by_generator).map(([k, v]) => `${v} ${k.replace('template', 'template (mock)').replace('+human', ' + human edit')}`).join(' · ')}`}>
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={statusData} layout="vertical" margin={{ left: 30, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} width={110} />
                <Tooltip />
                <Bar dataKey="value" isAnimationActive={false}>{statusData.map((s) => <Cell key={s.key} fill={COLORS[s.key] ?? '#64748b'} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Section>
      </div>
      <Section title="Campaign performance" subtitle="Rates use only days where both numerator and denominator were reported; cost per conversion uses days where both spend and conversions are known.">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200" data-testid="performance-table">
            <thead><tr><th className="th">Campaign</th><th className="th">Rows (complete)</th><th className="th">Impressions</th><th className="th">CTR ({conf}% CI)</th><th className="th">Conversion rate ({conf}% CI)</th><th className="th">Spend / budget</th><th className="th">Cost / conversion</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {d.performance.map((p) => (
                <tr key={p.campaign_id}>
                  <td className="td"><Link className="font-medium text-indigo-700 hover:underline" to={`/campaigns/${p.campaign_id}`}>{p.name}</Link> <StatusBadge status={p.status} /></td>
                  <td className="td">{p.rows ? <>{p.rows} ({pct(p.completeness, 0)} complete)</> : <span className="text-slate-400">no metrics yet</span>}</td>
                  <td className="td">{int(p.impressions)}</td>
                  <td className="td">{pct(p.ctr)} <span className="text-xs text-slate-500">{interval(p.ctr_interval)}</span></td>
                  <td className="td">{pct(p.conversion_rate)} <span className="text-xs text-slate-500">{interval(p.conversion_interval)}</span></td>
                  <td className="td">{money(p.spend)} / {money(p.budget, p.currency)}</td>
                  <td className="td">{p.cost_per_conversion ? money(p.cost_per_conversion, p.currency) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="A/B experiments" subtitle="Verdicts use the interval for B − A, not the p-value">
          <ul className="divide-y divide-slate-100">
            {d.experiments.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <Link className="font-medium text-indigo-700 hover:underline" to={`/experiments/${e.id}`}>{e.name}</Link>
                <span className="flex items-center gap-2"><span className="text-xs text-slate-500">{pts(e.difference?.b_minus_a)} · n {int(e.a_trials)} / {int(e.b_trials)}</span><StatusBadge status={e.verdict} /></span>
              </li>
            ))}
          </ul>
        </Section>
        <Section title="How the numbers are calculated">
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
            <li><strong>Draft turnaround</strong> = {d.draft_turnaround_hours.definition}; median over {d.draft_turnaround_hours.n} assets (synthetic review history in the demo).</li>
            <li><strong>First-time approval rate</strong> = assets whose first decision was “approved” ÷ assets with any decision. All decisions: {Object.entries(d.approval.decisions).map(([k, v]) => `${v} ${label(k)}`).join(', ')}.</li>
            <li><strong>Brand findings</strong> on non-rejected assets: {Object.entries(d.brand_findings_by_code).map(([k, v]) => `${k} ×${v}`).join(', ') || 'none'}.</li>
            <li><strong>Drafting capacity</strong> = {d.capacity_estimate.formula} (assumptions: {d.capacity_estimate.assumptions.manual_minutes_per_draft} min manual, {d.capacity_estimate.assumptions.review_minutes_per_draft} min review). {d.capacity_estimate.note}</li>
            <li><strong>Publications</strong>: {d.publications.note}</li>
          </ul>
        </Section>
      </div>
    </div>
  )
}
