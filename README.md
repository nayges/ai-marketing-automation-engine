# AI Marketing Automation Engine

[![CI](https://github.com/nayges/ai-marketing-automation-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/nayges/ai-marketing-automation-engine/actions/workflows/ci.yml)

A marketing-operations app that takes a campaign from **brief → content drafts → brand checks → human approval →
approval calendar → metrics import → A/B analysis with uncertainty**. Segments use only non-sensitive company-level
attributes. Every tracked link comes from a validated UTM builder. Approval is bound to the exact content version.
**Nothing is ever published or sent automatically**: people post approved content themselves and then mark the calendar slot.

> **Demo data is synthetic, and the default generator is not AI.** The demo uses a fictional B2B software company
> ("Northwind Flow") with 800 generated accounts, 4 campaigns and simulated daily metrics drawn from known true rates.
> Drafts come from a deterministic template generator, labelled "template (mock, not AI)" in the UI. An optional
> OpenAI-compatible adapter exists, but it was only tested against a mocked HTTP transport, never a real provider.
> Every number below came from running the code in this repo. Built with an AI coding assistant; see
> [docs/AI_ASSISTED_DEVELOPMENT.md](docs/AI_ASSISTED_DEVELOPMENT.md).

![Performance dashboard](screenshots/01-performance-dashboard.png)

## Problem
Small marketing teams juggle briefs, copy variants, brand reviews, posting calendars and spreadsheets of ad metrics. Four things commonly go wrong:
- Copy with an unsubstantiated claim gets posted.
- A draft is edited after sign-off.
- Tracking links are built inconsistently.
- An A/B "winner" is called on a few hundred clicks or on unequal traffic.

AI drafting makes the first two problems more likely unless the workflow has hard controls.

## Solution
```
Brief → A/B drafts (template or optional LLM) → brand checks → submit → approval by someone else (bound to content hash)
      → calendar slot (plan only) → a person posts and marks it → metrics CSV / mock adapter → experiments with intervals
```
* **Brand rules engine** with 18 seeded rules (banned phrases, claims that need a disclaimer, channel length limits, caps,
  exclamation marks, link domain / UTM, sensitive language).
  - Blocking findings stop both submission and approval.
  - The checks run again at approval time.
* **Separation of duties.** Whoever generated or edited a draft cannot approve it.
  - An approval stores the content hash, so any later edit invalidates it and sends the draft back to `draft`.
  - Requesting changes or rejecting requires a comment.
* **Approval calendar.** A slot is `ready` only while its approved version is unchanged.
  - It becomes `at_risk` after its approval deadline (publish time − 2 days) and `missed` if the time passes.
  - It can be exported as `.ics`.
* **Metrics import** (generic or ad-platform CSV):
  - Rows are matched by `utm_campaign` + `utm_content`.
  - Empty cells stay **missing** (NULL, never zero) and never overwrite known values.
  - Re-importing the same file is a no-op (sha256).
  - Invalid rows are rejected with a reason.
* **A/B analysis**:
  - Wilson intervals per variant and Newcombe's interval for B − A, both suited to unequal sample sizes.
  - Verdicts are `insufficient_data` / `b_better` / `a_better` / `no_detectable_difference`, decided by the interval. The p-value is shown for reference only.
  - Concluding an under-powered test requires an explicit acknowledgement.

## Features (brief checklist)
| Brief item | Where |
| --- | --- |
| Campaign brief | `POST /api/campaigns`; `/campaigns` form. Brief text is untrusted: URLs, markup, braces and control characters are stripped before drafting |
| Segmentation (non-sensitive) | `services/segments.py`: 7 allow-listed company attributes. Protected or sensitive attributes are refused (token-based check, e.g. `age`, `gender`, `religion`, `health`). Values are checked against each attribute's allowed list or range. Live size preview |
| Content drafts | `POST /api/assets/generate`: variants A (benefit-led) and B (proof-led) per channel (email, LinkedIn, search ad, social) and segment, within channel limits. Idempotent per slot |
| Brand rules | `services/brand.py`; `/brand` page to try text, add or toggle rules (regexes validated, nested quantifiers refused) |
| Approval calendar | `POST /api/schedules`, `GET /api/schedules`, `/calendar`, `GET /api/calendar.ics`, `POST /api/schedules/{id}/mark-published` (human), `/cancel` |
| UTM builder | `services/utm.py`, `POST /api/utm/build`: https only, domain allow-list, no credentials, slug values, PII refused, controlled `utm_medium`, existing `utm_*` replaced |
| Metrics import | `POST /api/metrics/import` (upload), `POST /api/webhooks/metrics` (n8n), mock adapter `POST /api/analytics/sync` (demo only, synthetic) |
| A/B analysis with uncertainty | `services/stats.py`, `POST/GET /api/experiments`, `/experiments/{id}`, `POST /api/experiments/{id}/conclude` |
| Performance dashboard | `GET /api/dashboard`, `/`: every number is computed from stored rows |
| Approve endpoint | `POST /api/assets/{id}/approve` (and `/reject` with `changes_requested` or `rejected`) |
| Entities | Campaign, Segment (+AudienceAccount), Asset, Approval, Schedule, Metric (+MetricImport), Experiment, BrandRule, AuditEvent |
| No automatic publication | no publishing code or credentials; `publications.automatic` is always 0; n8n reminder never publishes (live-checked) |
| Audit trail | `audit_events`, append-only via a PostgreSQL trigger; `/audit` |

## Quick start (Linux / macOS)
Requirements: Python 3.12+, Node 22, PostgreSQL 15+.
```bash
createuser -P marketing          # password e.g. marketing_local_dev (local only)
createdb -O marketing marketing
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://marketing:marketing_local_dev@localhost:5432/marketing
python -m app.seed               # migrations + 800 accounts, 18 brand rules, 4 campaigns, 14 drafts, 376 metric rows, 5 experiments
uvicorn app.main:app --host 127.0.0.1 --port 8130
# new terminal
cd frontend && npm ci && npm run dev            # http://127.0.0.1:5230  (API docs: http://127.0.0.1:8130/docs)
```
`python -m app.seed --reset` empties the database first. `--reference-only` loads only the accounts, segments and brand rules.

## Quick start (Windows, PowerShell)
```powershell
cd backend; python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements-dev.txt
$env:DATABASE_URL = "postgresql+psycopg://marketing:marketing_local_dev@localhost:5432/marketing"
python -m app.seed
uvicorn app.main:app --host 127.0.0.1 --port 8130
# second window
cd frontend; npm ci; npm run dev
```
The Windows path was **not** executed for this release (it was built on Linux).

## Docker Compose
```bash
cp .env.example .env    # set POSTGRES_PASSWORD
docker compose up --build              # UI http://localhost:8083, API http://localhost:8130/docs
docker compose exec backend python -m app.seed
```
**Docker was not available on the build machine, so the Compose stack has not been started.** The commands it runs were executed natively.

## Demo
A five-minute script is in [docs/DEMO.md](docs/DEMO.md). Demo mode:
- is labelled on every page and uses only synthetic data;
- accepts any typed name as identity (this is not authentication);
- binds to localhost;
- exposes `/api/demo/load` and `/api/demo/reset`, which return 404 in production.

| | |
| --- | --- |
| ![Campaign brief and drafts](screenshots/02-campaign-brief-and-drafts.png) | ![Blocking brand findings](screenshots/03-brand-check-blocking.png) |
| ![Approval queue](screenshots/04-approval-queue.png) | ![Approval calendar](screenshots/05-approval-calendar.png) |
| ![A/B test, B better](screenshots/06-ab-test-b-better.png) | ![A/B test, insufficient data](screenshots/07-ab-test-insufficient-data.png) |
| ![Metrics import with rejected rows](screenshots/09-metrics-import-rejections.png) | ![Analytics check vs ground truth](screenshots/10-analytics-check-ground-truth.png) |
| ![UTM builder](screenshots/12-utm-builder.png) | ![Mobile](screenshots/14-mobile-dashboard.png) |

## Architecture
The stack is React (Vite, Tailwind, Recharts) → FastAPI → PostgreSQL (Alembic migrations). n8n is optional, for metric intake and digests, and the LLM endpoint is optional too.
Diagrams, trust boundaries and failure paths are in [ARCHITECTURE.md](ARCHITECTURE.md).

## API
OpenAPI is served at `/docs` and saved in [docs/openapi.json](docs/openapi.json) (35 paths). Main endpoints:

| Method & path | Purpose |
| --- | --- |
| `POST /api/campaigns` | create a campaign from a brief (validated; landing page must be on an allowed domain) |
| `POST /api/assets/generate` | A/B drafts for a channel and segment; brand-checked; idempotent per slot |
| `PATCH /api/assets/{id}` | edit: new version, re-check, invalidates earlier approvals |
| `POST /api/assets/{id}/submit` · `/approve` · `/reject` | review workflow (separation of duties, comment required to reject) |
| `POST /api/schedules` · `POST /api/schedules/{id}/mark-published` | plan a slot · record that a person posted it |
| `POST /api/metrics/import` · `POST /api/webhooks/metrics` | CSV import (multipart) · raw CSV from n8n (`X-Webhook-Secret`) |
| `POST /api/experiments` · `GET /api/experiments/{id}` · `POST …/conclude` | A/B analysis and human decision |
| `POST /api/utm/build` · `POST /api/segments/preview` · `POST /api/brand-check` | builders and checks without side effects |
| `GET /api/dashboard` · `GET /api/evaluation` · `GET /api/audit` | metrics, check against ground truth, audit |

## Data provenance
All files in [sample-data/](sample-data/README.md) were generated by `python backend/scripts/generate_sample_data.py` (seed 20261127).
- `audience_accounts.csv`: 800 fictional company accounts with business attributes only.
- `brand_rules.json`: 18 rules.
- `scenario.json`: campaigns, drafts with review history, slots and experiments.
- `metrics/`: three CSVs. Two use the generic layout and one the ad-platform layout; one of the generic files has invalid rows.
- `ground_truth.json`: the true CTR and conversion rates used to simulate the metrics.

Company names, domains (`*.example`) and people are invented.

## Tests
| Suite | Result (this machine) |
| --- | --- |
| Backend unit + API (pytest, PostgreSQL 17) | **120 passed**, 95 % line coverage |
| Frontend lint + type-check + build | passing |
| End-to-end (Playwright, Chromium) | **4 passed** (full flow, experiments and evaluation, UTM and dashboard, mobile) |
| n8n live check (n8n 1.123.102) | **11/11 passed** ([last run](workflows/live-check/last-run.txt)) |
| gitleaks (full history) | no leaks |

```bash
python -m pytest                                   # from the repo root (uses the marketing_test DB)
cd tests/e2e && npm ci && npx playwright test marketing.spec.ts
```

## Results on the synthetic scenario
These numbers come from `GET /api/dashboard`, `/api/experiments` and `/api/evaluation` after `python -m app.seed --reset`. Method details are in [docs/METRICS.md](docs/METRICS.md) and [BENCHMARKS.md](BENCHMARKS.md).
* **Draft turnaround:** median **30.0 h** from creation to approval (n = 10 approved assets; timestamps come from the scripted review history).
* **Approval rates:**
  - First-time approval rate **83.3 %** (10 of 12 reviewed assets).
  - Decision approval rate **84.6 %** (11 approved, 2 changes requested).
  - 1 draft blocked by brand rules.
* **Q4 launch:**
  - CTR **1.51 %** (95 % CI 1.45–1.56 %) and conversion rate **6.48 %** (5.62–7.45 %).
  - 97 % of daily rows complete.
* **Renewal campaign:** only **57 %** of rows are complete (the ad-platform export is missing values on purpose). Those cells are excluded, not zero-filled.
* **Experiments:**
  - Q4 email: **B better** (+0.96 pts, 95 % CI +0.60 to +1.35, with a 32,374 / 13,337 unequal split).
  - Q4 LinkedIn: **no detectable difference**.
  - Q4 search: **insufficient data** (447 / 222 clicks against a 400 minimum).
  - Renewal email: **no detectable difference**.
  - Renewal social: **B better**.
* **Check against the known truth:**
  - 10/10 per-asset CTR intervals and 9/10 conversion intervals contain the true rate.
  - **One of the five difference intervals misses the truth.** Renewal social reports +0.40 to +0.98 pts against a true +0.40 pts. That is expected roughly 1 time in 20 at 95 %.
* **Simulations** (20,000 per scenario):
  - Wilson coverage was 93.6–95.7 % across six (n, p) settings.
  - Newcombe coverage was 94.96–96.0 %.
  - With no true difference, the decision rule declared a winner in about **5 %** of runs (two-sided 95 %).
  - With a real +0.4 pt lift at about 13,000 impressions per arm, it found the lift in **77.6 %** of runs.
* **Drafting capacity:** **8.17 h** for 14 drafts under stated assumptions (45 min manual, 10 min review). This is an estimate of redirectable time, **not cash savings**.

## Security
Details are in [SECURITY.md](SECURITY.md). In summary:
- Production mode requires API keys that map to a person and a role (viewer / marketer / approver / admin), and demo endpoints return 404 there.
- Brief text and LLM output are treated as untrusted data. LLM output must be strict JSON within channel limits, with no links, markup or e-mail addresses, and it still goes through brand checks and human approval.
- Content is rendered as plain text, never HTML.
- UTM values are refused when they look like personal data, and segments cannot use sensitive attributes.
- The app sends security headers, rate-limits requests, caps body size, and writes JSON logs with e-mail and bearer-token redaction.
- The audit table rejects UPDATE and DELETE at the database level.

## Limitations
* All data is synthetic. Rates, turnaround and approval history were scripted or simulated from chosen true rates, so they show that the pipeline and the statistics behave correctly. They say nothing about real campaign performance.
* The default generator fills templates and does not write creative copy. The optional LLM adapter was **not run against a real provider**; it was tested only with a mocked transport (valid output, invalid output, 5xx retry, fallback).
* Brand rules are regex/keyword based. They catch listed phrases and patterns, not every misleading claim. That is why a human approves every draft.
* Statistics cover two-arm tests on independent proportions (CTR or conversion) with a fixed confidence level:
  - no sequential-testing correction (repeatedly checking a running test inflates false positives);
  - no multiple-comparison correction;
  - no Bayesian or revenue metrics.
* Daily rows are treated as independent trials, so clustering by day or audience is ignored.
* There are no real analytics or ad-platform connectors, only CSV import and a labelled mock adapter. No publishing integration exists, by design.
* Demo identities are typed names. Production keys are static, from environment variables (no SSO).
* Docker Compose and the Windows instructions were not executed. The n8n Docker image was not started; the n8n CLI of the same version was.
* Rate limiting is in memory (single instance).

## Roadmap
GA4 / ad-platform read-only adapters behind the same import validation · sequential testing (e.g. alpha spending) and
multiple-comparison control · brand-rule suggestions from reviewer comments · SSO/OIDC · optional LLM provider evaluation
on a labelled set of briefs · scheduled-post reminders to Slack/e-mail via n8n (still human publishing).

## Resume bullets (truthful)
* Built (with an AI coding assistant) a marketing-automation app in FastAPI/React/PostgreSQL. It covers campaign briefs, A/B content drafts, a brand-rules engine and an approval calendar. Approvals are bound to content hashes with separation of duties, and nothing is published automatically.
* Implemented A/B analysis with Wilson and Newcombe intervals for unequal samples and missing data. A 20,000-run simulation per scenario confirmed close to nominal 95 % coverage and about a 5 % false-winner rate; a scenario with known true rates showed honest misses (1 of 5 difference intervals).
* Shipped with 120 backend tests (95 % coverage), 4 Playwright end-to-end tests, 3 n8n workflows verified against a live n8n (11/11 checks), and GitHub Actions CI.

## AI-assisted development
See [docs/AI_ASSISTED_DEVELOPMENT.md](docs/AI_ASSISTED_DEVELOPMENT.md) and the interview notes in [docs/INTERVIEW.md](docs/INTERVIEW.md).

## License
MIT. See [LICENSE](LICENSE).
