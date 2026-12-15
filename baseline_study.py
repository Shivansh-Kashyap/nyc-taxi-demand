"""Compare simple pickup forecasts and feature changes on August–September 2025."""

import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from forecast import ROOT, download, fit_model, load_counts, make_examples
from interval_study import evening_peak
from recalibration_study import MONTHS as JULY_MONTHS


MONTHS = (*JULY_MONTHS, "08", "09")
FEDERAL_HOLIDAYS = np.array(["2025-01-01", "2025-01-20", "2025-02-17", "2025-09-01"], dtype="datetime64[D]")
WEEKLY = "Same hour last week"
TREES = "Original boosted trees"
HOLIDAY = "Trees + holiday flag"


def same_hour_median(counts, hour_index, zone_index):
    offsets = 168 * np.arange(1, 5)
    if np.any(hour_index < offsets[-1]):
        raise ValueError("The seasonal median requires four weeks of prior observations.")
    return np.median(counts[hour_index[:, None] - offsets, zone_index[:, None]], axis=1)


def trailing_mean(counts, hour_index, zone_index):
    offsets = np.arange(1, 7)
    if np.any(hour_index < offsets[-1]):
        raise ValueError("The trailing mean requires six hours of prior observations.")
    return np.mean(counts[hour_index[:, None] - offsets, zone_index[:, None]], axis=1)


def forecast_methods(hours, counts):
    times, zone_index, features, actual, weekly = make_examples(hours, counts)
    month = times.astype("datetime64[M]").astype(int) % 12 + 1
    train = month <= 2
    test = month >= 8
    hour_index = (times - hours[0]).astype(int)
    truth = actual[test]
    forecasts = {
        "Last hour": features[test, 2],
        "Same hour yesterday": features[test, 4],
        WEEKLY: weekly[test],
        "Four-week seasonal median": same_hour_median(counts, hour_index[test], zone_index[test]),
    }

    # Use categorical time-of-day and weekday effects in the linear count model.
    model_rows = train | test
    model_features = features[model_rows]
    hour_of_day = np.eye(24)[model_features[:, 0].astype(int)]
    weekday = np.eye(7)[model_features[:, 1].astype(int)]
    linear_features = np.column_stack((hour_of_day, weekday, model_features[:, 2:]))
    linear_train = train[model_rows]
    poisson = make_pipeline(StandardScaler(), PoissonRegressor(alpha=.01, max_iter=1000))
    poisson.fit(linear_features[linear_train], actual[train])
    forecasts["Poisson regression"] = poisson.predict(linear_features[test[model_rows]])

    mean_six = trailing_mean(counts, hour_index, zone_index)
    holiday = np.isin(times.astype("datetime64[D]"), FEDERAL_HOLIDAYS)
    variants = {
        TREES: features,
        "Trees without 1–2 h lags": np.delete(features, [2, 3], axis=1),
        "Trees without 168 h lag": np.delete(features, 6, axis=1),
        "Trees + 6 h trailing mean": np.column_stack((features, mean_six)),
        HOLIDAY: np.column_stack((features, holiday)),
    }
    for method, inputs in variants.items():
        forecasts[method] = fit_model(inputs[train], actual[train]).predict(inputs[test])
    return times[test], zone_index[test], truth, forecasts


def score_forecasts(times, zone_index, zones, truth, forecasts):
    september = times >= np.datetime64("2025-09-01")
    days = times.astype("datetime64[D]")
    peak = evening_peak(times)
    groups = {
        "All hours": np.ones(len(truth), dtype=bool),
        "August": ~september,
        "September": september,
        "Evening peak": peak,
        "August evening peak": ~september & peak,
        "September evening peak": september & peak,
        "Labor Day": days == np.datetime64("2025-09-01"),
    }
    groups.update({f"Zone {zone}": zone_index == i for i, zone in enumerate(zones)})
    rows = []
    for group, mask in groups.items():
        original_mae = np.abs(truth[mask] - forecasts[TREES][mask]).mean()
        for method, predicted in forecasts.items():
            error = predicted[mask] - truth[mask]
            mae = float(np.abs(error).mean())
            rows.append({
                "slice": group,
                "method": method,
                "zone_hours": int(mask.sum()),
                "mae_pickups": mae,
                "delta_vs_original_mae": float(mae - original_mae),
                "mean_bias_pickups": float(error.mean()),
            })
    return rows


def write_results(output_dir, rows):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "model_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    metrics = {(row["slice"], row["method"]): row["mae_pickups"] for row in rows}
    methods = [row["method"] for row in rows if row["slice"] == "All hours"]
    methods.sort(key=lambda method: metrics["All hours", method])
    groups = ("All hours", "August", "September", "Evening peak")
    lines = [
        "# Stronger baselines and feature comparisons",
        "",
        "The learned models fit the same January–February 2025 observations and score the same "
        "August–September holdouts. Each boosted-tree variant changes one input or feature group "
        "from the original. The four-week median uses the same zone and hour in each of the previous "
        "four weeks. The six-hour mean uses the last six completed hours. The study assumes on-time "
        "counts and keeps the original 20 high-volume zones.",
        "",
        "| Method | Aug–Sep MAE | August MAE | September MAE | Evening MAE | Δ vs. original overall |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for method in methods:
        scores = [metrics[group, method] for group in groups]
        cells = " | ".join(f"{value:.2f}" for value in scores)
        delta = scores[0] - metrics["All hours", TREES]
        lines.append(f"| {method} | {cells} | {delta:+.2f} |")
    lines.extend([
        "",
        "Mean absolute error (MAE) is measured in pickups per zone-hour. Lower is better. "
        "The CSV also reports signed bias, where positive values mean overprediction.",
        "",
        f"**Holiday check.** Labor Day MAE was {metrics['Labor Day', TREES]:.2f} for the original trees "
        f"and {metrics['Labor Day', HOLIDAY]:.2f} with the holiday flag. The training rows contain two "
        "federal holidays after the one-week lag warm-up. Labor Day is the only federal holiday in "
        "the two holdout months, so the comparison gives limited evidence about future holidays. "
        "[2025 federal holiday calendar](https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/?year=2025)",
        "",
        "[Download the metrics by month, hour group, and zone](model_metrics.csv).",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(data_dir, output_dir):
    hours, counts, zones = load_counts(data_dir, MONTHS)
    times, zone_index, truth, forecasts = forecast_methods(hours, counts)
    write_results(output_dir, score_forecasts(times, zone_index, zones, truth, forecasts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "baseline_study")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files for January–September.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    run(args.data_dir, args.output_dir)
