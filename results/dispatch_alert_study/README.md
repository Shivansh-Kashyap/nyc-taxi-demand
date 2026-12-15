# Dispatch alert backtest

A zone-hour counts as unusually busy if recorded yellow taxi pickups exceed the 90th percentile for that same zone and clock hour in June 2025. Each threshold uses 30 June observations and pools weekdays and weekends. A flagged zone-hour represents one item for human review.

The forecast uses the original January–February boosted-tree model. For each rule, subtract the busy threshold from the previous-week forecast, the boosted-tree point forecast, or the upper end of the boosted-tree 90% prediction interval. The interval uses separate June widths for evening and other hours. Larger scores signal greater concern.

Each rule has its own cutoff set to flag at most 10% of June zone-hours. The cutoffs stay fixed in October, so realized October alert volumes can differ. This is a calibration budget, without a hard cap on October alerts.

| Alert rule | Score cutoff (pickups) | June alert rate |
|---|---:|---:|
| Previous-week forecast | -1.00 | 9.66% |
| Boosted-tree forecast | -3.29 | 10.00% |
| Boosted-tree upper bound | 46.49 | 10.00% |

## October all hours

1,424 observed busy zone-hours out of 14,880.

| Alert rule | Alerts | Caught | False alarms | Missed | Precision | Recall | Alert rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous-week forecast | 1,482 | 541 | 941 | 883 | 36.50% | 37.99% | 9.96% |
| Boosted-tree forecast | 1,495 | 672 | 823 | 752 | 44.95% | 47.19% | 10.05% |
| Boosted-tree upper bound | 1,549 | 684 | 865 | 740 | 44.16% | 48.03% | 10.41% |

## October evening peak

188 observed busy zone-hours out of 1,860.

| Alert rule | Alerts | Caught | False alarms | Missed | Precision | Recall | Alert rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous-week forecast | 182 | 81 | 101 | 107 | 44.51% | 43.09% | 9.78% |
| Boosted-tree forecast | 178 | 98 | 80 | 90 | 55.06% | 52.13% | 9.57% |
| Boosted-tree upper bound | 360 | 137 | 223 | 51 | 38.06% | 72.87% | 19.35% |

Precision is the share of alerts that corresponded to a busy zone-hour. Recall is the share of busy zone-hours caught. A false alarm flagged a zone-hour at or below its busy threshold.

This retrospective test uses recorded pickups in the 20 original high-volume zones and assumes hourly counts arrive on time. The thresholds are relative to historical pickup volume. Dispatch capacity, unserved rides, and the effect of taking action were outside the test.

[Download alert metrics by time group and zone](alert_metrics.csv).
