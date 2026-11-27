export type Channel = 'email' | 'linkedin' | 'search_ad' | 'social'

export interface Meta {
  app: string; version: string; mode: 'demo' | 'production'; demo: boolean
  generator: { mode: string; label: string }
  analytics_adapters: string[]; publishing: string
  policy: { allowed_link_domains: string[]; approval_lead_days: number; confidence_level: number; min_sample_per_variant: number }
  utm: { mediums: string[]; channel_defaults: Record<string, [string, string]> }
  segment_attributes: Record<string, { type: 'enum' | 'int'; values?: string[]; min?: number; max?: number }>
}

export interface Campaign {
  id: number; slug: string; name: string; objective: string; product: string; key_message: string; proof_point: string | null
  offer: string | null; cta: string; channels: Channel[]; start_date: string; end_date: string; budget: string; currency: string
  landing_url: string; status: string; created_by: string; created_at: string
  assets?: number; assets_by_status?: Record<string, number>; experiments?: number
}

export interface Finding { code: string; severity: 'blocking' | 'warning'; field: string; message: string; excerpt: string }
export interface ApprovalRec { id: number; asset_id: number; asset_version: number; content_hash: string; decision: string; approver: string; comment: string | null; valid: boolean; created_at: string }

export interface ScheduleRec {
  id: number; asset_id: number; campaign_id: number; campaign_name: string; channel: Channel; variant: string; headline: string; asset_status: string
  publish_at: string; status: string; state: string; approval_due: string; approved: boolean; created_by: string
  published_by: string | null; published_at: string | null; external_ref: string | null; note: string | null
}

export interface Asset {
  id: number; campaign_id: number; campaign_name: string; segment_id: number | null; segment_name: string | null; channel: Channel; variant: 'A' | 'B'
  angle: string; headline: string; body: string; cta: string; link_url: string; utm_content: string; status: string; generator: string
  generation_ms: number | null; brand_findings: Finding[]; blocking_findings: number; version: number; content_hash: string; created_by: string
  editors: string[]; created_at: string; updated_at: string; submitted_at: string | null; approved_at: string | null; publishable: boolean
  approvals: ApprovalRec[]; schedules: ScheduleRec[]
  audit?: { at: string; actor: string; action: string; details: Record<string, unknown> }[]
}

export interface Performance {
  campaign_id: number; name: string; slug: string; status: string; rows: number; rows_complete: number; completeness: number | null
  impressions: number; clicks_known: number; conversions_known: number; ctr: string | null; ctr_interval: [number, number] | null; ctr_sample: number
  conversion_rate: string | null; conversion_interval: [number, number] | null; conversion_sample: number; spend: string; currency: string
  budget: string; cost_per_conversion: string | null; cost_per_conversion_rows: number; spend_note: string
}

export interface Segment { id: number; name: string; description: string; rules: { attribute: string; op: string; value: unknown }[]; size: number; created_by: string; created_at: string }

export interface Analysis {
  a: { successes: number; trials: number; rate: string | null; interval: [number, number] | null }
  b: { successes: number; trials: number; rate: string | null; interval: [number, number] | null }
  confidence: number; min_sample: number; sample_ratio: number | null
  difference: { b_minus_a: number; low: number; high: number; relative_lift: number | null } | null
  p_value: number | null; verdict: string; explanation: string; trial_unit: string; warnings: string[]
  data: Record<'a' | 'b', { rows: number; rows_used: number; rows_excluded_missing: number }>
}

export interface Experiment {
  id: number; campaign_id: number; campaign_name: string; name: string; hypothesis: string; metric: 'ctr' | 'conversion_rate'; min_sample: number
  status: string; decision: string | null; decided_by: string | null; created_by: string; created_at: string
  variant_a: { id: number; headline: string; channel: string; variant: string }; variant_b: { id: number; headline: string; channel: string; variant: string }
  analysis: Analysis
}

export interface MetricImport {
  id: number; source: string; filename: string | null; rows_total: number; rows_inserted: number; rows_updated: number; rows_rejected: number
  rows_with_missing_values: number; errors: { row: number; reason: string }[]; imported_by?: string; created_at: string
}

export interface Dashboard {
  campaigns: number; campaigns_by_status: Record<string, number>; assets: number; assets_by_status: Record<string, number>
  assets_by_generator: Record<string, number>
  draft_turnaround_hours: { median: number | null; n: number; definition: string }; generation_ms_median: number | null
  approval: { assets_reviewed: number; approved_first_time: number; first_time_approval_rate: number | null; decisions: Record<string, number>; approval_rate: number | null; awaiting_review: number }
  brand_findings_by_code: Record<string, number>; assets_blocked_by_brand_rules: number
  schedules: number; schedule_states: Record<string, number>
  publications: { automatic: number; marked_published_by_people: number; note: string }
  metric_imports: number; metric_rows: number; performance: Performance[]
  experiments: { id: number; name: string; metric: string; status: string; verdict: string; a_rate: string | null; b_rate: string | null; a_trials: number; b_trials: number; difference: Analysis['difference'] }[]
  capacity_estimate: { kind: string; hours: number; value_at_hourly_cost: string; formula: string; assumptions: Record<string, number>; cash_savings: null; note: string }
  confidence_level: number
}

export interface BrandRule { id: number; code: string; kind: string; field: string; channel: string | null; pattern: string; severity: string; message: string; active: boolean }

export interface Evaluation {
  available: boolean; reason?: string; confidence_level: number; method: string
  interval_coverage: Record<'ctr' | 'cvr', { covered: number; n: number; rate: number | null }>
  assets: { asset_id: number; slot: string; rows: number; ctr?: Cover; cvr?: Cover }[]
  experiments: { id: number; name: string; metric: string; verdict: string; true_b_minus_a: number; interval: [number, number] | null; interval_covers_truth: boolean | null; designed_as: string }[]
}
export interface Cover { true: number; observed: number; interval: [number, number]; trials: number; covers_truth: boolean }

export interface AuditEvent { id: number; at: string; actor: string; action: string; entity: string; entity_id: number | null; details: Record<string, unknown> }
