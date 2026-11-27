import type { Asset, AuditEvent, BrandRule, Campaign, Dashboard, Evaluation, Experiment, Finding, Meta, MetricImport, Performance, ScheduleRec, Segment } from './types'

export class ApiError extends Error {
  status: number
  findings: Finding[]
  constructor(status: number, message: string, findings: Finding[] = []) { super(message); this.status = status; this.findings = findings }
}

const KEY = 'marketing_api_key'
export const apiKey = () => sessionStorage.getItem(KEY) ?? ''
export const setApiKey = (k: string) => sessionStorage.setItem(KEY, k)

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers: Record<string, string> = {}
  if (init.body && !(init.body instanceof FormData)) headers['Content-Type'] = 'application/json'
  if (apiKey()) headers['X-API-Key'] = apiKey()
  let res: Response
  try {
    res = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } })
  } catch {
    throw new ApiError(0, 'Cannot reach the API server. Is the backend running?')
  }
  if (!res.ok) {
    let body: { detail?: string | { message: string; findings: Finding[] }; errors?: { loc: string[]; msg: string }[] } = {}
    try { body = await res.json() } catch { /* non-JSON error */ }
    const extra = body.errors?.length ? ': ' + body.errors.map((e) => `${e.loc.slice(1).join('.')} ${e.msg}`).join('; ') : ''
    if (body.detail && typeof body.detail === 'object') throw new ApiError(res.status, body.detail.message, body.detail.findings)
    throw new ApiError(res.status, ((body.detail as string) ?? `Request failed (${res.status})`) + extra)
  }
  return res
}
const request = async <T>(path: string, init: RequestInit = {}) => (await raw(path, init)).json() as Promise<T>
const post = <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })
const patch = <T>(path: string, body: unknown) => request<T>(path, { method: 'PATCH', body: JSON.stringify(body) })

export type CampaignFull = Campaign & { assets: Asset[]; experiments: { id: number; name: string; metric: string; status: string }[]; performance: Performance }
type ImportResp = { created: boolean; import: MetricImport }

export const api = {
  meta: () => request<Meta>('/api/meta'),
  dashboard: () => request<Dashboard>('/api/dashboard'),
  campaigns: () => request<Campaign[]>('/api/campaigns'),
  campaign: (id: string | number) => request<CampaignFull>(`/api/campaigns/${id}`),
  createCampaign: (body: Record<string, unknown>) => post<Campaign>('/api/campaigns', body),
  setCampaignStatus: (id: number, status: string, actor: string) => patch<Campaign>(`/api/campaigns/${id}`, { status, actor }),
  segments: () => request<Segment[]>('/api/segments'),
  previewSegment: (rules: unknown[]) => post<{ matching_accounts: number; total_accounts: number; description: string }>('/api/segments/preview', { rules }),
  createSegment: (body: Record<string, unknown>) => post<Segment>('/api/segments', body),
  generate: (body: { campaign_id: number; channel: string; segment_id: number | null; variants: string[]; actor: string }) =>
    post<{ generator: string; items: { created: boolean; note: string | null; asset: Asset }[] }>('/api/assets/generate', body),
  assets: (q = '') => request<Asset[]>(`/api/assets${q}`),
  asset: (id: string | number) => request<Asset>(`/api/assets/${id}`),
  editAsset: (id: number, body: Record<string, unknown>) => patch<Asset>(`/api/assets/${id}`, body),
  submit: (id: number, actor: string) => post<Asset>(`/api/assets/${id}/submit`, { actor }),
  approve: (id: number, actor: string, comment?: string) => post<{ created: boolean; asset: Asset }>(`/api/assets/${id}/approve`, { actor, comment }),
  reject: (id: number, decision: 'changes_requested' | 'rejected', comment: string, actor: string) =>
    post<{ created: boolean; asset: Asset }>(`/api/assets/${id}/reject`, { decision, comment, actor }),
  approvals: () => request<{ queue: Asset[]; history: (Asset['approvals'][number] & { headline: string; channel: string; campaign_name: string })[] }>('/api/approvals'),
  schedules: () => request<ScheduleRec[]>('/api/schedules'),
  schedule: (body: { asset_id: number; publish_at: string; note?: string; actor: string }) => post<{ created: boolean; schedule: ScheduleRec }>('/api/schedules', body),
  markPublished: (id: number, actor: string, external_ref?: string) => post<ScheduleRec>(`/api/schedules/${id}/mark-published`, { actor, external_ref: external_ref || null }),
  cancelSchedule: (id: number, actor: string, reason: string) => post<ScheduleRec>(`/api/schedules/${id}/cancel`, { actor, reason }),
  calendarIcs: async () => (await raw('/api/calendar.ics')).blob(),
  utm: (body: Record<string, string>) => post<{ url: string; params: Record<string, string>; warnings: string[] }>('/api/utm/build', body),
  importMetrics: (file: File, actor: string) => {
    const fd = new FormData(); fd.append('file', file)
    return request<ImportResp>(`/api/metrics/import?actor=${encodeURIComponent(actor)}`, { method: 'POST', body: fd })
  },
  imports: () => request<MetricImport[]>('/api/metrics/imports'),
  syncMock: (body: { campaign_id: number; start_date: string; end_date: string; actor: string }) => post<ImportResp & { synthetic: boolean }>('/api/analytics/sync', body),
  experiments: () => request<Experiment[]>('/api/experiments'),
  experiment: (id: string | number) => request<Experiment>(`/api/experiments/${id}`),
  createExperiment: (body: Record<string, unknown>) => post<Experiment>('/api/experiments', body),
  conclude: (id: number, body: { decision: string; acknowledge_insufficient: boolean; actor: string }) => post<Experiment>(`/api/experiments/${id}/conclude`, body),
  brandRules: () => request<BrandRule[]>('/api/brand-rules'),
  createRule: (body: Record<string, unknown>) => post<BrandRule>('/api/brand-rules', body),
  toggleRule: (id: number, active: boolean, actor: string) => patch<BrandRule>(`/api/brand-rules/${id}`, { active, actor }),
  brandCheck: (body: Record<string, string>) => post<{ findings: Finding[]; blocking: number }>('/api/brand-check', body),
  evaluation: () => request<Evaluation>('/api/evaluation'),
  audit: (entity = '') => request<AuditEvent[]>(`/api/audit?limit=300${entity ? `&entity=${entity}` : ''}`),
  loadDemo: () => post<Record<string, unknown>>('/api/demo/load', {}),
  resetDemo: () => post<{ status: string }>('/api/demo/reset'),
}

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
