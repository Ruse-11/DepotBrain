# Check of "Static Timetable vs Real-Time Dispatch" report (14 December 2026)

The report is Suresh's (`static_timetable_analysis_report.md`, in Downloads).

## Sources

| Claim | Finding |
|---|---|
| 29.7 lakh trips lost in 2022-23 for want of drivers | Supported (DT Next, Sep 2023) |
| About 500 services a day dropped in Aug 2023 | Page says 500 a day on average, with no month. August dates the driver count |
| 3,233 buses, 633 routes, 31 depots | Supported (Citizen Matters, 2023) |
| Ridership 2.87 to 3.33 million a day | Supported; the 2025 figure runs only to April |
| Timetable unchanged for 10 to 15 years | It is in Citizen Matters, quoting staff at Besant Nagar. Not in Down To Earth. Do not present as MTC-wide |
| Planning is sequential and may miss the best solution; scheduling is NP-hard | Supported (arXiv 2310.13425) |
| That paper says disturbances and recovery need more research | **Not found.** Its future work is integration, robustness, regularity and fairness |
| Headways set from policy and load limits, "constraints rather than decision algorithms" | Supported (MIT lecture 12) |
| Three or four sign-ups a year; "the average day does not really exist" | Not checked: the National Academies page refused access |
| Equal headways are unstable | Supported (Gershenson and Pineda, 2009) |
| Static and dynamic scheduling (TRID 1394344) | Not checked |

## Simulator results

`python -m simulator.efficiency`, 12 days per case. Average wait in minutes. "Fixed" is
made in advance, "re-planned" is the same method run that morning, "live" is DepotBrain.

| Case | Fixed | Re-planned | Live |
|---|---|---|---|
| Ordinary day | 8.4 | 8.4 | 8.5 |
| Corridors and hours vary 25% | 8.9 | 8.9 | 8.6 |
| Vary 50% | 16.5 | 16.5 | 10.7 |
| Demand drifted 1 year | 8.3 | 8.2 | 8.3 |
| Drifted 3 years | 8.5 | 8.2 | 8.1 |
| Drifted 5 years | 8.9 | 8.2 | 8.0 |
| Run times vary (bunching) | 10.5 | 10.5 | 10.5 |
| Run times vary a lot | 11.8 | 11.8 | 11.1 |
| 5% of trips lost, no crew | 9.4 | 8.9 | 8.9 |
| 10% lost | 10.3 | 9.4 | 9.7 |
| 20% lost | 12.9 | 10.7 | 11.4 |
| 8 breakdowns, 50 buses | 8.7 | 8.7 | 8.6 |
| 8 breakdowns, 40 buses | 9.9 | 9.9 | 10.1 |

- Live dispatch clearly wins only when days are very uneven (and in the crowd cases of
  `simulator.stress`). How uneven real days are is unknown; it is the number to measure.
- For missing crew and an ageing timetable, re-planning gets most or all of the gain.
- Against the report's section 5: breakdowns showed no gain, and day-to-day variation,
  rated weak there, is the strongest case if it is large.
- Live dispatch is often worse on the worst-served route (95th percentile) and, on an
  ordinary day, leaves more people behind (270 v 209).

## Limits

Demand, variation, drift, delays and breakdowns are invented. The fixed baseline uses a
square-root frequency rule with maximum waits, not load standards. Breakdowns take a bus
out after its current run. Trips differ by a few between methods, and by more in the
breakdown case with 40 buses. A forecast-against-reactive comparison was not fair, because
the reactive version runs fewer trips.
