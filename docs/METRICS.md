# Metric definitions

| Metric | Definition | Sample / caveats |
| --- | --- | --- |
| Draft turnaround | median hours from `asset.created_at` to `approved_at`, over currently approved assets | demo timestamps are scripted (back-dated), not observed work |
| First-time approval rate | assets whose first decision was `approved` ÷ assets with any decision | counts only reviewed assets |
| Approval rate | `approved` decisions ÷ (approved + changes_requested + rejected) decisions | invalidated decisions are still counted as decisions made |
| Brand-blocked drafts | non-rejected assets with ≥ 1 blocking finding | rule-based; not a measure of truthfulness |
| CTR | Σ clicks ÷ Σ impressions over days where **both** are reported | missing cells are excluded, never zero |
| Conversion rate | Σ conversions ÷ Σ clicks over days where both are reported | same |
| Cost per conversion | Σ spend ÷ Σ conversions over days where both are reported | campaign currency; no FX conversion |
| Data completeness | rows with all four values ÷ rows | shown next to every rate |
| Intervals | Wilson score (per rate), Newcombe hybrid score (B − A), confidence `CONFIDENCE_LEVEL` (0.95) | treats daily rows as independent trials |
| Verdict | `insufficient_data` if either arm < `min_sample` trials; else `b_better` / `a_better` if the B − A interval excludes 0; else `no_detectable_difference` | the p-value (pooled z-test) is reference only; no peeking correction |
| Drafting capacity (estimate) | drafts × (`MANUAL_MINUTES_PER_DRAFT` 45 − `REVIEW_MINUTES_PER_DRAFT` 10) ÷ 60 | assumptions, not measurements; `cash_savings` is always `null` |
| Publications | automatic = 0 by construction; manual = slots marked `published_manually` by people | |
