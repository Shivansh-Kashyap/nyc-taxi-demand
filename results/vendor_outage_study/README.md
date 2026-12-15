# Controlled vendor outage replay

Two independent scenarios remove all rows from either vendor 1 or vendor 2 for 2–5 p.m. New York time on eight preselected February 2026 dates (3, 5, 10, 12, 17, 19, 24 and 26). Training and June calibration precede the injections. The original February pickup counts supply the same outcome labels for all queues. Each queue has at most two slots per hour.

The vendor-aware policy receives flags recomputed on the degraded feed. It cannot see the injection schedule or original February counts. Vendor-hour detections must match the injected vendor and hour. Exposed forecast hours are those where at least one zone lost a count used by the existing policy: 1, 2, 24, 48 or 168 hours back with an on-time feed, and 168 hours back when late.

## Vendor 1

Removed **35,830** records from valid location IDs, including **19,290** in the 20 project zones. The detector flagged **24 of 24** injected vendor-hours. The guard switched **59** forecast hours and excluded **360** weekly candidates during February, including responses to any incidental vendor flags.

| Scope | Queue | Reviews | Busy caught | False alarms |
|---|---|---:|---:|---:|
| All February | Existing policy, original feed | 1,344 | 229 | 1,115 |
| All February | Existing fallback | 1,344 | 225 | 1,119 |
| All February | Vendor-aware fallback | 1,308 | 227 | 1,081 |
| Exposed hours | Existing policy, original feed | 118 | 10 | 108 |
| Exposed hours | Existing fallback | 118 | 6 | 112 |
| Exposed hours | Vendor-aware fallback | 82 | 8 | 74 |

## Vendor 2

Removed **131,164** records from valid location IDs, including **80,680** in the 20 project zones. The detector flagged **24 of 24** injected vendor-hours. The guard switched **59** forecast hours and excluded **360** weekly candidates during February, including responses to any incidental vendor flags.

| Scope | Queue | Reviews | Busy caught | False alarms |
|---|---|---:|---:|---:|
| All February | Existing policy, original feed | 1,344 | 229 | 1,115 |
| All February | Existing fallback | 1,344 | 224 | 1,120 |
| All February | Vendor-aware fallback | 1,308 | 227 | 1,081 |
| Exposed hours | Existing policy, original feed | 118 | 10 | 108 |
| Exposed hours | Existing fallback | 118 | 5 | 113 |
| Exposed hours | Vendor-aware fallback | 82 | 8 | 74 |

The injections remove all records for one vendor at a time. These scenarios test the two chosen vendor losses and schedule. They do not establish the rate or effect of actual reporting failures.

[Queue metrics](queue_metrics.csv) · [Injected vendor-hours](injected_hours.csv)
