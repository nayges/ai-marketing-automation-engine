# AI-assisted development

* **What the AI assistant did:**
  - Wrote most of the backend, frontend, sample-data generator, tests, n8n workflows and documentation from the project brief.
  - Ran the test suites, the benchmark, the n8n live check and Playwright.
  - Captured the screenshots from the running app.
  - Fixed the bugs it found (listed in BENCHMARKS.md).
* **What the owner did:** chose the project and brief and set the constraints:
  - synthetic data only;
  - no fabricated results;
  - human approval before anything is published;
  - no automatic publishing.

  The owner also authorised publication to their GitHub account.
* **How results were kept honest:**
  - Every number in the docs comes from a command that was run on 2026-11-27.
  - Anything not run (Docker Compose, Windows setup, a real LLM provider, real analytics) is listed as a limitation.
  - The interval that misses the truth is reported, not hidden.
* **Where reviewers should start:** `backend/app/services/workflow.py`, `stats.py`, `brand.py`, `metrics_import.py` and `tests/backend/`.
