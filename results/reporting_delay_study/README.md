# Forecasting with delayed pickup counts

**Question.** How much point-forecast accuracy do we lose when hourly counts arrive one or two hours after the hour ends? A 5 p.m. forecast targets the 5–6 p.m. pickup count. The most recent available bucket is 4–5 p.m. with no delay, 3–4 p.m. with a one-hour delay, and 2–3 p.m. with a two-hour delay.

Each model uses its two latest available hourly counts and the same 24-, 48-, and 168-hour lags, calendar features, and zone indicators. Models use the same algorithm and fit January and February data. Each gets its own June calibration widths for evening and other hours. All three score the same July observations. The seasonal baseline is always the same hour in the same zone one week earlier.

| July slice | Delay | Zone-hours | Seasonal MAE | Model MAE | MAE increase vs. on-time | 90% interval coverage | Mean interval width |
|---|---:|---:|---:|---:|---:|---:|---:|
| All hours | 0 h | 14,880 | 36.27 | 21.48 | +0.0% | 90.40% | 96.00 |
| All hours | 1 h | 14,880 | 36.27 | 25.70 | +19.7% | 89.46% | 108.99 |
| All hours | 2 h | 14,880 | 36.27 | 27.46 | +27.9% | 89.31% | 114.16 |
| Evening peak | 0 h | 1,860 | 59.64 | 35.07 | +0.0% | 88.44% | 142.39 |
| Evening peak | 1 h | 1,860 | 59.64 | 43.25 | +23.3% | 86.29% | 161.88 |
| Evening peak | 2 h | 1,860 | 59.64 | 45.67 | +30.2% | 85.81% | 167.62 |
| Other hours | 0 h | 13,020 | 32.93 | 19.53 | +0.0% | 90.68% | 89.37 |
| Other hours | 1 h | 13,020 | 32.93 | 23.20 | +18.8% | 89.92% | 101.43 |
| Other hours | 2 h | 13,020 | 32.93 | 24.86 | +27.3% | 89.81% | 106.52 |

MAE and interval width are measured in pickups. The delay is simulated and constant. The study measures how performance changes when the freshest observations are older and the model is trained for that delay. It does not measure the effect of intermittent outages or sending stale inputs to an on-time model.

July was also used in the recalibration study. This is a paired sensitivity analysis on that period. The results describe recorded pickup counts in 20 high-volume zones.

[Download the metrics, including results by zone](delay_metrics.csv).
