"""Regression checks for data gaps, historical features, and dispatch edge cases."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from baseline_study import same_hour_median, trailing_mean
from dispatch_alert_study import evaluate_alerts
from dispatch_cooldown_study import EPISODE_FIELDS, evaluate_episodes, write_results
from dispatch_latency_replay import forecast_scores
from dispatch_queue_study import queue_positions
from forecast import calibration_radius, load_counts, score_rows, write_outputs


class DataRegressionTests(unittest.TestCase):
    def test_missing_month_rejected_before_opening_files(self):
        with self.assertRaisesRegex(ValueError, "consecutive"):
            load_counts(Path("unused"), ("01", "03"))

    def test_lag_helpers_reject_incomplete_history(self):
        counts = np.arange(1_000).reshape(-1, 1)
        zone = np.array([0])
        with self.assertRaisesRegex(ValueError, "four weeks"):
            same_hour_median(counts, np.array([200]), zone)
        with self.assertRaisesRegex(ValueError, "six hours"):
            trailing_mean(counts, np.array([2]), zone)
        np.testing.assert_array_equal(same_hour_median(counts, np.array([672]), zone), [252])
        np.testing.assert_array_equal(trailing_mean(counts, np.array([6]), zone), [2.5])

    def test_calibration_rejects_empty_residuals(self):
        with self.assertRaisesRegex(ValueError, "at least one residual"):
            calibration_radius(np.array([]))

    def test_zero_baseline_error_and_empty_slice_can_be_reported(self):
        times = np.array(["2025-04-01T10"], dtype="datetime64[h]")
        actual = baseline = np.array([0.])
        predicted = np.array([1.])
        zones = np.array([1])
        rows = score_rows(times, np.array([0]), actual, baseline, predicted, 1., zones, {})
        self.assertIsNone(rows[0]["mae_reduction_pct"])
        self.assertEqual(rows[2]["zone_hours"], 0)
        self.assertIsNone(rows[2]["interval_coverage_pct"])
        with TemporaryDirectory() as folder:
            output = Path(folder)
            write_outputs(output, rows, 1., times, zones, actual, baseline, predicted, {})
            report = (output / "README.md").read_text(encoding="utf-8")
            self.assertIn("| All zone-hours | 1 | 0.00 | 1.00 | — | 100.0% |", report)
            self.assertIn("| Weekend | 0 | — | — | — | — |", report)


class DispatchRegressionTests(unittest.TestCase):
    def test_empty_alert_slice_has_undefined_rates(self):
        empty = np.array([], dtype=bool)
        row = evaluate_alerts(empty, empty)
        self.assertEqual((row["alerts"], row["busy_zone_hours"]), (0, 0))
        for key in ("alert_rate_pct", "precision_pct", "recall_pct"):
            self.assertIsNone(row[key])

    def test_missing_scores_do_not_fill_slots_or_trigger_cooldown(self):
        times = np.repeat(np.array(["2026-02-01T00", "2026-02-01T01"], dtype="datetime64[h]"), 3)
        zones = np.tile([1, 2, 3], 2)
        scores = np.array([np.inf, np.nan, .5, .9, .8, 1.])
        positions = queue_positions(times, zones, scores, limit=2, cooldown_hours=1)
        np.testing.assert_array_equal(positions, [0, 0, 1, 1, 2, 0])

    def test_no_complete_episodes_writes_header_only_detail(self):
        times = np.array(["2026-02-01T00"], dtype="datetime64[h]")
        zones = np.array([1])
        busy = np.array([False])
        queues = {"Rule": np.array([1])}
        rows, detail = evaluate_episodes(times, zones, busy, queues)
        self.assertEqual(rows[0]["false_alarms"], 1)
        self.assertEqual(detail, [])
        with TemporaryDirectory() as folder:
            output = Path(folder)
            write_results(output, rows, detail, times, zones, busy, queues)
            with (output / "episode_reviews.csv").open(newline="", encoding="utf-8") as stream:
                self.assertEqual(list(csv.reader(stream)), [list(EPISODE_FIELDS)])

    def test_short_replay_skips_delay_models_with_no_target_hours(self):
        times = np.array(["2025-01-08T01", "2025-06-01T01", "2025-06-01T17", "2026-01-01T01"],
                         dtype="datetime64[h]")
        examples = times, np.zeros(4, dtype=int), np.zeros((4, 1)), np.ones(4), np.ones(4)
        with (patch("dispatch_latency_replay.busy_thresholds", return_value=np.ones((24, 1))),
              patch("dispatch_latency_replay.make_examples", return_value=examples),
              patch("dispatch_latency_replay.fit_model") as fit):
            fit.return_value.predict.side_effect = lambda features: np.ones(len(features))
            _, _, delays, _, _, scores = forecast_scores(
                np.array([]), np.array([]), np.array([1]),
                np.datetime64("2026-01-01T01"), np.datetime64("2026-01-01T02")
            )
        fit.assert_called_once()
        np.testing.assert_array_equal(delays, [0])
        np.testing.assert_array_equal(scores, [0])
