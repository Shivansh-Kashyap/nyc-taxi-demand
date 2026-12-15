"""Remove known vendor records and score dispatch queues on original pickups."""

import argparse
from pathlib import Path

import numpy as np

from dispatch_alert_study import evaluate_alerts
from dispatch_cooldown_study import START, END
from dispatch_latency_replay import forecast_scores
from dispatch_queue_study import queue_positions
from forecast import ROOT, load_counts
from reporting_quality_replay import MODEL_LAGS, flag_mask, guarded_scores
from vendor_reporting_audit import MONTHS, screen, vendor_counts, write_csv


OUTAGE_DAYS = np.array([f"2026-02-{day:02d}" for day in (3, 5, 10, 12, 17, 19, 24, 26)], dtype="datetime64[D]")
CLEAN = "Existing policy, original feed"


def run(data_dir, output_dir):
    hours, panel, zones = load_counts(data_dir, MONTHS)
    vendors, counts = vendor_counts(data_dir, hours, zones)
    valid = np.isfinite(panel).all(axis=1)
    np.testing.assert_array_equal(counts[valid, :, :-1].sum(axis=1), panel[valid])
    times, ids, delay, outcomes, weekly, model = forecast_scores(hours, panel, zones, START, END, delay_models=(0,))
    clean_queue = queue_positions(times, ids, np.where(delay == 0, model, weekly))
    inject = valid & np.isin(hours.astype("datetime64[D]"), OUTAGE_DAYS) & np.isin(hours.astype(int) % 24, (14, 15, 16))
    metrics = []
    injections = []
    lines = [
        "# Controlled vendor outage replay", "",
        "Two independent scenarios remove all rows from either vendor 1 or vendor 2 for 2–5 p.m. "
        "New York time on eight preselected February 2026 dates (3, 5, 10, 12, 17, 19, 24 and 26). "
        "Training and June calibration precede the injections. The original February pickup counts "
        "supply the same outcome labels for all queues. Each queue has at most two slots per hour.", "",
        "The vendor-aware policy receives flags recomputed on the degraded feed. It cannot see the "
        "injection schedule or original February counts. Vendor-hour detections must match the injected "
        "vendor and hour. Exposed forecast hours are those where at least one zone lost a count used by "
        "the existing policy: 1, 2, 24, 48 or 168 hours back with an on-time feed, and 168 hours back when late.",
    ]
    for vendor in (1, 2):
        index = vendors.index(vendor)
        altered = counts.copy()
        altered[inject, index, :] = 0
        degraded = altered[:, :, :-1].sum(axis=1).astype(float)
        degraded[~valid] = np.nan
        test_times, test_ids, test_delay, _, test_weekly, test_model = forecast_scores(
            hours, degraded, zones, START, END, delay_models=(0,)
        )
        for actual, expected in ((test_times, times), (test_ids, ids), (test_delay, delay)):
            np.testing.assert_array_equal(actual, expected)
        candidates, _, _ = screen(hours, zones, vendors, altered, valid)
        detected = {(row[0], row[1]) for row in candidates}
        flags = {(int(np.datetime64(row[0], "h").astype(int)), int(zone))
                 for row in candidates for zone in row[7].split("|")}
        lost = {(int(hours[i].astype(int)), int(zone)) for i in np.flatnonzero(inject)
                for zone in zones[counts[i, index, :-1] > 0]}
        exposed = flag_mask(times, ids, lost, 168)
        for lag in MODEL_LAGS[:-1]:
            exposed |= (delay == 0) & flag_mask(times, ids, lost, lag)
        exposed = np.isin(times, np.unique(times[exposed]))
        scores, routed, excluded = guarded_scores(times, ids, delay, test_weekly, test_model, flags)
        queues = {CLEAN: clean_queue, **{name: queue_positions(times, ids, score) for name, score in scores.items()}}
        for i in np.flatnonzero(inject):
            injections.append((vendor, str(hours[i]), int(counts[i, index].sum()),
                               int(counts[i, index, :-1].sum()), int((str(hours[i]), vendor) in detected)))
        hits = sum((str(hour), vendor) in detected for hour in hours[inject])
        lines.extend([
            "", f"## Vendor {vendor}", "",
            f"Removed **{counts[inject, index].sum():,}** records from valid location IDs, including "
            f"**{counts[inject, index, :-1].sum():,}** in the 20 project zones. The detector flagged "
            f"**{hits} of {int(inject.sum())}** injected vendor-hours. The guard switched "
            f"**{len(np.unique(times[routed]))}** forecast hours and excluded **{int(excluded.sum())}** "
            "weekly candidates during February, including responses to any incidental vendor flags.", "",
            "| Scope | Queue | Reviews | Busy caught | False alarms |",
            "|---|---|---:|---:|---:|",
        ])
        for group, mask in (("All February", np.ones(len(times), dtype=bool)), ("Exposed hours", exposed)):
            for name, queue in queues.items():
                row = evaluate_alerts(outcomes[mask], queue[mask] > 0)
                metrics.append((vendor, group, name, row["zone_hours"], row["alerts"], row["caught"],
                                row["false_alarms"], row["missed"]))
                lines.append(f"| {group} | {name} | {row['alerts']:,} | {row['caught']:,} | {row['false_alarms']:,} |")
    lines.extend([
        "", "The injections remove all records for one vendor at a time. These scenarios test the "
        "two chosen vendor losses and schedule. They do not establish the rate or effect of actual reporting failures.",
        "", "[Queue metrics](queue_metrics.csv) · [Injected vendor-hours](injected_hours.csv)",
    ])
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "queue_metrics.csv",
              ("vendor_id", "slice", "method", "zone_hours", "reviews", "caught", "false_alarms", "missed"), metrics)
    write_csv(output_dir / "injected_hours.csv",
              ("vendor_id", "hour_nyc", "removed_valid_area", "removed_project_zones", "detected"), injections)
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "vendor_outage_study")
    args = parser.parse_args()
    run(args.data_dir, args.output_dir)
