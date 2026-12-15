"""Compare pooled and evening-specific forecasting intervals on fresh months."""

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from forecast import MONTHS, ROOT, calibration_radius, download, fit_model, load_counts, make_examples


STUDY_MONTHS = (*MONTHS, "05", "06")
COVERAGE = .90


def evening_peak(times):
    hour = times.astype("datetime64[h]").astype(int) % 24
    return (hour >= 17) & (hour < 20)


def interval_metrics(actual, prediction, radius):
    lower = np.maximum(0, prediction - radius)
    upper = prediction + radius
    width = upper - lower
    below = np.maximum(0, lower - actual)
    above = np.maximum(0, actual - upper)
    # The interval score trades off narrow intervals against misses on either side.
    score = width + 2 / (1 - COVERAGE) * (below + above)
    return {
        "coverage_pct": float(100 * np.mean((below == 0) & (above == 0))),
        "mean_width": float(width.mean()),
        "mean_interval_score": float(score.mean()),
        "above_upper_pct": float(100 * np.mean(above > 0)),
    }


def evaluate(times, actual, prediction, pooled, evening, other):
    peak = evening_peak(times)
    may = times < np.datetime64("2025-06-01")
    periods = {"May–June": np.ones(len(times), dtype=bool), "May": may, "June": ~may}
    slices = {
        "All hours": np.ones(len(times), dtype=bool),
        "Evening peak": peak,
        "Other hours": ~peak,
    }
    methods = {"Pooled": np.full(len(times), pooled), "Peak-specific": np.where(peak, evening, other)}
    rows = []
    for period, period_mask in periods.items():
        for group, group_mask in slices.items():
            mask = period_mask & group_mask
            for method, radii in methods.items():
                rows.append({
                    "period": period,
                    "slice": group,
                    "method": method,
                    "zone_hours": int(mask.sum()),
                    **interval_metrics(actual[mask], prediction[mask], radii[mask]),
                })
    return rows


def write_results(output_dir, rows, radii, calibration_count):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "interval_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    pooled, evening, other = radii
    total_count, evening_count = calibration_count
    lines = [
        "# Do evening-specific intervals improve coverage?",
        "",
        "The April backtest showed that the pooled 90% interval covered only 80.7% of evening peak "
        "observations. This follow-up uses two widths, one for **5 p.m. through 7:59 p.m.** and one "
        "for the other hours, in New York local time including weekends.",
        "",
        "**Design.** Fit the same point model on January–February 2025. Calibrate all widths on "
        "March only and compare both interval methods on May and June. April informed the question "
        "and supplies recent pickup counts for May lags. April outcomes are excluded from fitting and calibration.",
        "",
        f"The pooled half-width is **{pooled:.2f} pickups** from {total_count:,} March zone-hours. "
        f"The two group half-widths are **{evening:.2f}** for the evening peak "
        f"({evening_count:,} zone-hours) and **{other:.2f}** for other hours "
        f"({total_count - evening_count:,} zone-hours).",
        "",
        "| May–June slice | Zone-hours | Coverage pooled → grouped | Mean width pooled → grouped | "
        "Interval score pooled → grouped | Above upper bound pooled → grouped |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for pooled_row, grouped_row in zip(rows[:6:2], rows[1:6:2]):
        lines.append(
            f"| {pooled_row['slice']} | {pooled_row['zone_hours']:,} | "
            f"{pooled_row['coverage_pct']:.2f}% → {grouped_row['coverage_pct']:.2f}% | "
            f"{pooled_row['mean_width']:.2f} → {grouped_row['mean_width']:.2f} | "
            f"{pooled_row['mean_interval_score']:.2f} → {grouped_row['mean_interval_score']:.2f} | "
            f"{pooled_row['above_upper_pct']:.2f}% → {grouped_row['above_upper_pct']:.2f}% |"
        )
    lines.extend([
        "",
        "![Coverage and average width for the two interval methods](interval_comparison.png)",
        "",
        "Width and interval score are measured in pickups. Smaller interval scores are better. "
        "The score adds a penalty of 20 times the distance outside the interval when a pickup count "
        "falls below or above it. Bounds are clipped below at zero.",
        "",
        "The backtest assumes hourly pickup counts are available at the next forecast origin. "
        "Zone-hours are correlated, and coverage is empirical. It may shift across seasons, "
        "zones, and demand levels. These intervals describe uncertainty around recorded pickups "
        "and would need further validation before use in dispatch.",
        "",
        "[Download the metrics by holdout month and time group](interval_metrics.csv).",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), layout="constrained")
    x = np.arange(3)
    fig.suptitle("NYC yellow taxi pickups · May–June 2025")
    for axis, metric, label in zip(
        axes, ("coverage_pct", "mean_width"), ("Observed coverage (%)", "Average interval width (pickups)")
    ):
        for offset, series, color in ((-.18, rows[:6:2], "#637687"), (.18, rows[1:6:2], "#156b69")):
            bars = axis.bar(x + offset, [row[metric] for row in series], .36,
                            label=series[0]["method"], color=color)
            axis.bar_label(bars, fmt="%.1f", padding=3, fontsize=9)
        axis.set(ylabel=label, xticks=x, xticklabels=[row["slice"] for row in rows[:6:2]])
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylim(0, 110)
    axes[0].axhline(100 * COVERAGE, color="#242424", linestyle=":", label="90% target")
    axes[0].legend(loc="lower left", fontsize=8)
    axes[1].margins(y=.15)
    fig.savefig(output_dir / "interval_comparison.png", dpi=160)
    plt.close(fig)


def run(data_dir, output_dir):
    hours, counts, _ = load_counts(data_dir, STUDY_MONTHS)
    times, _, features, target, _ = make_examples(hours, counts)
    train = times < np.datetime64("2025-03-01")
    calibration = (times >= np.datetime64("2025-03-01")) & (times < np.datetime64("2025-04-01"))
    test = times >= np.datetime64("2025-05-01")

    estimator = fit_model(features[train], target[train])
    residual = np.abs(target[calibration] - estimator.predict(features[calibration]))
    peak = evening_peak(times[calibration])
    radii = tuple(calibration_radius(errors, COVERAGE) for errors in (residual, residual[peak], residual[~peak]))
    predicted = estimator.predict(features[test])
    rows = evaluate(times[test], target[test], predicted, *radii)
    write_results(output_dir, rows, radii, (len(residual), int(peak.sum())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "interval_study")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files for January–June.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, STUDY_MONTHS)
    run(args.data_dir, args.output_dir)
