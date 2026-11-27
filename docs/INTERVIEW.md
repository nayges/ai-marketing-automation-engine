# Interview guide

This project was built with an AI coding assistant under my direction (see [AI_ASSISTED_DEVELOPMENT.md](AI_ASSISTED_DEVELOPMENT.md)).
I can explain the design and trade-offs below and walk through the code, but I should not claim I wrote every line myself.

**Why is the default generator a template and not an LLM?**
- Anyone can run the demo without a paid key, and the tests are deterministic.
- It makes the point that the *controls* matter more than the generator.
- The optional OpenAI-compatible adapter goes through the same path: its output is validated, brand-checked and approved by a person. If anything fails, it falls back to the template.
- I haven't evaluated a real model yet; that is listed as a limitation.

**How do you stop someone editing copy after it was approved?**
- Each approval stores the SHA-256 of channel, headline, body, CTA and link.
- Any edit bumps the version, marks earlier approvals invalid, and sends the asset back to draft.
- The calendar's `ready` state and *mark published* both require a valid approval for the current hash.

**Why Wilson and Newcombe instead of the normal approximation?**
- Click and conversion rates are small and arms are often unequal.
- The Wald interval under-covers there (91 % at n = 200, p = 2 % in my simulation, vs 93.6 % for Wilson).
- Newcombe's method combines the two Wilson intervals for the difference.
- I decide with the interval and show the p-value only for reference.

**Why does a test with p = 0.0017 say "insufficient data"?**
- A minimum sample per arm is set before looking. A small test can show a big, significant-looking lift by chance, and the true effect is usually smaller.
- The app makes the person explicitly acknowledge this if they still want to conclude.

**How are missing metrics handled?**
- Empty cells become NULL and never zero, and a later file can fill them without erasing known values.
- Each rate is computed only over rows where both its numerator and denominator are known.
- Completeness is shown next to the rate.

**What does "non-sensitive segmentation" mean in code?**
- Only seven company-level attributes are allow-listed, with fixed values or ranges.
- Attribute names are also checked against a token and stem list of protected characteristics (age, gender, religion, health…), so they are refused even if someone adds them to the data.

**What would you do before real use?**
- Read-only GA4 and ad-platform adapters that feed the same import validation.
- Sequential-testing correction.
- SSO.
- An evaluation of an LLM on labelled briefs, measuring brand-rule pass rate and reviewer edit distance.
- A pilot that runs alongside the current approval process.
