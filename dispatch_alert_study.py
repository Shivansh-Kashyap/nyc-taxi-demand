"""Backtest one-hour-ahead alerts for unusually busy taxi zone-hours."""

import argparse
import csv
from pathlib import Path

import numpy as np

from baseline_study import MONTHS as SEPTEMBER_MONTHS
from forecast import ROOT, calibration_radius, download, fit_model, load_counts, make_examples
from interval_study import COVERAGE, evening_peak


MONTHS = (*SEPTEMBER_MONTHS, "10")
BUSY_QUANTILE = .90
REVIEW_BUDGET = .10
WEEKLY = "Previous-week forecast"
POINT = "Boosted-tree forecast"
UPPER = "Boosted-tree upper bound"


def busy_thresholds(hours, counts):
    june = (hours >= np.datetime64("2025-06-01")) & (hours < np.datetime64("2025-07-01"))
    june_hours = hours[june].astype(int) % 24
    june_counts = counts[june]
    return np.stack([
        np.quantile(june_counts[june_hours == hour], BUSY_QUANTILE, axis=0, method="higher")
        for hour in range(24)
    ])


def alert_scores(weekly, predicted, thresholds, peak, peak_radius, other_radius):
    upper_bound = predicted + np.where(peak, peak_radius, other_radius)
    return {
        WEEKLY: weekly - thresholds,
        POINT: predicted - thresholds,
        UPPER: upper_bound - thresholds,
    }


def budget_cutoff(scores):
    # A strict comparison with this cutoff can use fewer slots if scores tie.
    allowed = int(len(scores) * REVIEW_BUDGET)
    index = len(scores) - allowed - 1
    return float(np.partition(scores, index)[index])


def evaluate_alerts(events, alerts):
    caught = int(np.count_nonzero(events & alerts))
    false_alarms = int(np.count_nonzero(~events & alerts))
    busy_hours = int(events.sum())
    alerts_sent = caught + false_alarms
    return {
        "zone_hours": len(events),
        "busy_zone_hours": busy_hours,
        "alerts": alerts_sent,
        "caught": caught,
        "false_alarms": false_alarms,
        "missed": busy_hours - caught,
        "alert_rate_pct": 100 * alerts_sent / len(events) if len(events) else None,
        "precision_pct": 100 * caught / alerts_sent if alerts_sent else None,
        "recall_pct": 100 * caught / busy_hours if busy_hours else None,
    }


def score_october(times, zone_index, zones, events, scores, cutoffs):
    peak = evening_peak(times)
    groups = {
        "All hours": np.ones(len(events), dtype=bool),
        "Evening peak": peak,
        "Other hours": ~peak,
    }
    groups.update({f"Zone {zone}": zone_index == index for index, zone in enumerate(zones)})
    rows = []
    for group, mask in groups.items():
        for method, score in scores.items():
            rows.append({
                "slice": group,
                "method": method,
                **evaluate_alerts(events[mask], score[mask] > cutoffs[method]),
            })
    return rows


def write_results(output_dir, rows, cutoffs, calibration_alert_rates):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "alert_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Dispatch alert backtest",
        "",
        "A zone-hour counts as unusually busy if recorded yellow taxi pickups exceed the "
        "90th percentile for that same zone and clock hour in June 2025. Each threshold uses "
        "30 June observations and pools weekdays and weekends. A flagged zone-hour represents "
        "one item for human review.",
        "",
        "The forecast uses the original January–February boosted-tree model. For each rule, "
        "subtract the busy threshold from the previous-week forecast, the boosted-tree point "
        "forecast, or the upper end of the boosted-tree 90% prediction interval. The interval uses "
        "separate June widths for evening and other hours. Larger scores signal greater concern.",
        "",
        "Each rule has its own cutoff set to flag at most 10% of June zone-hours. The cutoffs stay "
        "fixed in October, so realized October alert volumes can differ. This is a calibration "
        "budget, without a hard cap on October alerts.",
        "",
        "| Alert rule | Score cutoff (pickups) | June alert rate |",
        "|---|---:|---:|",
    ]
    for method, cutoff in cutoffs.items():
        lines.append(f"| {method} | {cutoff:.2f} | {calibration_alert_rates[method]:.2f}% |")

    for group in ("All hours", "Evening peak"):
        comparison = [row for row in rows if row["slice"] == group]
        sample = comparison[0]
        lines.extend([
            "",
            f"## October {group.lower()}",
            "",
            f"{sample['busy_zone_hours']:,} observed busy zone-hours out of {sample['zone_hours']:,}.",
            "",
            "| Alert rule | Alerts | Caught | False alarms | Missed | Precision | Recall | Alert rate |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for row in comparison:
            precision = f"{row['precision_pct']:.2f}%" if row["precision_pct"] is not None else "—"
            recall = f"{row['recall_pct']:.2f}%" if row["recall_pct"] is not None else "—"
            alert_rate = f"{row['alert_rate_pct']:.2f}%" if row["alert_rate_pct"] is not None else "—"
            lines.append(
                f"| {row['method']} | {row['alerts']:,} | {row['caught']:,} | {row['false_alarms']:,} | "
                f"{row['missed']:,} | {precision} | {recall} | {alert_rate} |"
            )
    lines.extend([
        "",
        "Precision is the share of alerts that corresponded to a busy zone-hour. Recall is the "
        "share of busy zone-hours caught. A false alarm flagged a zone-hour at or below its busy threshold.",
        "",
        "This retrospective test uses recorded pickups in the 20 original high-volume zones and "
        "assumes hourly counts arrive on time. The thresholds are relative to historical pickup "
        "volume. Dispatch capacity, unserved rides, and the effect of taking action were outside the test.",
        "",
        "[Download alert metrics by time group and zone](alert_metrics.csv).",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(data_dir, output_dir):
    hours, counts, zones = load_counts(data_dir, MONTHS)
    threshold_by_hour = busy_thresholds(hours, counts)
    times, zone_index, features, actual, weekly = make_examples(hours, counts)
    month = times.astype("datetime64[M]").astype(int) % 12 + 1
    clock_hour = times.astype(int) % 24
    thresholds = threshold_by_hour[clock_hour, zone_index]
    train = month <= 2
    june = month == 6
    october = month == 10
    model = fit_model(features[train], actual[train])

    predicted_june = model.predict(features[june])
    june_peak = evening_peak(times[june])
    errors = np.abs(actual[june] - predicted_june)
    peak_radius = calibration_radius(errors[june_peak], COVERAGE)
    other_radius = calibration_radius(errors[~june_peak], COVERAGE)
    june_scores = alert_scores(weekly[june], predicted_june, thresholds[june],
                               june_peak, peak_radius, other_radius)
    cutoffs = {method: budget_cutoff(score) for method, score in june_scores.items()}
    calibration_alert_rates = {
        method: 100 * np.mean(score > cutoffs[method]) for method, score in june_scores.items()
    }

    predicted_october = model.predict(features[october])
    october_peak = evening_peak(times[october])
    october_scores = alert_scores(weekly[october], predicted_october, thresholds[october],
                                  october_peak, peak_radius, other_radius)
    events = actual[october] > thresholds[october]
    rows = score_october(times[october], zone_index[october], zones, events, october_scores, cutoffs)
    write_results(output_dir, rows, cutoffs, calibration_alert_rates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "dispatch_alert_study")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files for January–October.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    run(args.data_dir, args.output_dir)
