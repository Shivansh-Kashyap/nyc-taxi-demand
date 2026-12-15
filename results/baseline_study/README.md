# Stronger baselines and feature comparisons

The learned models fit the same January–February 2025 observations and score the same August–September holdouts. Each boosted-tree variant changes one input or feature group from the original. The four-week median uses the same zone and hour in each of the previous four weeks. The six-hour mean uses the last six completed hours. The study assumes on-time counts and keeps the original 20 high-volume zones.

| Method | Aug–Sep MAE | August MAE | September MAE | Evening MAE | Δ vs. original overall |
|---|---:|---:|---:|---:|---:|
| Original boosted trees | 19.62 | 18.18 | 21.10 | 30.26 | +0.00 |
| Trees + 6 h trailing mean | 19.71 | 18.41 | 21.05 | 30.50 | +0.10 |
| Trees + holiday flag | 19.73 | 18.48 | 21.03 | 30.80 | +0.12 |
| Trees without 168 h lag | 19.89 | 19.04 | 20.77 | 30.70 | +0.27 |
| Trees without 1–2 h lags | 24.97 | 23.10 | 26.90 | 40.41 | +5.36 |
| Four-week seasonal median | 27.71 | 21.22 | 34.41 | 45.47 | +8.09 |
| Same hour last week | 27.80 | 22.49 | 33.30 | 44.53 | +8.19 |
| Poisson regression | 31.05 | 27.97 | 34.24 | 40.11 | +11.44 |
| Last hour | 33.50 | 30.16 | 36.96 | 37.70 | +13.89 |
| Same hour yesterday | 38.48 | 33.72 | 43.41 | 56.40 | +18.87 |

Mean absolute error (MAE) is measured in pickups per zone-hour. Lower is better. The CSV also reports signed bias, where positive values mean overprediction.

**Holiday check.** Labor Day MAE was 22.07 for the original trees and 19.78 with the holiday flag. The training rows contain two federal holidays after the one-week lag warm-up. Labor Day is the only federal holiday in the two holdout months, so the comparison gives limited evidence about future holidays. [2025 federal holiday calendar](https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/?year=2025)

[Download the metrics by month, hour group, and zone](model_metrics.csv).
