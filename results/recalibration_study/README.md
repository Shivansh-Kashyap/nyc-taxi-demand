# Monthly recalibration on July 2025

**Hypothesis.** Calibrating on June instead of March will bring July evening coverage closer to the 90% target. Average interval width and interval score show the cost of any coverage gain.

The point model, 20-zone selection, and input features come from the original backtest. The model fits January and February data. Both methods fit separate half-widths for the 5 p.m. through 7:59 p.m. peak and other hours. Only the calibration month changes. Both methods score the same July observations using identical point forecasts.

| Calibration | Evening half-width | Evening samples | Other half-width | Other samples |
|---|---:|---:|---:|---:|
| Fixed March | 67.81 | 1,860 | 45.79 | 12,980 |
| Updated June | 71.20 | 1,800 | 48.59 | 12,600 |

| July slice | Zone-hours | Coverage March → June | Mean width March → June | Interval score March → June | Above upper bound March → June |
|---|---:|---:|---:|---:|---:|
| All hours | 14,880 | 89.31% → 90.40% | 90.90 → 96.00 | 155.89 → 155.12 | 4.34% → 3.90% |
| Evening peak | 1,860 | 87.10% → 88.44% | 135.63 → 142.39 | 231.92 → 230.39 | 4.52% → 4.14% |
| Other hours | 13,020 | 89.62% → 90.68% | 84.51 → 89.37 | 145.03 → 144.37 | 4.32% → 3.87% |

The absolute gap from 90% evening coverage changed from 2.90 to 1.56 percentage points. Lower interval scores indicate a better balance of interval width and error outside the bounds. Coverage is empirical for this holdout month.

This retrospective test assumes June outcomes are available before July calibration starts. It also assumes recorded counts are available for the hourly forecast lags. A live implementation would need a data source that supplies observations on that schedule.

[Download the July metrics, including evening results for each zone](july_metrics.csv).
