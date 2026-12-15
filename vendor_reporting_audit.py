"""Screen hourly TLC records for possible vendor reporting gaps."""

import argparse
from collections import Counter
import csv
from pathlib import Path

import duckdb
import numpy as np

from dispatch_cooldown_study import MONTHS
from forecast import ROOT, download, load_counts, month_stamp


def vendor_counts(data_dir, hours, zones):
    monthly = []
    zone_list = ", ".join(str(int(zone)) for zone in zones)
    with duckdb.connect() as connection:
        for token in MONTHS:
            month = np.datetime64(month_stamp(token), "M")
            end = month + np.timedelta64(1, "M")
            path = data_dir / f"yellow_tripdata_{month}.parquet"
            monthly.extend(connection.execute(
                f"""
                SELECT date_trunc('hour', tpep_pickup_datetime),
                       coalesce(VendorID, -1),
                       CASE WHEN PULocationID IN ({zone_list}) THEN PULocationID ELSE 0 END,
                       count(*)
                FROM read_parquet(?)
                WHERE tpep_pickup_datetime >= CAST(? AS TIMESTAMP)
                  AND tpep_pickup_datetime < CAST(? AS TIMESTAMP)
                  AND PULocationID BETWEEN 1 AND 263
                GROUP BY 1, 2, 3
                """,
                [str(path), str(month.astype("datetime64[D]")), str(end.astype("datetime64[D]"))],
            ).fetchall())
    vendors = sorted({row[1] for row in monthly})
    vendor_index = {vendor: index for index, vendor in enumerate(vendors)}
    zone_index = {zone: index for index, zone in enumerate([*zones, 0])}
    counts = np.zeros((len(hours), len(vendors), len(zones) + 1), dtype=int)
    for clock_hour, vendor, zone, count in monthly:
        hour = int((np.datetime64(clock_hour, "h") - hours[0]).astype(int))
        counts[hour, vendor_index[vendor], zone_index[zone]] = count
    return vendors, counts


def screen(hours, zones, vendors, counts, valid):
    city = counts.sum(axis=2)
    zone_totals = counts[:, :, :-1].sum(axis=1)
    candidates = []
    zone_findings = []
    screened_hours = 0
    for index in np.flatnonzero(valid):
        history = index - 168 * np.arange(1, 9)
        history = history[history >= 0]
        history = history[valid[history]]
        drops = {}
        expected_zone = None
        if len(history) >= 4:
            screened_hours += 1
            expected_zone = np.median(zone_totals[history], axis=0)
            expected_city = np.median(city[history], axis=0)
            expected_vendor_zone = np.median(counts[history, :, :-1], axis=0)
            city_total = int(city[index].sum())
            typical_total = float(expected_city.sum())
            for vendor_index, vendor in enumerate(vendors):
                expected = float(expected_city[vendor_index])
                observed = int(city[index, vendor_index])
                if vendor == -1 or expected < 40 or observed > .25 * expected:
                    continue
                typical_peers = typical_total - expected
                if typical_peers <= 0 or city_total - observed < .60 * typical_peers:
                    continue
                share_ratio = (observed / city_total) / (expected / typical_total)
                if share_ratio > .50:
                    continue
                eligible = expected_vendor_zone[vendor_index] >= 5
                affected = eligible & (counts[index, vendor_index, :-1] <= .25 * expected_vendor_zone[vendor_index])
                if eligible.sum() < 5 or 2 * affected.sum() < eligible.sum():
                    continue
                drops[vendor] = affected
                candidates.append((
                    str(hours[index]), vendor, observed, expected, share_ratio,
                    int(affected.sum()), int(eligible.sum()),
                    "|".join(str(zone) for zone in zones[affected]),
                ))

        for zone_index, zone in enumerate(zones):
            observed = int(zone_totals[index, zone_index])
            expected = float(expected_zone[zone_index]) if expected_zone is not None else None
            sharp_drop = expected is not None and expected >= 10 and observed <= .25 * expected
            if observed == 0 or sharp_drop:
                overlaps = "|".join(str(vendor) for vendor, affected in drops.items() if affected[zone_index])
                zone_findings.append((str(hours[index]), int(zone), observed, expected, int(sharp_drop), overlaps))
    return candidates, zone_findings, screened_hours


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def run(data_dir, output_dir):
    hours, panel, zones = load_counts(data_dir, MONTHS)
    vendors, counts = vendor_counts(data_dir, hours, zones)
    valid = np.isfinite(panel).all(axis=1)
    np.testing.assert_array_equal(counts[valid, :, :-1].sum(axis=1), panel[valid])
    candidates, zone_findings, screened_hours = screen(hours, zones, vendors, counts, valid)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "vendor_flags.csv",
              ("hour_nyc", "vendor_id", "valid_area_pickups", "typical_pickups", "share_ratio",
               "affected_project_zones", "eligible_project_zones", "affected_zone_ids"), candidates)
    write_csv(output_dir / "zone_findings.csv",
              ("hour_nyc", "zone_id", "recorded_pickups", "typical_pickups", "sharp_drop",
               "overlapping_vendor_ids"), zone_findings)

    zeros = [row for row in zone_findings if row[2] == 0]
    sharp = [row for row in zone_findings if row[4]]
    vendor_summary = Counter(row[1] for row in candidates)
    vendor_text = ", ".join(f"vendor {vendor}: {count:,}" for vendor, count in sorted(vendor_summary.items())) or "none"
    lines = [
        "# Vendor reporting audit", "",
        "January 2025 through February 2026, using the forecast's 20 zones and local clock hours. "
        "Vendor totals include all pickup location IDs 1–263. The skipped and repeated 2025 daylight-saving "
        "hours are omitted. Vendor counts reconcile exactly to the forecast panel for all included zone-hours.", "",
        f"- **{int(valid.sum()) * len(zones):,}** valid project zone-hours, including "
        f"**{len(zeros):,}** with zero recorded pickups. Of those zeros, "
        f"**{sum(row[4] for row in zeros):,}** met the sharp-drop rule.",
        f"- **{screened_hours * len(zones):,}** zone-hours had sufficient historical comparisons. "
        f"**{len(sharp):,}** met the sharp-drop rule, including "
        f"**{sum(bool(row[5]) for row in sharp):,}** overlapping a vendor flag in the same zone and hour.",
        f"- **{len(candidates):,}** flagged vendor-hours across "
        f"**{len({row[0] for row in candidates}):,}** distinct hours ({vendor_text}).", "",
        "## Screening rules", "",
        "Each hour uses the median of up to eight previous matching weekday and clock hours, with "
        "at least four available. A zone is flagged for a sharp drop if its typical count is at least "
        "10 and its current count is at most 25% of typical. A vendor flag requires a typical total of "
        "at least 40, at most 25% of typical volume, at most half its usual share, and peer vendors "
        "still at or above 60% of their combined typical volume. At least half of its active project "
        "zones must also drop to 25% or less. An active project zone typically has at least five "
        "pickups for that vendor, and at least five active zones are required.", "",
        "These are diagnostic flags. Holidays, weather and changes in vendor mix can shift volumes. "
        "The peer check can miss outages that affect multiple vendors, and small vendors may fall below "
        "the sample thresholds. Historical files alone cannot confirm a submission failure or recover "
        "the missing pickups. The audit flags are saved alongside the forecasting results.", "",
        "[Vendor flags](vendor_flags.csv) · [Zone zeros and sharp drops](zone_findings.csv) · "
        "[TLC data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf)",
    ]
    (output_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "vendor_reporting_audit")
    parser.add_argument("--download", action="store_true", help="Fetch missing TLC files through February 2026.")
    args = parser.parse_args()
    if args.download:
        download(args.data_dir, MONTHS)
    run(args.data_dir, args.output_dir)
