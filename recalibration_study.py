"""Compare fixed March and updated June prediction intervals on July 2025."""

import argparse
import csv
from pathlib import Path

import numpy as np

from forecast import ROOT, calibration_radius, download, fit_model, load_counts, make_examples
from interval_study import COVERAGE, STUDY_MONTHS, evening_peak, interval_metrics


MONTHS = (*STUDY_MONTHS, "07")
CALIBRATION_MONTHS = {"Fixed March": 3, "Updated June": 6}


def fit_interval_widths(times, month_numbers, features, actual, model):
    half_widths = {}
    for method, month in CALIBRATION_MONTHS.items():
        calibration = month_numbers == month
        errors = np.abs(actual[calibration] - model.predict(features[calibration]))
        peak = evening_peak(times[calibration])
        half_widths[method] = {
            "Evening peak": (calibration_radius(errors[peak], COVERAGE), int(peak.sum())),
            "Other hours": (calibration_radius(errors[~peak], COVERAGE), int((~peak).sum())),
        }
    return half_widths


def score_july(times, zone_index, zones, actual, prediction, half_widths):
    peak = evening_peak(times)
    groups = {
        "All hours": np.ones(len(times), dtype=bool),
        "Evening peak": peak,
        "Other hours": ~peak,
    }
    groups.update({f"Evening peak · zone {zone}": peak & (zone_index == i) for i, zone in enumerate(zones)})
    radii_by_method = {
        method: np.where(peak, widths["Evening peak"][0], widths["Other hours"][0])
        for method, widths in half_widths.items()
    }
    rows = []
    for group, mask in groups.items():
        for method, radii in radii_by_method.items():
            rows.append({
                "slice": group,
                "method": method,
                "zone_hours": int(mask.sum()),
                **interval_metrics(actual[mask], prediction[mask], radii[mask]),
            })
    return rows


def write_results(output_dir, rows, half_widths):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "july_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Monthly recalibration on July 2025",
        "",
        "**Hypothesis.** Calibrating on June instead of March will bring July evening coverage closer to "
        "the 90% target. Average interval width and interval score show the cost of any coverage gain.",
        "",
        "The point model, 20-zone selection, and input features come from the original backtest. "
        "The model fits January and February data. Both methods fit separate half-widths for the "
        "5 p.m. through 7:59 p.m. peak and other hours. Only the calibration month changes. "
        "Both methods score the same July observations using identical point forecasts.",
        "",
        "| Calibration | Evening half-width | Evening samples | Other half-width | Other samples |",
        "|---|---:|---:|---:|---:|",
    ]
    for method, widths in half_widths.items():
        evening_width, evening_n = widths["Evening peak"]
        other_width, other_n = widths["Other hours"]
        lines.append(f"| {method} | {evening_width:.2f} | {evening_n:,} | {other_width:.2f} | {other_n:,} |")
    lines.extend([
        "",
        "| July slice | Zone-hours | Coverage March → June | Mean width March → June | "
        "Interval score March → June | Above upper bound March → June |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for fixed, updated in zip(rows[:6:2], rows[1:6:2]):
        lines.append(
            f"| {fixed['slice']} | {fixed['zone_hours']:,} | "
            f"{fixed['coverage_pct']:.2f}% → {updated['coverage_pct']:.2f}% | "
            f"{fixed['mean_width']:.2f} → {updated['mean_width']:.2f} | "
            f"{fixed['mean_interval_score']:.2f} → {updated['mean_interval_score']:.2f} | "
            f"{fixed['above_upper_pct']:.2f}% → {updated['above_upper_pct']:.2f}% |"
        )
    fixed_peak, updated_peak = rows[2:4]
    fixed_gap = abs(100 * COVERAGE - fixed_peak["coverage_pct"])
    updated_gap = abs(100 * COVERAGE - updated_peak["coverage_pct"])
    lines.extend([
        "",
        f"The absolute gap from 90% evening coverage changed from {fixed_gap:.2f} to "
        f"{updated_gap:.2f} percentage points. Lower interval scores indicate a better balance "
        "of interval width and error outside the bounds. Coverage is empirical for this holdout month.",
        "",
        "This retrospective test assumes June outcomes are available before July calibration starts. "
        "It also assumes recorded counts are available for the hourly forecast lags. A live implementation "
        "would need a data source that supplies observations on that schedule.",
        "",
        "[Download the July metrics, including evening results for each zone](july_metrics.csv).",
    ])
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(data_dir, output_dir):
    hours, counts, zones = load_counts(data_dir, MONTHS)
    times, zone_index, features, actual, _ = make_examples(hours, counts)
    month_numbers = times.astype("datetime64[M]").astype(int) % 12 + 1
    training = month_numbers <= 2
    model = fit_model(features[training], actual[training])
    half_widths = fit_interval_widths(times, month_numbers, features, actual, model)

    july = month_numbers == 7
    rows = score_july(times[july], zone_index[july], zones, actual[july],
                      model.predict(features[july]), half_widths)
    write_results(output_dir, rows, half_widths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "recalibration_study")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files for January–July.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    run(args.data_dir, args.output_dir)
