"""Replay a late pickup feed with two dispatch review slots per hour."""

import argparse
import csv
from pathlib import Path

import numpy as np

from dispatch_alert_study import busy_thresholds
from dispatch_queue_study import MONTHS as DECEMBER_MONTHS, exceedance_probability, queue_positions, score_queues
from forecast import ROOT, download, fit_model, load_counts, make_examples
from interval_study import evening_peak


MONTHS = (*DECEMBER_MONTHS, "2026-01")
WEEKLY = "Previous week throughout"
FALLBACK = "Previous week whenever late"
ADAPTIVE = "Model matched to feed delay"


def simulated_delay(times):
    hour = times.astype(int) % 24
    weekday = (times.astype("datetime64[D]").astype(int) + 3) % 7
    delays = np.zeros(len(times), dtype=int)
    delays[hour == 8] = 1
    delays[(weekday >= 5) & (hour == 9)] = 2
    delays[(weekday < 5) & (hour == 17)] = 1
    delays[(weekday < 5) & (hour == 18)] = 2
    delays[np.isin(weekday, (1, 4)) & (hour == 19)] = 3
    return delays


def policy_inputs(delays, weekly_score, matched_score):
    # A negative source denotes use of the previous-week forecast.
    previous_week = np.full(len(delays), -1)
    sources = {
        WEEKLY: previous_week,
        FALLBACK: np.where(delays == 0, 0, -1),
        ADAPTIVE: np.where(delays <= 2, delays, -1),
    }
    return {method: (np.where(source < 0, weekly_score, matched_score), source)
            for method, source in sources.items()}


def forecast_scores(hours, counts, zones, start, end, *, delay_models=(0, 1, 2)):
    threshold_by_hour = busy_thresholds(hours, counts)
    times, zone_index, _, actual, weekly = make_examples(hours, counts)
    evaluation = (times >= start) & (times < end)
    training = times < np.datetime64("2025-03-01")
    june = (times >= np.datetime64("2025-06-01")) & (times < np.datetime64("2025-07-01"))
    test_times = times[evaluation]
    test_zones = zones[zone_index[evaluation]]
    thresholds = threshold_by_hour[test_times.astype(int) % 24, zone_index[evaluation]]
    test_actual = actual[evaluation]
    delays = simulated_delay(test_times)
    matched_score = np.full(len(test_times), np.nan)
    june_peak = evening_peak(times[june])
    test_peak = evening_peak(test_times)

    for delay in delay_models:
        use = delays == delay
        if not np.any(use):
            continue
        delayed_times, delayed_zones, features, delayed_actual, _ = make_examples(
            hours, counts, reporting_delay_hours=delay
        )
        if not (np.array_equal(times, delayed_times) and np.array_equal(zone_index, delayed_zones)
                and np.array_equal(actual, delayed_actual)):
            raise ValueError("Delay variants must contain identical targets.")
        model = fit_model(features[training], actual[training])
        june_errors = actual[june] - model.predict(features[june])
        predicted = model.predict(features[evaluation][use])
        matched_score[use] = exceedance_probability(
            thresholds[use] - predicted, test_zones[use], test_peak[use],
            june_errors, zones[zone_index[june]], june_peak
        )

    return test_times, test_zones, delays, test_actual > thresholds, weekly[evaluation] - thresholds, matched_score


def replay(hours, counts, zones):
    test_times, test_zones, delays, busy, weekly_score, matched_score = forecast_scores(
        hours, counts, zones, np.datetime64("2026-01-01"), np.datetime64("2026-02-01")
    )
    test_peak = evening_peak(test_times)
    inputs = policy_inputs(delays, weekly_score, matched_score)
    queues = {method: queue_positions(test_times, test_zones, score)
              for method, (score, _) in inputs.items()}
    groups = {
        "On time": delays == 0,
        "Late, supported delay": np.isin(delays, (1, 2)),
        "1 hour late": delays == 1,
        "2 hours late": delays == 2,
        "3 hours late": delays == 3,
        "Evening peak, late": test_peak & (delays > 0),
    }
    rows = score_queues(test_times, test_zones, busy, queues, extra_groups=groups)
    return rows, test_times, test_zones, delays, busy, inputs, queues


def write_results(output_dir, rows, times, zones, delays, busy, inputs, queues):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "replay_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    latest = times - (delays + 1).astype("timedelta64[h]")
    with (output_dir / "review_queue.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["pickup_hour_nyc", "method", "queue_position", "zone_id", "feed_delay_hours",
                         "latest_available_pickup_hour_nyc", "ranking_source", "rank_score", "busy"])
        for method, positions in queues.items():
            score, sources = inputs[method]
            selected = np.flatnonzero(positions)
            order = selected[np.lexsort((positions[selected], times[selected]))]
            for index in order:
                source = "Previous week" if sources[index] < 0 else f"{sources[index]} h delay model"
                writer.writerow([str(times[index]), method, positions[index], zones[index], delays[index],
                                 str(latest[index]), source, score[index], int(busy[index])])

    lines = [
        "# Dispatch replay with a late pickup feed",
        "",
        "January 2026 is the holdout. The original 20 zones and models use January–February 2025 "
        "training data. June 2025 supplies the busy thresholds and the signed forecast errors for each "
        "delay model. An hour is busy when its recorded pickups exceed its zone and clock hour's June threshold.",
        "",
        "The replay simulates a common feed delay across all zones. At 8 a.m. the feed is one hour late. "
        "On weekends the morning delay grows to two hours at 9 a.m. On weekdays the evening delay is one "
        "hour at 5 p.m. and two hours at 6 p.m. On Tuesdays and Fridays it grows to three hours at 7 p.m. "
        "The feed catches up at the next unscheduled hour. The schedule is hypothetical and does not "
        "depend on pickup volumes.",
        "",
        "Each policy fills two slots per hour. The weekly policy always ranks by last week's forecast "
        "minus the busy threshold. The simple fallback uses the on-time probability model when the feed is "
        "current and last week's forecast when it is late. The matched policy uses a model whose two "
        "short-term lags reflect the latest available counts, with residuals estimated for that delay. "
        "It also uses last week's forecast when the feed is three hours late.",
        "",
        "| January slice | Policy | Reviews | Busy caught | False alarms | Missed | Precision | Recall |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    published_groups = ("All hours", "On time", "Late, supported delay", "1 hour late",
                        "2 hours late", "3 hours late", "Evening peak, late")
    for group in published_groups:
        for row in (entry for entry in rows if entry["slice"] == group):
            precision = f"{row['precision_pct']:.2f}%" if row["precision_pct"] is not None else "—"
            recall = f"{row['recall_pct']:.2f}%" if row["recall_pct"] is not None else "—"
            lines.append(
                f"| {group} | {row['method']} | {row['alerts']:,} | {row['caught']:,} | {row['false_alarms']:,} | "
                f"{row['missed']:,} | {precision} | {recall} |"
            )
    lines.extend([
        "",
        "The results measure reviews of recorded pickups. The public trip records do not provide actual "
        "report arrival times. The scenario tests a particular interruption schedule in one holdout month.",
        "",
        "[Metrics by delay, time group, and zone](replay_metrics.csv) · "
        "[Hourly review queue and ranking source](review_queue.csv)",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "dispatch_latency_replay")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files through January 2026.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    hours, counts, zones = load_counts(args.data_dir, MONTHS)
    write_results(args.output_dir, *replay(hours, counts, zones))
