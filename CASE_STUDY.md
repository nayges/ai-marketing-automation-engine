# Case study (fictional)

> **Everything in this case study is invented** to explain how the software would be used. "Northwind Flow", its
> customers and staff do not exist. The numbers quoted come from the synthetic scenario in this repo, not from a real
> deployment. There has been no real deployment.

## Situation
Northwind Flow is a fictional 60-person B2B analytics software company. Its two-person marketing team runs email, LinkedIn,
search and social campaigns. The (fictional) head of marketing lists these pain points:
- Copy with "guaranteed" claims slipped through twice.
- Approvals happen in chat threads, with no record of which version was approved.
- UTM tags are inconsistent, so channel reports don't add up.
- "Winning" variants are picked from dashboards without sample sizes.

## What was set up (in the demo)
* 800 accounts with business attributes and 4 segments (for example "Mid-size manufacturing & logistics" or "Customers inactive 30+ days").
* 18 brand rules, including no guarantees, numeric claims needing a disclaimer, channel length limits and the link domain.
* 4 campaigns:
  - a Q4 launch and a renewal campaign, both with metrics;
  - a webinar whose brief contains "Guaranteed 40% faster month-end close" (blocked);
  - a draft spring campaign.
* Marketers draft, a different person approves, slots are planned on the calendar, and people post by hand.

## What the synthetic run shows
* The guaranteed-claim email was **blocked** (4 blocking findings) and could not be submitted.
* 10 of 12 reviewed drafts were approved the first time. Median draft-to-approval time was 30 h (scripted timestamps).
* One slot was **at risk** because its draft was still in review two days before posting.
* The renewal metrics export was missing values in 43 % of rows. The dashboard shows a 57 % completeness figure instead of treating the gaps as zero.
* Of five A/B tests:
  - two showed a real lift (B better);
  - two had no detectable difference;
  - one was flagged **insufficient data** even though its p-value was 0.0017, because each ad needed 400 clicks first.

## What it would *not* tell the team
* Whether real copy performs better. The data was simulated from chosen rates.
* Cash savings. The 8.17 h drafting-capacity figure is an estimate under stated assumptions, not a budget reduction.

## Suggested pilot (if this were real)
1. Import the last quarter's real ad exports and check the dashboard against the platforms' own reports.
2. Run the approval workflow for one campaign alongside the current process.
3. Add rules learned from reviewer comments.
4. Only then consider the LLM adapter, evaluated on labelled briefs.
