# Dispatch replay with reporting-quality flags

This reuses the January 2026 mixed-delay holdout. Both queues have at most two review slots per hour. The existing policy ranks by forecast probability when counts are on time and by the previous-week margin when they are late.

The vendor-aware rule also switches the entire hourly queue to the previous-week margin when a vendor flag affects any pickup-count input the on-time model would use. The whole hour switches so the queue ranks comparable scores. Whenever the vendor-aware rule uses the previous week, it skips zones with a flag on that reference hour. Flags use the completed bucket and earlier history. A flag on the target hour is available only afterward and is used only in the scoring sensitivity.

- Switched to the weekly ranking at **16** forecast hours.
- Omitted **42** zone-hour candidates with flagged weekly references.
- Changed selected zones at **17** hours.
- Sensitivity scoring omits **42** flagged January outcomes from both queues.

| Scoring slice | Policy | Zone-hours | Scored reviews | Busy caught | False alarms |
|---|---|---:|---:|---:|---:|
| All recorded outcomes | Existing fallback | 14,880 | 1,488 | 273 | 1,215 |
| All recorded outcomes | Vendor-aware fallback | 14,880 | 1,488 | 270 | 1,218 |
| All, excluding flagged outcomes | Existing fallback | 14,838 | 1,484 | 272 | 1,212 |
| All, excluding flagged outcomes | Vendor-aware fallback | 14,838 | 1,485 | 270 | 1,215 |
| Changed queues, recorded outcomes | Existing fallback | 340 | 34 | 3 | 31 |
| Changed queues, recorded outcomes | Vendor-aware fallback | 340 | 34 | 0 | 34 |
| Changed queues, excluding flagged outcomes | Existing fallback | 329 | 32 | 2 | 30 |
| Changed queues, excluding flagged outcomes | Vendor-aware fallback | 329 | 33 | 0 | 33 |

These flags are suspected vendor drops. The archived data have no independent outage labels, and the comparison involves few affected hours. Simulated outages on otherwise usable records can test whether the policy helps when pickups really are removed.

[Replay metrics](replay_metrics.csv) · [Queues at affected hours](changed_hours.csv)
