"""Replay the January queue with and without vendor reporting flags."""

import argparse
import csv
from pathlib import Path

import numpy as np

from dispatch_alert_study import evaluate_alerts
from dispatch_latency_replay import MONTHS, forecast_scores
from dispatch_queue_study import queue_positions
from forecast import ROOT, download, load_counts


START = np.datetime64("2026-01-01", "h")
END = np.datetime64("2026-02-01", "h")
MODEL_LAGS = (1, 2, 24, 48, 168)
BASELINE = "Existing fallback"
GUARDED = "Vendor-aware fallback"


def read_flags(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return {
            (int(np.datetime64(row["hour_nyc"], "h").astype(int)), int(zone))
            for row in csv.DictReader(stream) for zone in row["affected_zone_ids"].split("|")
            if zone
        }


def flag_mask(times, zones, flags, lag=0):
    return np.array([(int(hour) - lag, int(zone)) in flags for hour, zone in zip(times.astype(int), zones)],
                    dtype=bool)


def guarded_scores(times, zones, delays, weekly, model, flags):
    on_time = delays == 0
    baseline = np.where(on_time, model, weekly)
    suspect = np.logical_or.reduce([flag_mask(times, zones, flags, lag) for lag in MODEL_LAGS])
    routed_hours = np.isin(times, np.unique(times[on_time & suspect]))
    use_weekly = ~on_time | routed_hours
    excluded = use_weekly & flag_mask(times, zones, flags, 168)
    guarded = np.where(excluded, np.nan, np.where(use_weekly, weekly, model))
    return {BASELINE: baseline, GUARDED: guarded}, routed_hours, excluded


def replay(hours, counts, zones, flags):
    times, test_zones, delays, busy, weekly, model = forecast_scores(
        hours, counts, zones, START, END, delay_models=(0,)
    )
    scores, routed, excluded = guarded_scores(times, test_zones, delays, weekly, model, flags)
    queues = {method: queue_positions(times, test_zones, score) for method, score in scores.items()}
    suspect_target = flag_mask(times, test_zones, flags)
    changed = np.isin(times, np.unique(times[(queues[BASELINE] > 0) != (queues[GUARDED] > 0)]))
    groups = {
        "All recorded outcomes": np.ones(len(times), dtype=bool),
        "All, excluding flagged outcomes": ~suspect_target,
        "Changed queues, recorded outcomes": changed,
        "Changed queues, excluding flagged outcomes": changed & ~suspect_target,
    }
    rows = [
        {"slice": group, "method": method, **evaluate_alerts(busy[mask], positions[mask] > 0)}
        for group, mask in groups.items() for method, positions in queues.items()
    ]
    return rows, times, test_zones, delays, busy, suspect_target, routed, excluded, changed, queues


def write_results(output_dir, rows, times, zones, delays, busy, suspect, routed, excluded, changed, queues):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "replay_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (output_dir / "changed_hours.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["hour_nyc", "feed_delay", "switched_hour_to_weekly", "excluded_weekly_zones",
                         "existing_queue", "vendor_aware_queue", "flagged_outcome_zones", "recorded_busy_zones"])
        for hour in np.unique(times[changed | routed | excluded]):
            mask = times == hour
            picks = []
            for positions in queues.values():
                selected = np.flatnonzero(mask & (positions > 0))
                picks.append("|".join(str(zones[i]) for i in selected[np.argsort(positions[selected])]))
            writer.writerow([
                str(hour), int(delays[mask][0]), int(routed[mask].any()),
                "|".join(map(str, zones[mask & excluded])), *picks,
                "|".join(map(str, zones[mask & suspect])), "|".join(map(str, zones[mask & busy])),
            ])
    lines = [
        "# Dispatch replay with reporting-quality flags", "",
        "This reuses the January 2026 mixed-delay holdout. Both queues have at most two review slots per "
        "hour. The existing policy ranks by forecast probability when counts are on time and by the "
        "previous-week margin when they are late.", "",
        "The vendor-aware rule also switches the entire hourly queue to the previous-week margin when "
        "a vendor flag affects any pickup-count input the on-time model would use. The whole hour switches "
        "so the queue ranks comparable scores. Whenever the vendor-aware rule uses the previous week, "
        "it skips zones with a flag on that reference hour. Flags use the completed bucket and earlier "
        "history. A flag on the target hour is available only afterward and is used only in the scoring sensitivity.",
        "",
        f"- Switched to the weekly ranking at **{len(np.unique(times[routed]))}** forecast hours.",
        f"- Omitted **{int(excluded.sum())}** zone-hour candidates with flagged weekly references.",
        f"- Changed selected zones at **{len(np.unique(times[changed]))}** hours.",
        f"- Sensitivity scoring omits **{int(suspect.sum())}** flagged January outcomes from both queues.",
        "",
        "| Scoring slice | Policy | Zone-hours | Scored reviews | Busy caught | False alarms |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(f"| {row['slice']} | {row['method']} | {row['zone_hours']:,} | {row['alerts']:,} | "
                     f"{row['caught']:,} | {row['false_alarms']:,} |")
    lines.extend([
        "", "These flags are suspected vendor drops. The archived data have no independent outage labels, "
        "and the comparison involves few affected hours. Simulated outages on otherwise usable records "
        "can test whether the policy helps when pickups really are removed.", "",
        "[Replay metrics](replay_metrics.csv) · [Queues at affected hours](changed_hours.csv)",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--flags", type=Path, default=ROOT / "results" / "vendor_reporting_audit" / "vendor_flags.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "reporting_quality_replay")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files through January 2026.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    flags = read_flags(args.flags)
    hours, counts, zones = load_counts(args.data_dir, MONTHS)
    write_results(args.output_dir, *replay(hours, counts, zones, flags))
