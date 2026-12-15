"""Reproduce a one-hour-ahead forecast of recorded yellow taxi pickups."""

import argparse
import csv
from pathlib import Path
from urllib.request import urlretrieve

import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor


ROOT = Path(__file__).resolve().parent
MONTHS = ("01", "02", "03", "04")
BASE_URL = "https://d37ci6vzurychx.cloudfront.net"


def month_stamp(month):
    return f"2025-{month}" if len(month) == 2 else month


def download(data_dir, months=MONTHS):
    data_dir.mkdir(parents=True, exist_ok=True)
    filenames = [f"yellow_tripdata_{month_stamp(month)}.parquet" for month in months]
    downloads = {
        filename: f"trip-data/{filename}"
        for filename in filenames
    }
    downloads["taxi_zone_lookup.csv"] = "misc/taxi_zone_lookup.csv"
    for filename, remote_path in downloads.items():
        target = data_dir / filename
        if not target.exists():
            temporary = target.with_suffix(".download")
            urlretrieve(f"{BASE_URL}/{remote_path}", temporary)
            temporary.replace(target)


def load_counts(data_dir, months=MONTHS):
    import duckdb

    starts = np.array([month_stamp(month) for month in months], dtype="datetime64[M]")
    first_month = np.datetime64("2025-01", "M")
    expected = first_month + np.arange(len(starts)).astype("timedelta64[M]")
    if len(starts) < 2 or not np.array_equal(starts, expected):
        raise ValueError("Pickup months must start in January 2025, include February, and be consecutive.")

    monthly_counts = []
    with duckdb.connect() as connection:
        for start in starts:
            path = data_dir / f"yellow_tripdata_{start}.parquet"
            end = start + np.timedelta64(1, "M")
            rows = connection.execute(
                """
                SELECT date_trunc('hour', tpep_pickup_datetime) AS pickup_hour,
                       PULocationID AS zone, count(*) AS pickups
                FROM read_parquet(?)
                WHERE tpep_pickup_datetime >= CAST(? AS TIMESTAMP)
                  AND tpep_pickup_datetime < CAST(? AS TIMESTAMP)
                  AND PULocationID BETWEEN 1 AND 263
                GROUP BY 1, 2
                """,
                [str(path), str(start.astype("datetime64[D]")), str(end.astype("datetime64[D]"))],
            ).fetchnumpy()
            if not len(rows["pickups"]):
                raise ValueError(f"No valid pickups in {path}")
            monthly_counts.append(rows)

    last_month_end = starts[-1] + np.timedelta64(1, "M")
    hours = np.arange(np.datetime64("2025-01-01T00"), last_month_end.astype("datetime64[h]"))
    counts = np.zeros((len(hours), 263))
    for rows in monthly_counts:
        hour_index = (rows["pickup_hour"].astype("datetime64[h]") - hours[0]).astype(int)
        counts[hour_index, rows["zone"] - 1] = rows["pickups"]
    # Keep DST slots for wall-clock lags, but treat skipped and ambiguous hours as missing.
    counts[hours == np.datetime64("2025-03-09T02")] = np.nan
    counts[hours == np.datetime64("2025-11-02T01")] = np.nan
    training = hours < np.datetime64("2025-03-01")
    training_volume = np.nansum(counts[training], axis=0)
    chosen = np.argsort(-training_volume, kind="stable")[:20]
    return hours, counts[:, chosen], chosen + 1


def make_examples(hours, counts, *, reporting_delay_hours=0):
    if reporting_delay_hours not in (0, 1, 2):
        raise ValueError("Reporting delay must be 0, 1, or 2 hours.")
    lag_hours = (1 + reporting_delay_hours, 2 + reporting_delay_hours, 24, 48, 168)
    first = max(lag_hours)
    index = np.arange(first, len(hours))
    target_times = hours[index]
    hour_of_day = hours.astype(int) % 24
    weekday = (hours.astype("datetime64[D]").astype(int) + 3) % 7
    lags = [counts[index - lag] for lag in lag_hours]
    # Fixed columns preserve a category per zone without treating zone IDs as ordinal.
    zone_indicators = np.tile(np.eye(counts.shape[1]), (len(index), 1))
    calendar = np.repeat(np.column_stack((hour_of_day[index], weekday[index])), counts.shape[1], axis=0)
    features = np.column_stack((calendar, *(lag.ravel() for lag in lags), zone_indicators))
    target = counts[index].ravel()
    baseline = lags[-1].ravel()
    valid = np.isfinite(target) & np.isfinite(baseline)
    return (
        np.repeat(target_times, counts.shape[1])[valid],
        np.tile(np.arange(counts.shape[1]), len(index))[valid],
        features[valid],
        target[valid],
        baseline[valid],
    )


def score_rows(times, zone_index, actual, baseline, forecast, radius, zones, names):
    hour = times.astype(int) % 24
    weekday = (times.astype("datetime64[D]").astype(int) + 3) % 7
    groups = {
        "All zone-hours": np.ones(len(times), dtype=bool),
        "Weekday": weekday < 5,
        "Weekend": weekday >= 5,
        "5–8 p.m.": (hour >= 17) & (hour < 20),
        "Top 5 zones by training volume": zone_index < 5,
        "Bottom 5 of the 20 selected zones": zone_index >= 15,
    }
    groups.update({f"{zone} · {names.get(zone, zone)}": zone_index == i for i, zone in enumerate(zones)})
    rows = []
    for group, mask in groups.items():
        truth, reference, predicted = actual[mask], baseline[mask], forecast[mask]
        baseline_error = float(np.abs(truth - reference).mean()) if len(truth) else None
        model_error = float(np.abs(truth - predicted).mean()) if len(truth) else None
        rows.append({
            "slice": group,
            "zone_hours": int(mask.sum()),
            "baseline_mae": baseline_error,
            "model_mae": model_error,
            "mae_reduction_pct": float(100 * (1 - model_error / baseline_error)) if baseline_error else None,
            "interval_coverage_pct": float(100 * np.mean(np.abs(truth - predicted) <= radius)) if len(truth) else None,
        })
    return rows


def write_outputs(output_dir, rows, radius, times, zones, actual, template, model, names):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "test_metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    summary = [
        "# April 2025 held-out results",
        "",
        "| Slice | Zone-hours | Seasonal MAE | Model MAE | MAE reduction | 90% interval coverage |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in rows[:6]:
        columns = [
            (row["baseline_mae"], ".2f", ""),
            (row["model_mae"], ".2f", ""),
            (row["mae_reduction_pct"], "+.1f", "%"),
            (row["interval_coverage_pct"], ".1f", "%"),
        ]
        cells = " | ".join(f"{value:{format_spec}}{unit}" if value is not None else "—"
                           for value, format_spec, unit in columns)
        summary.append(f"| {row['slice']} | {row['zone_hours']:,} | {cells} |")
    summary.extend([
        "",
        f"The pooled March calibration radius was {radius:.2f} pickups. Coverage is measured on April.",
        "MAE is measured in pickups per zone-hour. See the CSV for the individual zone results.",
        "",
        "![Forecast for the busiest training zone during an April week](forecast_week.png)",
    ])
    (output_dir / "README.md").write_text("\n".join(summary) + "\n", encoding="utf-8")

    week = times < times.min() + np.timedelta64(7, "D")
    x = times[week]
    fig, ax = plt.subplots(figsize=(10, 4), layout="constrained")
    ax.fill_between(x, np.maximum(model[week] - radius, 0), model[week] + radius,
                    color="#86a8d4", alpha=.35, label="90% calibrated interval")
    ax.plot(x, actual[week], color="#192a42", label="Recorded pickups", linewidth=1.4)
    ax.plot(x, template[week], color="#8f501b", label="Previous week", linewidth=1.1, linestyle="--")
    ax.plot(x, model[week], color="#2469a5", label="Boosted trees", linewidth=1.25)
    ax.set(title=f"First test week · {names.get(zones[0], f'Zone {zones[0]}')}",
           xlabel="Date in New York", ylabel="Pickups per hour")
    ax.legend(ncols=2, loc="upper right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(output_dir / "forecast_week.png", dpi=150)
    plt.close(fig)


def fit_model(features, target):
    estimator = HistGradientBoostingRegressor(
        loss="poisson", learning_rate=.1, max_iter=150, max_leaf_nodes=31,
        early_stopping=False, random_state=42,
    )
    return estimator.fit(features, target)


def calibration_radius(absolute_errors, coverage=.90):
    if not len(absolute_errors):
        raise ValueError("Interval calibration requires at least one residual.")
    rank = min(int(np.ceil((len(absolute_errors) + 1) * coverage)), len(absolute_errors))
    return float(np.partition(absolute_errors, rank - 1)[rank - 1])


def run(data_dir, output_dir):
    hours, counts, zones = load_counts(data_dir)
    with (data_dir / "taxi_zone_lookup.csv").open(encoding="utf-8-sig", newline="") as stream:
        names = {int(row["LocationID"]): row["Zone"] for row in csv.DictReader(stream)}
    times, zone_index, features, target, baseline = make_examples(hours, counts)
    train = times < np.datetime64("2025-03-01")
    test = times >= np.datetime64("2025-04-01")
    calibration = ~train & ~test
    estimator = fit_model(features[train], target[train])
    residual = np.abs(target[calibration] - estimator.predict(features[calibration]))
    radius = calibration_radius(residual)
    prediction = estimator.predict(features[test])
    rows = score_rows(times[test], zone_index[test], target[test], baseline[test],
                      prediction, radius, zones, names)
    first_zone = zone_index[test] == 0
    write_outputs(output_dir, rows, radius, times[test][first_zone], zones,
                  target[test][first_zone], baseline[test][first_zone], prediction[first_zone], names)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results")
    parser.add_argument("--download", action="store_true", help="Fetch missing files from NYC TLC.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir)
    run(args.data_dir, args.output_dir)
