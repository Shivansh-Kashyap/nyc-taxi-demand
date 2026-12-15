# Dispatch replay with a late pickup feed

January 2026 is the holdout. The original 20 zones and models use January–February 2025 training data. June 2025 supplies the busy thresholds and the signed forecast errors for each delay model. An hour is busy when its recorded pickups exceed its zone and clock hour's June threshold.

The replay simulates a common feed delay across all zones. At 8 a.m. the feed is one hour late. On weekends the morning delay grows to two hours at 9 a.m. On weekdays the evening delay is one hour at 5 p.m. and two hours at 6 p.m. On Tuesdays and Fridays it grows to three hours at 7 p.m. The feed catches up at the next unscheduled hour. The schedule is hypothetical and does not depend on pickup volumes.

Each policy fills two slots per hour. The weekly policy always ranks by last week's forecast minus the busy threshold. The simple fallback uses the on-time probability model when the feed is current and last week's forecast when it is late. The matched policy uses a model whose two short-term lags reflect the latest available counts, with residuals estimated for that delay. It also uses last week's forecast when the feed is three hours late.

| January slice | Policy | Reviews | Busy caught | False alarms | Missed | Precision | Recall |
|---|---|---:|---:|---:|---:|---:|---:|
| All hours | Previous week throughout | 1,488 | 259 | 1,229 | 423 | 17.41% | 37.98% |
| All hours | Previous week whenever late | 1,488 | 273 | 1,215 | 409 | 18.35% | 40.03% |
| All hours | Model matched to feed delay | 1,488 | 272 | 1,216 | 410 | 18.28% | 39.88% |
| On time | Previous week throughout | 1,302 | 211 | 1,091 | 374 | 16.21% | 36.07% |
| On time | Previous week whenever late | 1,302 | 225 | 1,077 | 360 | 17.28% | 38.46% |
| On time | Model matched to feed delay | 1,302 | 225 | 1,077 | 360 | 17.28% | 38.46% |
| Late, supported delay | Previous week throughout | 168 | 42 | 126 | 39 | 25.00% | 51.85% |
| Late, supported delay | Previous week whenever late | 168 | 42 | 126 | 39 | 25.00% | 51.85% |
| Late, supported delay | Model matched to feed delay | 168 | 41 | 127 | 40 | 24.40% | 50.62% |
| 1 hour late | Previous week throughout | 106 | 29 | 77 | 28 | 27.36% | 50.88% |
| 1 hour late | Previous week whenever late | 106 | 29 | 77 | 28 | 27.36% | 50.88% |
| 1 hour late | Model matched to feed delay | 106 | 29 | 77 | 28 | 27.36% | 50.88% |
| 2 hours late | Previous week throughout | 62 | 13 | 49 | 11 | 20.97% | 54.17% |
| 2 hours late | Previous week whenever late | 62 | 13 | 49 | 11 | 20.97% | 54.17% |
| 2 hours late | Model matched to feed delay | 62 | 12 | 50 | 12 | 19.35% | 50.00% |
| 3 hours late | Previous week throughout | 18 | 6 | 12 | 10 | 33.33% | 37.50% |
| 3 hours late | Previous week whenever late | 18 | 6 | 12 | 10 | 33.33% | 37.50% |
| 3 hours late | Model matched to feed delay | 18 | 6 | 12 | 10 | 33.33% | 37.50% |
| Evening peak, late | Previous week throughout | 106 | 28 | 78 | 26 | 26.42% | 51.85% |
| Evening peak, late | Previous week whenever late | 106 | 28 | 78 | 26 | 26.42% | 51.85% |
| Evening peak, late | Model matched to feed delay | 106 | 28 | 78 | 26 | 26.42% | 51.85% |

The results measure reviews of recorded pickups. The public trip records do not provide actual report arrival times. The scenario tests a particular interruption schedule in one holdout month.

[Metrics by delay, time group, and zone](replay_metrics.csv) · [Hourly review queue and ranking source](review_queue.csv)
