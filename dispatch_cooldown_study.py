"""Test repeat-alert cooldowns under a two-review-per-hour budget."""

import argparse
import csv
from pathlib import Path

import numpy as np

from dispatch_latency_replay import MONTHS as JANUARY_MONTHS, forecast_scores
from dispatch_queue_study import queue_positions
from forecast import ROOT, download, load_counts


MONTHS = (*JANUARY_MONTHS, "2026-02")
START = np.datetime64("2026-02-01T00")
END = np.datetime64("2026-03-01T00")
COOLDOWNS = {"No cooldown": 0, "1-hour cooldown": 1, "2-hour cooldown": 2}
EPISODE_FIELDS = (
    "method", "zone_id", "episode_start_nyc", "episode_last_busy_hour_nyc",
    "episode_duration_hours", "reviews_during_episode", "hours_to_first_review",
)


def identify_episodes(times, zones, busy):
    busy_rows = np.flatnonzero(busy)
    ordered = busy_rows[np.lexsort((times[busy_rows], zones[busy_rows]))]
    episode_by_row = np.full(len(times), -1, dtype=int)
    first = np.ones(len(ordered), dtype=bool)
    first[1:] = ((zones[ordered[1:]] != zones[ordered[:-1]])
                 | (np.diff(times[ordered]) != np.timedelta64(1, "h")))
    last = np.ones(len(ordered), dtype=bool)
    last[:-1] = first[1:]
    episode_by_row[ordered] = np.cumsum(first) - 1
    return episode_by_row, ordered[first], ordered[last]


def evaluate_episodes(times, zones, busy, queues, start=START, end=END):
    episode_by_row, first, last = identify_episodes(times, zones, busy)
    starts = times[first]
    ends = times[last]
    included = (starts >= start) & (ends < end - np.timedelta64(1, "h"))
    included_ids = np.flatnonzero(included)
    holdout = (times >= start) & (times < end)
    no_review = np.iinfo(np.int64).max
    rows = []
    detail = []
    for method, positions in queues.items():
        reviewed = holdout & (positions > 0)
        hit_ids = episode_by_row[reviewed & busy]
        counts = np.bincount(hit_ids, minlength=len(first))
        first_review = np.full(len(first), no_review)
        np.minimum.at(first_review, hit_ids, times[reviewed & busy].astype(int))
        caught = included & (counts > 0)
        delays = first_review[caught] - starts[caught].astype(int)
        caught_count = int(caught.sum())
        rows.append({
            "method": method,
            "reviews": int(reviewed.sum()),
            "false_alarms": int((reviewed & ~busy).sum()),
            "eligible_episodes": len(included_ids),
            "episodes_caught": caught_count,
            "episode_recall_pct": 100 * caught_count / len(included_ids) if len(included_ids) else None,
            "caught_in_first_hour": int(np.count_nonzero(delays == 0)),
            "repeat_reviews": int((counts[caught] - 1).sum()),
            "median_hours_to_first_review": float(np.median(delays)) if caught_count else None,
        })
        for episode in included_ids:
            first_delay = int(first_review[episode] - starts[episode].astype(int)) if caught[episode] else None
            detail.append({
                "method": method,
                "zone_id": int(zones[first[episode]]),
                "episode_start_nyc": str(starts[episode]),
                "episode_last_busy_hour_nyc": str(ends[episode]),
                "episode_duration_hours": int((ends[episode] - starts[episode]).astype(int)) + 1,
                "reviews_during_episode": int(counts[episode]),
                "hours_to_first_review": first_delay,
            })
    return rows, detail


def write_results(output_dir, rows, detail, times, zones, busy, queues):
    output_dir.mkdir(parents=True, exist_ok=True)
    reports = (
        ("episode_metrics.csv", list(rows[0]), rows),
        ("episode_reviews.csv", EPISODE_FIELDS, detail),
    )
    for filename, fields, records in reports:
        with (output_dir / filename).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(records)

    with (output_dir / "review_queue.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["pickup_hour_nyc", "method", "queue_position", "zone_id", "busy"])
        for method, positions in queues.items():
            selected = np.flatnonzero((positions > 0) & (times >= START) & (times < END))
            order = selected[np.lexsort((positions[selected], times[selected]))]
            for index in order:
                writer.writerow([str(times[index]), method, positions[index], zones[index], int(busy[index])])

    lines = [
        "# Repeat alerts and busy pickup episodes",
        "",
        "An episode is an uninterrupted run of one or more busy hours in the same taxi zone. A "
        "busy hour exceeds the June pickup threshold for its zone and clock hour. An episode is "
        "caught if the queue includes its zone during any of its busy hours. A first-hour catch "
        "means the alert was issued at the start of the episode's first busy hour, when that "
        "hour's count was still unknown.",
        "",
        "All policies use the same January–February 2025 model, June calibration, and simulated "
        "feed delay schedule. They rank by estimated exceedance probability when the feed is on "
        "time and switch to last week's forecast margin when it is late. Each hour has two review "
        "slots. After sending a review, a one- or two-hour cooldown makes that zone ineligible "
        "for the next one or two hours, even if the alert later turns out to be false.",
        "",
        "February 2026 is the holdout. January 31 warms up the queue. Episode scoring excludes "
        "runs that began before February or were still busy at the last February hour. Total "
        "reviews and false alarms cover all February hours.",
        "",
        "| Policy | Reviews | False alarms | Episodes caught | First-hour catches | "
        "Repeat reviews in caught episodes |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['method']} | {row['reviews']:,} | {row['false_alarms']:,} | "
            f"{row['episodes_caught']:,} / {row['eligible_episodes']:,} | "
            f"{row['caught_in_first_hour']:,} | {row['repeat_reviews']:,} |"
        )
    lines.extend([
        "",
        "Time to first review is measured in hours from episode start. The median in the metrics "
        "CSV applies only to caught episodes. Reviews before an episode begins are outside this metric.",
        "",
        "[Episode metrics](episode_metrics.csv) · [Per-episode results](episode_reviews.csv) · "
        "[Hourly review queue](review_queue.csv)",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(data_dir, output_dir):
    hours, counts, zones = load_counts(data_dir, MONTHS)
    times, test_zones, delays, busy, weekly_score, matched_score = forecast_scores(
        hours, counts, zones, START - np.timedelta64(1, "D"), END, delay_models=(0,)
    )
    score = np.where(delays == 0, matched_score, weekly_score)
    queues = {method: queue_positions(times, test_zones, score, cooldown_hours=cooldown)
              for method, cooldown in COOLDOWNS.items()}
    rows, detail = evaluate_episodes(times, test_zones, busy, queues)
    write_results(output_dir, rows, detail, times, test_zones, busy, queues)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "dispatch_cooldown_study")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files through February 2026.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    run(args.data_dir, args.output_dir)
