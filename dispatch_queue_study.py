"""Compare ranking rules with two dispatch review slots per hour."""

import argparse
import csv
from pathlib import Path

import numpy as np

from dispatch_alert_study import MONTHS as OCTOBER_MONTHS, POINT, WEEKLY, busy_thresholds, evaluate_alerts
from forecast import ROOT, download, fit_model, load_counts, make_examples
from interval_study import evening_peak


MONTHS = (*OCTOBER_MONTHS, "11", "12")
REVIEW_SLOTS = 2
PROBABILITY = "Estimated exceedance probability"


def exceedance_probability(gaps, zone_ids, peak, residuals, calibration_zones, calibration_peak):
    probabilities = np.empty(len(gaps))
    for zone in np.unique(zone_ids):
        for is_peak in (False, True):
            calibration = (calibration_zones == zone) & (calibration_peak == is_peak)
            pool = np.sort(residuals[calibration])
            if not len(pool):
                raise ValueError(f"Zone {zone} needs both evening and non-evening calibration residuals.")
            mask = (zone_ids == zone) & (peak == is_peak)
            # Count actuals strictly above the busy threshold: residual > threshold - prediction.
            probabilities[mask] = 1 - np.searchsorted(pool, gaps[mask], side="right") / len(pool)
    return probabilities


def queue_positions(times, zone_ids, scores, limit=REVIEW_SLOTS, *, cooldown_hours=0):
    scorable = np.flatnonzero(np.isfinite(scores))
    order = scorable[np.lexsort((zone_ids[scorable], -scores[scorable], times[scorable]))]
    boundaries = np.flatnonzero(np.diff(times[order])) + 1
    positions = np.zeros(len(times), dtype=int)
    eligible_again = {}
    for hour in np.split(order, boundaries):
        if not len(hour):
            continue
        if cooldown_hours:
            clock = times[hour[0]]
            hour = [index for index in hour if eligible_again.get(zone_ids[index], clock) <= clock]
        selected = hour[:limit]
        positions[selected] = np.arange(1, len(selected) + 1)
        if cooldown_hours:
            next_eligible = clock + np.timedelta64(cooldown_hours + 1, "h")
            eligible_again.update((zone_ids[index], next_eligible) for index in selected)
    return positions


def score_queues(times, zone_ids, events, queues, *, extra_groups=None):
    peak = evening_peak(times)
    groups = {
        "All hours": np.ones(len(events), dtype=bool),
        "Evening peak": peak,
        "Other hours": ~peak,
    }
    if extra_groups is not None:
        groups.update(extra_groups)
    groups.update({f"Zone {zone}": zone_ids == zone for zone in np.unique(zone_ids)})
    rows = []
    for group, mask in groups.items():
        for method, positions in queues.items():
            rows.append({
                "slice": group,
                "method": method,
                **evaluate_alerts(events[mask], positions[mask] > 0),
            })
    return rows


def write_results(output_dir, rows, times, zone_ids, actual, thresholds, scores, queues):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "queue_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    with (output_dir / "review_queue.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["pickup_hour_nyc", "method", "queue_position", "zone_id",
                         "rank_score", "busy_threshold", "actual_pickups", "busy"])
        for method, positions in queues.items():
            selected = np.flatnonzero(positions)
            order = selected[np.lexsort((positions[selected], times[selected]))]
            for index in order:
                writer.writerow([
                    str(times[index]), method, positions[index], zone_ids[index], scores[method][index],
                    int(thresholds[index]), int(actual[index]), int(actual[index] > thresholds[index]),
                ])

    lines = [
        "# Dispatch replay with two review slots per hour",
        "",
        "Every rule fills at most two review slots each hour. Each December hour has 20 eligible "
        "zones, so all three rules fill exactly two slots. A slot represents one zone-hour for a "
        "dispatcher to review. Equal scores are ordered by ascending zone ID.",
        "",
        "A zone-hour is busy when pickups exceed the June 90th percentile for that zone and "
        "local clock hour. The two forecast rules rank by their forecast minus that threshold. "
        "The probability rule ranks by the fraction of June signed forecast errors that, when "
        "added to the current boosted-tree forecast, would put it strictly above the threshold. "
        "Each zone has its own error distributions for evening and other hours.",
        "",
        "The original model fits January–February observations. June provides busy thresholds and "
        "residuals. December 2025 is the holdout. November supplies lag history. The ambiguous "
        "repeated hour on November 2 is marked missing in the local-time grid.",
    ]
    busy = actual > thresholds
    slices = {"All hours": np.ones(len(times), dtype=bool), "Evening peak": evening_peak(times)}
    for group, mask in slices.items():
        comparison = [row for row in rows if row["slice"] == group]
        sample = comparison[0]
        _, busy_per_hour = np.unique(times[mask & busy], return_counts=True)
        ceiling = int(np.minimum(busy_per_hour, REVIEW_SLOTS).sum())
        lines.extend([
            "",
            f"## December {group.lower()}",
            "",
            f"{sample['busy_zone_hours']:,} busy zone-hours from {sample['zone_hours']:,} observations.",
            f"A perfect ranking could catch at most {ceiling:,} within the two-slot limit.",
            "",
            "| Ranking rule | Reviews | Caught | False alarms | Missed | Precision | Recall |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ])
        for row in comparison:
            precision = f"{row['precision_pct']:.2f}%" if row["precision_pct"] is not None else "—"
            recall = f"{row['recall_pct']:.2f}%" if row["recall_pct"] is not None else "—"
            lines.append(
                f"| {row['method']} | {row['alerts']:,} | {row['caught']:,} | {row['false_alarms']:,} | "
                f"{row['missed']:,} | {precision} | {recall} |"
            )
    lines.extend([
        "",
        "The probability is an estimate from historical errors. Each zone's evening estimate uses "
        "90 June errors and may change across seasons. Precision is the share of reviews that were busy. "
        "Recall is the share of busy zone-hours caught. The replay assumes on-time observations and measures "
        "review outcomes on recorded pickups.",
        "",
        "[Metrics by time group and zone](queue_metrics.csv) · [Hourly review queue](review_queue.csv)",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(data_dir, output_dir):
    hours, counts, zones = load_counts(data_dir, MONTHS)
    threshold_by_hour = busy_thresholds(hours, counts)
    times, zone_index, features, actual, weekly = make_examples(hours, counts)
    month = times.astype("datetime64[M]").astype(int) % 12 + 1
    train, june, december = month <= 2, month == 6, month == 12
    model = fit_model(features[train], actual[train])
    residuals = actual[june] - model.predict(features[june])

    test_times = times[december]
    test_zone_index = zone_index[december]
    test_zones = zones[test_zone_index]
    test_actual = actual[december]
    thresholds = threshold_by_hour[test_times.astype(int) % 24, test_zone_index]
    predicted = model.predict(features[december])
    scores = {
        WEEKLY: weekly[december] - thresholds,
        POINT: predicted - thresholds,
        PROBABILITY: exceedance_probability(
            thresholds - predicted, test_zones, evening_peak(test_times), residuals,
            zones[zone_index[june]], evening_peak(times[june])
        ),
    }
    queues = {method: queue_positions(test_times, test_zones, score) for method, score in scores.items()}
    rows = score_queues(test_times, test_zones, test_actual > thresholds, queues)
    write_results(output_dir, rows, test_times, test_zones, test_actual, thresholds, scores, queues)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "dispatch_queue_study")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files for January–December.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    run(args.data_dir, args.output_dir)
