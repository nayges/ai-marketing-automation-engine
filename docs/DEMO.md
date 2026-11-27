# Five-minute demo script

Setup: run `python -m app.seed --reset`, start the API (8130) and the UI (5230), then open http://127.0.0.1:5230.

1. **Dashboard (0:00–0:45).**
   - Point out the demo banner: synthetic data, template generator "mock, not AI", nothing is published.
   - Show draft turnaround of 30 h (n = 10) and first-time approval of 83.3 %.
   - Show 1 slot at risk and **0 automatic publications**.
   - Show the CTR chart with 95 % intervals and the capacity card ("not cash savings").
2. **Blocked claim (0:45–1:45).**
   - Open Campaigns → *Month-end close webinar* and the Email A draft.
   - It shows 4 blocking findings (guarantee, numeric claim without disclaimer).
   - Click *Submit for review* to show the refusal.
3. **New brief → approval (1:45–3:15).**
   - Create a campaign with the key message "Guaranteed 50% faster close https://evil.example". The link is stripped.
   - Generate email drafts. Variant A is blocked, so edit the subject and body; the checks pass (version 2).
   - Submit, then try to approve as *Sam Marketer*. This is refused (separation of duties). Approve as *Priya Approver* instead.
   - Plan a slot. It shows as `ready`.
4. **Calendar (3:15–3:45).** Show the at-risk slot and *Mark posted*. Mark posted is disabled for unapproved content. Download the `.ics`.
5. **Metrics & experiments (3:45–4:45).**
   - Metrics import history shows 6 rejected rows with reasons.
   - Experiments:
     - *Q4 email* is B better, with a 70/30 split noted.
     - *Q4 search* is insufficient data even though p = 0.0017. Concluding requires the acknowledgement box.
6. **Honesty check (4:45–5:00).** Open *Analytics check*. One of five difference intervals misses the known truth, which is expected about 1 time in 20.
