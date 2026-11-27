# Benchmarks

Reproduce with `python backend/scripts/benchmark.py --api http://127.0.0.1:8130`. The `--api` part resets the demo DB and then reloads the scenario.
Raw output: [docs/benchmark-results.json](docs/benchmark-results.json). Run on 2026-11-27 01:22 EST, Linux x86_64, Python 3.13.5,
with PostgreSQL 17 on the same machine.

## 1. Interval coverage (does "95 %" mean 95 %?)
Binomial counts were drawn from **known** rates (seed 20261127), with 20,000 simulations per row. Coverage is the share of
intervals that contain the true rate.

| n | true p | Wilson coverage | Wald coverage (shown for comparison, not used) | median Wilson width |
| --- | --- | --- | --- | --- |
| 200 | 0.02 | 0.9359 | 0.9121 | 4.25 pts |
| 1,000 | 0.02 | 0.9477 | 0.9514 | 1.77 pts |
| 13,000 | 0.03 | 0.9498 | 0.9466 | 0.59 pts |
| 450 | 0.035 | 0.9470 | 0.9422 | 3.50 pts |
| 220 | 0.09 | 0.9574 | 0.9509 | 7.66 pts |
| 300 | 0.5 | 0.9393 | 0.9393 | 11.24 pts |

Newcombe interval for B − A:

| n A / n B | p A / p B | coverage |
| --- | --- | --- |
| 32,000 / 13,000 | 0.030 / 0.039 | 0.9512 |
| 13,000 / 13,000 | 0.025 / 0.025 | 0.9496 |
| 447 / 222 | 0.035 / 0.09 | 0.9520 |
| 150 / 225 | 0.04 / 0.04 | 0.9600 |
| 13,000 / 12,600 | 0.012 / 0.016 | 0.9513 |

**Reading:**
- Coverage is close to nominal, with Monte-Carlo error of about ±0.3 pts.
- Wilson is noticeably better than the textbook Wald interval at small n with a rare event (93.6 % vs 91.2 % at n = 200, p = 2 %).
- Coverage below 95 % at n = 200 and n = 300 is a known property of discrete binomial intervals.

## 2. The decision rule (min sample 1,000, 95 % interval for B − A)
| Scenario | b_better | a_better | no detectable difference |
| --- | --- | --- | --- |
| no true difference, equal split | 2.44 % | 2.55 % | 95.00 % |
| no true difference, 70/30 split | 2.60 % | 2.41 % | 94.99 % |
| real +0.9 pt lift, 32k / 13k | 99.69 % | 0 % | 0.31 % |
| real +0.4 pt lift, ~13k each | 77.61 % | 0 % | 22.39 % |
| tiny +0.05 pt lift, 65k each | 21.77 % | 0.06 % | 78.17 % |

**Reading:**
- When nothing differs, about 5 % of tests still declare a winner. That is the price of a two-sided 95 % interval, and it gets worse if people peek repeatedly. That limitation is documented, with no sequential correction implemented.
- Real but small lifts are often missed. "No detectable difference" does not mean "no difference".

## 3. Check against the scenario's ground truth
From `GET /api/evaluation` after `python -m app.seed --reset`:
- 10/10 per-asset CTR intervals and 9/10 conversion intervals contain the true rate.
- 4/5 experiment difference intervals contain the true difference. **Renewal social** reports +0.40 to +0.98 pts while the truth is +0.40 pts, a miss. With 25 intervals at 95 %, about one miss is expected.

## 4. API timings (single uvicorn process, local PostgreSQL)
| Operation | Result |
| --- | --- |
| Load scenario without metrics (`/api/demo/load`) | 0.23 s |
| Import 285-row CSV | 130.9 ms |
| Re-import the same file (sha256 no-op) | 6.0 ms |
| Generate an A/B pair (template) | median 11.4 ms (4 channels) |
| `POST /api/brand-check` | median 3.8 ms, p95 4.6 ms (n = 50) |
| `GET /api/dashboard` | median 17.4 ms, p95 27.3 ms (n = 30) |
| `GET /api/experiments` | median 13.7 ms, p95 16.4 ms (n = 30) |

The p95 values are nearest-rank. These are laptop-class numbers for a small data set, not load-test results.

## Bugs found while measuring (fixed)
* A Wilson bound at 0 successes came out as `1e-17` instead of 0. Exact edge bounds were added.
* The segment attribute `lifecycle_stage` was flagged as sensitive because it contains "age". Detection is now token/stem based.
* Template headlines were cut mid-word. The generator now picks a candidate that fits the limit.
* Money fields were serialised as floats (`4500.0`) by FastAPI's encoder. They are now decimal strings (`"4500.00"`), with a test.
