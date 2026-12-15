# Dispatch replay with two review slots per hour

Every rule fills at most two review slots each hour. Each December hour has 20 eligible zones, so all three rules fill exactly two slots. A slot represents one zone-hour for a dispatcher to review. Equal scores are ordered by ascending zone ID.

A zone-hour is busy when pickups exceed the June 90th percentile for that zone and local clock hour. The two forecast rules rank by their forecast minus that threshold. The probability rule ranks by the fraction of June signed forecast errors that, when added to the current boosted-tree forecast, would put it strictly above the threshold. Each zone has its own error distributions for evening and other hours.

The original model fits January–February observations. June provides busy thresholds and residuals. December 2025 is the holdout. November supplies lag history. The ambiguous repeated hour on November 2 is marked missing in the local-time grid.

## December all hours

2,114 busy zone-hours from 14,880 observations.
A perfect ranking could catch at most 813 within the two-slot limit.

| Ranking rule | Reviews | Caught | False alarms | Missed | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Previous-week forecast | 1,488 | 437 | 1,051 | 1,677 | 29.37% | 20.67% |
| Boosted-tree forecast | 1,488 | 569 | 919 | 1,545 | 38.24% | 26.92% |
| Estimated exceedance probability | 1,488 | 587 | 901 | 1,527 | 39.45% | 27.77% |

## December evening peak

274 busy zone-hours from 1,860 observations.
A perfect ranking could catch at most 111 within the two-slot limit.

| Ranking rule | Reviews | Caught | False alarms | Missed | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Previous-week forecast | 186 | 77 | 109 | 197 | 41.40% | 28.10% |
| Boosted-tree forecast | 186 | 97 | 89 | 177 | 52.15% | 35.40% |
| Estimated exceedance probability | 186 | 95 | 91 | 179 | 51.08% | 34.67% |

The probability is an estimate from historical errors. Each zone's evening estimate uses 90 June errors and may change across seasons. Precision is the share of reviews that were busy. Recall is the share of busy zone-hours caught. The replay assumes on-time observations and measures review outcomes on recorded pickups.

[Metrics by time group and zone](queue_metrics.csv) · [Hourly review queue](review_queue.csv)
