"""Measure forecasting performance when hourly pickup counts arrive late."""

import argparse
import csv
from pathlib import Path

import numpy as np

from forecast import ROOT, calibration_radius, download, fit_model, load_counts, make_examples
from interval_study import COVERAGE, evening_peak, interval_metrics
from recalibration_study import MONTHS


DELAYS = (0, 1, 2)


def score_delay(hours, counts, zones, delay):
    times, zone_index, features, actual, baseline = make_examples(
        hours, counts, reporting_delay_hours=delay
    )
    month = times.astype("datetime64[M]").astype(int) % 12 + 1
    train = month <= 2
    calibration = month == 6
    test = month == 7
    model = fit_model(features[train], actual[train])

    errors = np.abs(actual[calibration] - model.predict(features[calibration]))
    calibration_peak = evening_peak(times[calibration])
    evening_width = calibration_radius(errors[calibration_peak], COVERAGE)
    other_width = calibration_radius(errors[~calibration_peak], COVERAGE)

    peak = evening_peak(times[test])
    radii = np.where(peak, evening_width, other_width)
    truth = actual[test]
    prediction = model.predict(features[test])
    reference = baseline[test]
    test_zones = zone_index[test]
    groups = {
        "All hours": np.ones(len(truth), dtype=bool),
        "Evening peak": peak,
        "Other hours": ~peak,
    }
    groups.update({f"Zone {zone}": test_zones == i for i, zone in enumerate(zones)})
    rows = []
    for group, mask in groups.items():
        rows.append({
            "slice": group,
            "delay_hours": delay,
            "zone_hours": int(mask.sum()),
            "model_mae": float(np.mean(np.abs(truth[mask] - prediction[mask]))),
            "seasonal_mae": float(np.mean(np.abs(truth[mask] - reference[mask]))),
            **interval_metrics(truth[mask], prediction[mask], radii[mask]),
        })
    return rows


def write_results(output_dir, rows):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "delay_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Forecasting with delayed pickup counts",
        "",
        "**Question.** How much point-forecast accuracy do we lose when hourly counts arrive one "
        "or two hours after the hour ends? A 5 p.m. forecast targets the 5–6 p.m. pickup count. "
        "The most recent available bucket is 4–5 p.m. with no delay, 3–4 p.m. with a one-hour "
        "delay, and 2–3 p.m. with a two-hour delay.",
        "",
        "Each model uses its two latest available hourly counts and the same 24-, 48-, and 168-hour "
        "lags, calendar features, and zone indicators. Models use the same algorithm and fit January "
        "and February data. Each gets its own June calibration widths for evening and other hours. "
        "All three score the same July observations. The seasonal baseline is always the same hour "
        "in the same zone one week earlier.",
        "",
        "| July slice | Delay | Zone-hours | Seasonal MAE | Model MAE | MAE increase vs. on-time | "
        "90% interval coverage | Mean interval width |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    on_time = {row["slice"]: row["model_mae"] for row in rows if row["delay_hours"] == 0}
    for group in ("All hours", "Evening peak", "Other hours"):
        for row in (entry for entry in rows if entry["slice"] == group):
            change = 100 * (row["model_mae"] / on_time[group] - 1)
            lines.append(
                f"| {group} | {row['delay_hours']} h | {row['zone_hours']:,} | {row['seasonal_mae']:.2f} | "
                f"{row['model_mae']:.2f} | {change:+.1f}% | {row['coverage_pct']:.2f}% | "
                f"{row['mean_width']:.2f} |"
            )
    lines.extend([
        "",
        "MAE and interval width are measured in pickups. The delay is simulated and constant. "
        "The study measures how performance changes when the freshest observations are older "
        "and the model is trained for that delay. It does not measure the effect of intermittent "
        "outages or sending stale inputs to an on-time model.",
        "",
        "July was also used in the recalibration study. This is a paired sensitivity analysis on "
        "that period. The results describe recorded pickup counts in 20 high-volume zones.",
        "",
        "[Download the metrics, including results by zone](delay_metrics.csv).",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(data_dir, output_dir):
    hours, counts, zones = load_counts(data_dir, MONTHS)
    rows = []
    for delay in DELAYS:
        rows.extend(score_delay(hours, counts, zones, delay))
    write_results(output_dir, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "reporting_delay_study")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files for January–July.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    run(args.data_dir, args.output_dir)
