# Architecture

```mermaid
flowchart LR
  subgraph Untrusted["Untrusted input"]
    B[Brief text typed by a marketer]:::u
    L[Optional LLM output]:::u
    CSV[Metrics CSV: upload / n8n webhook]:::u
  end
  subgraph App["FastAPI (127.0.0.1:8130)"]
    C[Campaign: validated brief<br/>landing page on allowed domain]
    S[Segments: allow-listed business attributes<br/>sensitive attributes refused]
    G[Draft generator<br/>template (default) / OpenAI-compatible (optional)<br/>clean() strips URLs, markup, braces]
    U[UTM builder: https, domain allow-list,<br/>slug values, PII refused]
    R[Brand checks: 18 rules<br/>blocking / warning]
    A[Approval: other person, comment for changes,<br/>bound to content hash]
    K[Calendar: plan only; ready / awaiting / at_risk / missed]
    I[Metrics import: sha256 idempotent, row validation,<br/>missing stays NULL]
    X[Experiments: Wilson + Newcombe intervals,<br/>min sample, verdict]
    D[Dashboard: computed from rows]
  end
  DB[(PostgreSQL<br/>audit_events append-only trigger)]
  UI[React UI] --> App
  B --> C --> G
  S --> G
  L -->|strict JSON, limits, no links| G
  G --> U --> R --> A --> K
  K -->|reminder only| P[Person posts by hand<br/>then marks the slot]:::h
  CSV -->|X-Webhook-Secret| I --> X --> D
  App --- DB
  classDef u fill:#fde68a
  classDef h fill:#bbf7d0
```

## Components
| Layer | Files | Notes |
| --- | --- | --- |
| HTTP | `app/main.py`, `app/routers/api.py`, `app/security.py` | request log, security headers, rate limit, body limit, CORS, API-key roles |
| Drafting | `services/generator.py` | template generator; optional LLM adapter with timeout, bounded retries (5xx/429 only), output validation, template fallback |
| Policy | `services/brand.py`, `utm.py`, `segments.py` | pure functions, unit-tested; brand rules stored in the DB and editable by admins |
| Workflow | `services/workflow.py` | asset lifecycle, approvals, schedules, experiments; every change writes an audit event |
| Analytics | `services/metrics_import.py`, `stats.py`, `dashboard.py`, `evaluation.py`, `adapters/analytics.py` | import, intervals, dashboard, check against ground truth, mock adapter |
| Data | `models.py`, `migrations/` | Alembic migration; CHECK constraints; unique slot index; trigger forbids UPDATE/DELETE on `audit_events` |

## Asset lifecycle
```mermaid
stateDiagram-v2
  [*] --> draft: generated (brand-checked)
  draft --> draft: edit (new version, re-checked)
  draft --> in_review: submit (no blocking findings)
  in_review --> approved: approver ≠ author/editor, re-checked
  in_review --> changes_requested: comment required
  in_review --> rejected: comment required
  changes_requested --> in_review: edit + submit
  approved --> draft: any edit invalidates approval
  approved --> [*]: scheduled, posted by a person, marked
```

## Trust boundaries
1. **Brief text** is untrusted. Before it is used in a draft or sent to a model, URLs, `<>{}[]` backticks, backslashes, pipes and control characters are removed. Drafts are rendered as plain text in React (no `dangerouslySetInnerHTML`).
2. **LLM output** (optional) is untrusted:
   - The system prompt says that facts are data.
   - The response must be a JSON object with exactly `headline`, `body` and `cta` strings, within the channel limits, with no links, markup, braces or `@`.
   - On any failure the template is used and the reason is stored.
   - Accepted output is brand-checked and needs human approval like any draft.
3. **Metrics files** are untrusted:
   - Upload size is limited and the file must be UTF-8.
   - The header must match one of two layouts.
   - Every row is type- and range-checked (dates inside the campaign window, clicks ≤ impressions, conversions ≤ clicks, non-negative spend) and must match a known `utm_campaign` / `utm_content`. A failing row is rejected with its reason.
4. **Human actors.** In production the API key decides the actor and role:
   - marketer: briefs, drafts, edits, slots, imports;
   - approver: decisions, concluding experiments;
   - admin: brand rules.

   Separation of duties is checked against the asset's stored author/editor list, not client input.
5. **n8n** is a separate zone. It holds only the webhook secret (metrics import) and a viewer key (digests). It cannot approve or publish.
6. **Publishing platforms** are outside the system. No credentials or code for them exist.

## Failure paths
| Failure | Behaviour |
| --- | --- |
| LLM timeout / 5xx / 429 | up to `LLM_MAX_ATTEMPTS` (default 2) with backoff ≤ 2 s, then template fallback with the reason in `note` |
| LLM 4xx or invalid output | no retry (or validation error), template fallback |
| Brief contains a guarantee or numeric claim | draft is generated but carries blocking findings; submit and approve are refused until it is edited |
| Brand rule changed after a draft was generated | rules are re-run at approval time, so an approval reflects the rules active at that moment |
| Approval retried | idempotent per (asset, version, approver, decision) |
| Edit after approval | approvals for the old hash marked invalid; asset back to `draft`; calendar slot becomes awaiting / at risk |
| Slot not approved in time | `at_risk` after `publish_at − APPROVAL_LEAD_DAYS`; `missed` after `publish_at`; nothing is posted |
| Mark-published on unapproved content | 409 refused |
| Same metrics file twice | same sha256 → existing import returned, no rows changed |
| Row with empty cells | stored as NULL; existing known values are not overwritten; excluded from that metric's rate |
| Too little data for a test | verdict `insufficient_data`; concluding needs `acknowledge_insufficient=true` |
| DB error | 503 `Database error`, transaction rolled back |
| Unknown exception | 500 with a generic message; only the error type is logged |
