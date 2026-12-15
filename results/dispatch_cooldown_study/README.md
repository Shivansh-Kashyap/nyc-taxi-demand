# Repeat alerts and busy pickup episodes

An episode is an uninterrupted run of one or more busy hours in the same taxi zone. A busy hour exceeds the June pickup threshold for its zone and clock hour. An episode is caught if the queue includes its zone during any of its busy hours. A first-hour catch means the alert was issued at the start of the episode's first busy hour, when that hour's count was still unknown.

All policies use the same January–February 2025 model, June calibration, and simulated feed delay schedule. They rank by estimated exceedance probability when the feed is on time and switch to last week's forecast margin when it is late. Each hour has two review slots. After sending a review, a one- or two-hour cooldown makes that zone ineligible for the next one or two hours, even if the alert later turns out to be false.

February 2026 is the holdout. January 31 warms up the queue. Episode scoring excludes runs that began before February or were still busy at the last February hour. Total reviews and false alarms cover all February hours.

| Policy | Reviews | False alarms | Episodes caught | First-hour catches | Repeat reviews in caught episodes |
|---|---:|---:|---:|---:|---:|
| No cooldown | 1,344 | 1,115 | 150 / 372 | 119 | 61 |
| 1-hour cooldown | 1,344 | 1,162 | 155 / 372 | 105 | 17 |
| 2-hour cooldown | 1,344 | 1,191 | 142 / 372 | 98 | 5 |

Time to first review is measured in hours from episode start. The median in the metrics CSV applies only to caught episodes. Reviews before an episode begins are outside this metric.

[Episode metrics](episode_metrics.csv) · [Per-episode results](episode_reviews.csv) · [Hourly review queue](review_queue.csv)
