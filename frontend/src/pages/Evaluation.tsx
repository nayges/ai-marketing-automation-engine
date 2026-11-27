import { api } from '../api'
import { Empty, ErrorBox, Kpi, Loading, PageHeader, Section, StatusBadge } from '../components/ui'
import { interval, int, pct, pts } from '../format'
import { useLoad } from '../hooks'

export default function Evaluation() {
  const { data: e, error, loading } = useLoad(api.evaluation)
  if (loading && !e) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!e) return null
  if (!e.available) return <Empty title="No ground truth available">{e.reason}</Empty>
  const conf = Math.round(e.confidence_level * 100)
  return (
    <div className="space-y-6">
      <PageHeader title="Analytics check against ground truth" subtitle={<>The demo metrics were simulated from known true rates (labelled synthetic data). This page checks whether the {conf}% intervals contain those true rates. {e.method}</>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi testId="cov-ctr" label="CTR intervals covering truth" value={`${e.interval_coverage.ctr.covered} / ${e.interval_coverage.ctr.n}`} hint={pct(e.interval_coverage.ctr.rate, 0)} />
        <Kpi testId="cov-cvr" label="Conversion intervals covering truth" value={`${e.interval_coverage.cvr.covered} / ${e.interval_coverage.cvr.n}`} hint={pct(e.interval_coverage.cvr.rate, 0)} />
        <Kpi label="Experiments checked" value={e.experiments.length} hint={`${e.experiments.filter((x) => x.interval_covers_truth).length} intervals contain the true difference`} />
        <Kpi label="Nominal level" value={`${conf}%`} hint={`about 1 in ${Math.round(1 / (1 - e.confidence_level))} intervals should miss`} />
      </div>
      <Section title="Experiments: verdict vs. how the data was designed">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200" data-testid="eval-experiments">
            <thead><tr><th className="th">Experiment</th><th className="th">Designed as</th><th className="th">True B − A</th><th className="th">{conf}% interval</th><th className="th">Covers truth</th><th className="th">Verdict</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{e.experiments.map((x) => (
              <tr key={x.id}><td className="td">{x.name}</td><td className="td">{x.designed_as}</td><td className="td">{pts(x.true_b_minus_a, 3)}</td>
                <td className="td">{x.interval ? `${pts(x.interval[0], 3)} to ${pts(x.interval[1], 3)}` : '—'}</td>
                <td className="td">{x.interval_covers_truth ? 'yes' : <span className="font-medium text-rose-700">no</span>}</td><td className="td"><StatusBadge status={x.verdict} /></td></tr>
            ))}</tbody>
          </table>
        </div>
      </Section>
      <Section title="Per-asset rates">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200">
            <thead><tr><th className="th">Asset slot</th><th className="th">Days</th><th className="th">True CTR</th><th className="th">Observed (interval)</th><th className="th">True conv.</th><th className="th">Observed (interval)</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{e.assets.map((a) => (
              <tr key={a.asset_id}><td className="td text-xs">{a.slot}</td><td className="td">{a.rows}</td>
                <td className="td">{pct(a.ctr?.true, 2)}</td><td className={`td ${a.ctr && !a.ctr.covers_truth ? 'text-rose-700' : ''}`}>{pct(a.ctr?.observed)} <span className="text-xs text-slate-500">{interval(a.ctr?.interval)} · n {int(a.ctr?.trials)}</span></td>
                <td className="td">{pct(a.cvr?.true, 2)}</td><td className={`td ${a.cvr && !a.cvr.covers_truth ? 'text-rose-700' : ''}`}>{pct(a.cvr?.observed)} <span className="text-xs text-slate-500">{interval(a.cvr?.interval)} · n {int(a.cvr?.trials)}</span></td></tr>
            ))}</tbody>
          </table>
        </div>
      </Section>
    </div>
  )
}
