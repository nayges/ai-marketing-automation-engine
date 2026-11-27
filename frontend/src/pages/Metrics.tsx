import { useState } from 'react'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, Success } from '../components/ui'
import { dt } from '../format'
import { useActor, useLoad } from '../hooks'
import type { MetricImport } from '../types'

export default function Metrics() {
  const { data, error, loading, reload } = useLoad(api.imports)
  const camps = useLoad(api.campaigns)
  const [actor, setActor] = useActor('Sam Marketer')
  const [file, setFile] = useState<File | null>(null)
  const [last, setLast] = useState<{ created: boolean; import: MetricImport } | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [sync, setSync] = useState({ campaign_id: '', start_date: '', end_date: '' })
  const upload = async () => {
    if (!file) return
    setBusy(true); setErr(''); setLast(null)
    try { setLast(await api.importMetrics(file, actor)); reload() } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const runSync = async () => {
    setErr(''); setLast(null)
    try { setLast(await api.syncMock({ campaign_id: Number(sync.campaign_id), start_date: sync.start_date, end_date: sync.end_date, actor })); reload() } catch (e) { setErr((e as Error).message) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Metrics import" subtitle="Upload a daily CSV export. Rows are matched to assets by utm_campaign + utm_content. Empty cells stay missing (never zero); re-importing the same file changes nothing." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Upload CSV" subtitle="Generic: date, utm_campaign, utm_content, impressions, clicks, conversions, spend — or an ad-platform export: Day, Campaign, Ad, Impr., Clicks, Conversions, Cost">
          <div className="space-y-3">
            <div><label className="label" htmlFor="m-file">CSV file (max 5 MB)</label><input id="m-file" type="file" accept=".csv,text/csv" className="input" onChange={(e) => setFile(e.target.files?.[0] ?? null)} data-testid="metrics-file" /></div>
            <div><label className="label" htmlFor="m-actor">Your name (demo)</label><input id="m-actor" className="input" value={actor} onChange={(e) => setActor(e.target.value)} /></div>
            <button className="btn-primary" disabled={!file || busy || !actor} onClick={upload} data-testid="metrics-upload">{busy ? 'Importing…' : 'Import'}</button>
          </div>
        </Section>
        <Section title="Mock analytics adapter" subtitle="Demo only: generates deterministic SYNTHETIC daily data for the approved assets of a campaign and imports it through the same path. No analytics account is contacted.">
          <div className="grid gap-3 md:grid-cols-3">
            <div className="md:col-span-3"><label className="label" htmlFor="y-c">Campaign</label><select id="y-c" className="input" value={sync.campaign_id} onChange={(e) => setSync({ ...sync, campaign_id: e.target.value })}><option value="">—</option>{camps.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
            <div><label className="label" htmlFor="y-s">From</label><input id="y-s" type="date" className="input" value={sync.start_date} onChange={(e) => setSync({ ...sync, start_date: e.target.value })} /></div>
            <div><label className="label" htmlFor="y-e">To</label><input id="y-e" type="date" className="input" value={sync.end_date} onChange={(e) => setSync({ ...sync, end_date: e.target.value })} /></div>
            <div className="flex items-end"><button className="btn-secondary w-full" disabled={!sync.campaign_id || !sync.start_date || !sync.end_date} onClick={runSync}>Pull synthetic data</button></div>
          </div>
        </Section>
      </div>
      <ErrorBox message={err} />
      {last && (
        <div data-testid="import-result" className="space-y-2">
          <Success message={last.created ? `Imported ${last.import.rows_total} rows: ${last.import.rows_inserted} new, ${last.import.rows_updated} updated, ${last.import.rows_rejected} rejected, ${last.import.rows_with_missing_values} with missing values.` : `This exact file was already imported (batch #${last.import.id}); nothing changed.`} />
          <Rejections imp={last.import} />
        </div>
      )}
      <Section title="Import history">
        {loading && !data ? <Loading /> : error ? <ErrorBox message={error} /> : !data?.length ? <Empty title="No imports yet" /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200" data-testid="imports-table">
              <thead><tr><th className="th">When</th><th className="th">File / source</th><th className="th">Rows</th><th className="th">New</th><th className="th">Updated</th><th className="th">Rejected</th><th className="th">Missing values</th><th className="th">By</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{data.map((b) => (
                <tr key={b.id}>
                  <td className="td whitespace-nowrap">{dt(b.created_at)}</td><td className="td">{b.filename}<div className="text-xs text-slate-500">{b.source}</div></td>
                  <td className="td">{b.rows_total}</td><td className="td">{b.rows_inserted}</td><td className="td">{b.rows_updated}</td>
                  <td className="td">{b.rows_rejected ? <details><summary className="cursor-pointer text-rose-700">{b.rows_rejected}</summary><Rejections imp={b} /></details> : 0}</td>
                  <td className="td">{b.rows_with_missing_values}</td><td className="td">{b.imported_by}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}

function Rejections({ imp }: { imp: MetricImport }) {
  if (!imp.errors.length) return null
  return <ul className="mt-1 space-y-0.5 text-xs text-rose-800" data-testid="rejections">{imp.errors.map((e, i) => <li key={i}>Row {e.row}: {e.reason}</li>)}</ul>
}
