# Do evening-specific intervals improve coverage?

The April backtest showed that the pooled 90% interval covered only 80.7% of evening peak observations. This follow-up uses two widths, one for **5 p.m. through 7:59 p.m.** and one for the other hours, in New York local time including weekends.

**Design.** Fit the same point model on January–February 2025. Calibrate all widths on March only and compare both interval methods on May and June. April informed the question and supplies recent pickup counts for May lags. April outcomes are excluded from fitting and calibration.

The pooled half-width is **48.99 pickups** from 14,840 March zone-hours. The two group half-widths are **67.81** for the evening peak (1,860 zone-hours) and **45.79** for other hours (12,980 zone-hours).

| May–June slice | Zone-hours | Coverage pooled → grouped | Mean width pooled → grouped | Interval score pooled → grouped | Above upper bound pooled → grouped |
|---|---:|---:|---:|---:|---:|
| All hours | 29,280 | 88.38% → 88.46% | 91.71 → 91.50 | 162.76 → 160.73 | 5.45% → 5.52% |
| Evening peak | 3,660 | 77.98% → 88.01% | 97.98 → 135.63 | 234.14 → 208.90 | 8.22% → 4.56% |
| Other hours | 25,620 | 89.87% → 88.52% | 90.81 → 85.19 | 152.56 → 153.84 | 5.06% → 5.66% |

![Coverage and average width for the two interval methods](interval_comparison.png)

Width and interval score are measured in pickups. Smaller interval scores are better. The score adds a penalty of 20 times the distance outside the interval when a pickup count falls below or above it. Bounds are clipped below at zero.

The backtest assumes hourly pickup counts are available at the next forecast origin. Zone-hours are correlated, and coverage is empirical. It may shift across seasons, zones, and demand levels. These intervals describe uncertainty around recorded pickups and would need further validation before use in dispatch.

[Download the metrics by holdout month and time group](interval_metrics.csv).
