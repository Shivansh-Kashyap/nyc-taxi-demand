# Vendor reporting audit

January 2025 through February 2026, using the forecast's 20 zones and local clock hours. Vendor totals include all pickup location IDs 1–263. The skipped and repeated 2025 daylight-saving hours are omitted. Vendor counts reconcile exactly to the forecast panel for all included zone-hours.

- **203,480** valid project zone-hours, including **937** with zero recorded pickups. Of those zeros, **98** met the sharp-drop rule.
- **190,040** zone-hours had sufficient historical comparisons. **1,397** met the sharp-drop rule, including **0** overlapping a vendor flag in the same zone and hour.
- **7** flagged vendor-hours across **7** distinct hours (vendor 7: 7).

## Screening rules

Each hour uses the median of up to eight previous matching weekday and clock hours, with at least four available. A zone is flagged for a sharp drop if its typical count is at least 10 and its current count is at most 25% of typical. A vendor flag requires a typical total of at least 40, at most 25% of typical volume, at most half its usual share, and peer vendors still at or above 60% of their combined typical volume. At least half of its active project zones must also drop to 25% or less. An active project zone typically has at least five pickups for that vendor, and at least five active zones are required.

These are diagnostic flags. Holidays, weather and changes in vendor mix can shift volumes. The peer check can miss outages that affect multiple vendors, and small vendors may fall below the sample thresholds. Historical files alone cannot confirm a submission failure or recover the missing pickups. The audit flags are saved alongside the forecasting results.

[Vendor flags](vendor_flags.csv) · [Zone zeros and sharp drops](zone_findings.csv) · [TLC data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf)
