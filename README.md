# NYC taxi pickup forecasting and dispatch alerts

This project forecasts recorded yellow taxi pickups one hour ahead and tests which zones to flag when a dispatcher can review only **two zones per hour**.

On the December 2025 holdout, ranking zones by their estimated chance of exceeding a busy-hour threshold caught **587 busy zone-hours**, compared with **437** using the previous-week forecast. Each rule used the same **1,488 review slots**. A zone-hour counted as busy when recorded pickups exceeded the June 90th percentile for that zone and clock hour.

[Two-slot dispatch study](results/dispatch_queue_study/README.md) · [Forecast evaluation](results/README.md) · [Late-feed replay](results/dispatch_latency_replay/README.md) · [Simulated vendor outages](results/vendor_outage_study/README.md)

## Forecast benchmark

The original April 2025 backtest measured how well the model predicted pickup counts. The point forecast improved on the previous-week baseline, while the interval covered fewer observed counts during the evening peak than it did overall.

| April 2025 holdout | Result |
|---|---:|
| Evaluated zone-hours | 14,400 |
| Previous-week baseline MAE | 28.37 pickups |
| Boosted-tree model MAE | 20.59 pickups |
| Relative MAE reduction | 27.4% |
| Coverage of the nominal 90% interval | 89.7% overall, 80.7% from 5–8 p.m. |

![Forecast, seasonal baseline, and observed pickups in the first test week](results/forecast_week.png)

## How it works

- **Data.** DuckDB aggregates monthly NYC TLC yellow taxi Parquet files to hourly pickup counts in local New York time. The original backtest uses January–April 2025. The analysis covers the 20 zones with the most recorded pickups in January and February 2025. The skipped March hour and the ambiguous repeated November hour are treated as missing when present.
- **Forecast.** A Poisson-gradient-boosted tree predicts one hour ahead using the hour, weekday, zone, and observations from 1, 2, 24, 48, and 168 hours earlier. The baseline is the same zone and wall-clock hour one week earlier.
- **Evaluation.** Fit on January and February, calibrate a single interval width from March absolute residuals, then evaluate both point forecasts and interval coverage on April. During the backtest, earlier actual observations become available as the forecast origin advances. The model is fitted once.
- **Decision.** A dispatcher could use the forecast to identify zones to review for shift coverage. The low evening coverage suggests validating peak-specific intervals on more months before using the forecast to allocate vehicles.

[Held-out metrics and chart](results/README.md) · [Per-zone metrics](results/test_metrics.csv)

## Data and contributions

**Data source.** This independent project uses the 14 publicly available NYC Taxi and Limousine Commission (TLC) Yellow Taxi Trip Record Parquet files from **January 2025 through February 2026**. TLC provides the source records. The analysis and findings are the project’s own. [TLC trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) · [Yellow Taxi data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf)

**Processing and simulations.** The pipeline filters pickup records by month and zone ID, aggregates them to hourly counts in New York local time, and selects the 20 busiest zones using January–February 2025 data. The reporting audit also groups counts by vendor. The dispatch studies simulate alerts, reporting delays, and vendor outages. The outage tests remove records from copies of the input counts and score the resulting decisions against the original recorded pickups. The repository includes code and derived outputs. The scripts download the original files from TLC.

**Contributions.** Shivansh Kashyap directed the portfolio project and reviewed the project code. After considering the implementation and experimental findings, he selected further studies to investigate, including dispatch alerts, late reporting, and vendor data quality. Codex assisted with implementing the pipeline, running and checking the experiments, and documenting the results.

## Follow-up: uncertainty during the evening peak

The April backtest showed that a single interval width covered only 80.7% of pickups from 5 to 8 p.m. For the follow-up, both methods use the same point forecast and March calibration data. One uses a pooled width and the other uses separate widths for peak and other hours. The comparison uses 29,280 zone-hours from May and June 2025.

Evening coverage improved from **78.0% to 88.0%** on May and June combined. Counts exceeded the evening upper bound **4.6%** of the time with separate widths, down from **8.2%** with the pooled width. The average evening interval widened from **98.0 to 135.6 pickups**. Coverage at other hours slipped from **89.9% to 88.5%** as those intervals narrowed, and the evening result still fell short of the 90% target.

[Interval study and chart](results/interval_study/README.md) · [Metrics for each holdout month](results/interval_study/interval_metrics.csv)

## Monthly recalibration

On 14,880 July 2025 zone-hours, updating the interval widths with June data improved evening coverage from **87.10% to 88.44%** and overall coverage from **89.31% to 90.40%**. Evening intervals widened by **6.76 pickups** on average, and their interval score fell from **231.92 to 230.39**. Both methods used the same point forecasts. July supports testing monthly updates on more holdouts, with evening coverage still below the 90% target. [July recalibration study](results/recalibration_study/README.md)

## Sensitivity to reporting delays

On the same July observations, overall MAE rose from **21.48 pickups** with on-time data to **25.70** with a simulated one-hour delay and **27.46** with a two-hour delay. The two-hour model still beat the previous-week baseline of **36.27 pickups**. Evening MAE rose by **30.2%** after two hours, and evening interval coverage fell from **88.44% to 85.81%** despite wider intervals. Each scenario trains a model using only the hourly counts available under that delay. [Reporting-delay study](results/reporting_delay_study/README.md)

## Stronger baselines and feature comparisons

Across **29,280 August–September 2025 zone-hours**, the original boosted trees had the lowest overall MAE at **19.62 pickups**, compared with **27.71** for the four-week seasonal median and **31.05** for Poisson regression. Removing the 1- and 2-hour lags increased MAE to **24.97**, with a larger increase during the evening peak. Adding a six-hour trailing mean or a holiday flag slightly increased overall MAE. The holiday flag helped on Labor Day, the only federal holiday in the holdout. The project retains the original forecast model. [Baseline and feature study](results/baseline_study/README.md)

## Dispatch alert backtest

On **14,880 October 2025 zone-hours**, the boosted-tree point forecast caught **672 of 1,424** unusually busy hours, compared with **541** for the previous-week forecast. It generated **823 false alarms** versus **941** for the previous-week rule. Both sent about 1,500 items for review. The interval upper-bound rule caught **137 of 188** evening spikes versus **98** for the point-forecast rule, while raising evening false alarms from **80 to 223**. Busy thresholds and alert cutoffs came from June. The simulated review workload measures one item per flagged zone-hour. [Dispatch alert study](results/dispatch_alert_study/README.md)

## Two reviews per hour

The probability ranking uses June forecast errors grouped by zone and time of day. It caught **18** more busy zone-hours overall than ranking by the boosted-tree point forecast. The point forecast caught **97** evening busy zone-hours, compared with **95** for the probability ranking. [Two-slot study and hourly queue](results/dispatch_queue_study/README.md)

## Two reviews per hour with a late feed

On a fresh January 2026 holdout with a mixed delay schedule, the on-time model with a previous-week fallback caught **273 of 682** busy zone-hours. Switching to models fitted for one- and two-hour delays caught **272**, and using the previous week throughout caught **259**. All three policies used **1,488 reviews**. On the 84 hours with a one- or two-hour delay, the simple fallback caught **42** busy zone-hours and the delay-matched policy caught **41**. The interruptions were simulated. [Late-feed study and hourly queue](results/dispatch_latency_replay/README.md)

## Repeat alerts within busy episodes

On the February 2026 holdout, a one-hour cooldown after a review reduced repeat reviews within observed busy episodes from **61 to 17**, with the same **1,344** total reviews. It caught **155 of 372** complete episodes versus **150** with no cooldown. First-hour catches fell from **119 to 105**, and false alarms rose from **1,115 to 1,162**. The two-hour rule caught **142** episodes. The result favors keeping the no-cooldown policy when early detection is the priority. [Episode study and hourly queue](results/dispatch_cooldown_study/README.md)

## Reproduce

Run `python vendor_reporting_audit.py` to screen possible reporting gaps in the existing monthly files. The audit found 937 zero-count zone-hours and 1,397 sharp drops. Its seven vendor flags did not overlap with those sharp drops in the same zone and hour. [Reporting audit and CSVs](results/vendor_reporting_audit/README.md)

After the audit, run `python reporting_quality_replay.py` to test the vendor-aware fallback. It changed the selected zones at 17 January hours. At the same review workload, the existing policy caught 273 busy zone-hours and the vendor-aware policy caught 270. [Reporting-quality replay](results/reporting_quality_replay/README.md)

Run `python vendor_outage_study.py` to test controlled losses of known records from two vendors in February. The detector flagged all 48 injected vendor-hours. On the exposed hours, the guard caught 8 busy zone-hours in each scenario, versus 6 and 5 with the existing policy on the degraded feeds. The guard also left 36 review slots open per scenario. [Controlled outage study](results/vendor_outage_study/README.md)

With Python 3.12 in a virtual environment, run:

```sh
python -m pip install -r requirements.txt
python forecast.py --download
```

The download is approximately 257 MB. To use files you already downloaded, place them and the TLC zone lookup in `data/` and run `python forecast.py`. Pass `--output-dir path` to keep a rerun separate from the checked-in results. See the [NYC Taxi and Limousine Commission source and data dictionary](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).

To reproduce the interval study, run `python interval_study.py --download`. This fetches May and June in addition to any missing January–April data, about 408 MB in total. Use `python interval_study.py --output-dir results/my-interval-run` to rerun with local files and compare your output with the saved report.

To reproduce the July study, run `python recalibration_study.py --download`. Omit `--download` when all seven months are available locally. The command writes aggregate and per-zone results to `results/recalibration_study/`.

Run `python reporting_delay_study.py` with the same local files to reproduce the on-time and delayed-data scenarios in `results/reporting_delay_study/`.

Run `python baseline_study.py --download` to reproduce the baseline and feature study and fetch any missing files through September. It writes its report and metrics to `results/baseline_study/`.

Run `python dispatch_alert_study.py --download` for the October alert backtest. The command writes its report and metrics to `results/dispatch_alert_study/`.

Run `python dispatch_queue_study.py --download` for the December two-slot replay, including the exact zone and rank in each review slot. It writes to `results/dispatch_queue_study/`.

Run `python dispatch_latency_replay.py --download` for the January 2026 mixed-delay replay. It records the information cutoff and ranking source for each review in `results/dispatch_latency_replay/`.

Run `python dispatch_cooldown_study.py --download` for the February 2026 episode replay. It writes episode metrics, per-episode results, and the exact review queue to `results/dispatch_cooldown_study/`.

Run `python -m unittest discover -s tests` from the repository root for regression checks. The checks use synthetic inputs and require no taxi data download.

The observations measure completed, recorded pickups. They do not capture unmet demand. The loader rejects skipped months in its requested sequence, and a zone-hour with zero rows in a loaded monthly file is treated as zero recorded pickups. Partial reporting within a file could produce the same result. The original backtest assumes that pickup counts become available immediately after each hour. The studies use holdouts from April 2025 to February 2026 and focus on high-volume zones. The interval's nominal coverage is a calibration target and may change over time or by zone.

