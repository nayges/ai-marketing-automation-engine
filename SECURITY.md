# Security

## Reporting
Please open a private security advisory on GitHub (Security → Report a vulnerability). Do not include real customer data.

## Model
* **Modes.**
  - `APP_MODE=demo` (default) binds to 127.0.0.1 and uses synthetic data. Actor names are typed and labelled as *not* authentication. `/api/demo/*` and the mock analytics adapter are enabled.
  - `APP_MODE=production` fails at start-up without `API_KEYS`. Every route except health and meta needs `X-API-Key`, and the key decides the actor and role. Demo endpoints and the mock adapter return 404.
* **Least privilege.**
  - `viewer` can only read and use the side-effect-free builders and checks.
  - `marketer` handles briefs, drafts, edits, segments, slots and imports.
  - `approver` approves, rejects and concludes experiments.
  - `admin` can do all of that and also manage brand rules.
  - n8n gets only the webhook secret plus a viewer key. No role can publish; there is no publishing code.
* **Separation of duties.** Anyone who generated or edited a draft cannot approve it. Approvals are bound to the content hash, so an edit invalidates them.
* **Untrusted content.**
  - Brief text is sanitised before use.
  - Optional LLM output must pass strict validation and is never executed or rendered as HTML.
  - Regexes in brand rules are length-limited, compiled at save time, and refused if they contain nested quantifiers (ReDoS guard).
  - CSV rows are validated individually, and SQL goes through ORM parameters only.
* **Privacy.**
  - Segments refuse protected or sensitive characteristics.
  - The demo audience has company-level attributes only (no names or e-mails).
  - UTM values containing an e-mail address or a run of 7+ digits (e.g. a phone or account number) are refused because they would leak into analytics tools.
* **Integrity.** Money is stored as `NUMERIC(12,2)` and serialised as decimal strings. CHECK constraints guard statuses and metric ranges. The audit table is append-only via a trigger.
* **Logging.**
  - JSON lines carry request id, path, status, duration, event names and ids.
  - E-mail addresses and bearer tokens are redacted.
  - Brief or draft text is not logged, and the LLM key is never logged.
* **HTTP.** Security headers (CSP on API responses, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy, no-store), CORS allow-list, in-memory rate limit, body limit.
* **Secrets.** Only `.env.example` with placeholders is committed. gitleaks runs in CI and was run on the full history before publishing.

## Known gaps
- Static API keys (no SSO or rotation) and an in-memory rate limit.
- Brand rules can't prove a claim is true; only a human reviewer can.
- The LLM adapter sends brief facts to the configured provider when enabled, so review the provider's data terms first.
