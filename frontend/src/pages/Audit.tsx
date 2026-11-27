import { useState } from 'react'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section } from '../components/ui'
import { dt } from '../format'
import { useLoad } from '../hooks'

export default function Audit() {
  const [entity, setEntity] = useState('')
  const { data, error, loading } = useLoad(() => api.audit(entity), [entity])
  return (
    <div className="space-y-6">
      <PageHeader title="Audit trail" subtitle="Append-only: the database rejects UPDATE and DELETE on this table. Details hold ids, codes and hashes — not content." />
      <Section title="Events" actions={<select aria-label="Filter by entity" className="input w-48" value={entity} onChange={(e) => setEntity(e.target.value)}>
        <option value="">All</option>{['campaign', 'segment', 'asset', 'schedule', 'experiment', 'metric_import', 'brand_rule'].map((x) => <option key={x}>{x}</option>)}</select>}>
        {loading && !data ? <Loading /> : error ? <ErrorBox message={error} /> : !data?.length ? <Empty title="No events" /> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200" data-testid="audit-table">
              <thead><tr><th className="th">When</th><th className="th">Actor</th><th className="th">Action</th><th className="th">Entity</th><th className="th">Details</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{data.map((e) => (
                <tr key={e.id}><td className="td whitespace-nowrap">{dt(e.at)}</td><td className="td">{e.actor}</td><td className="td font-medium">{e.action}</td><td className="td">{e.entity} #{e.entity_id}</td>
                  <td className="td max-w-md break-words font-mono text-xs text-slate-500">{JSON.stringify(e.details)}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}
