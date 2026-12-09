import csv
import tempfile
import unittest
from pathlib import Path

from src.validation import (
    benchmark_log_file,
    evaluate_ground_truth_suite,
    export_validation_reports,
)


class TestExperimentalValidation(unittest.TestCase):
    def setUp(self):
        self.sample_log = "data/sample_matches/synthetic_match.log.gz"
        self.assertTrue(Path(self.sample_log).exists())

    def test_benchmark_log_file_metrics(self):
        res = benchmark_log_file(self.sample_log, division="B")
        self.assertEqual(res.log_name, "synthetic_match.log.gz")
        self.assertGreater(res.total_snapshots, 0)
        self.assertGreater(res.total_time_sec, 0.0)
        self.assertGreater(res.throughput_fps, 100.0)
        self.assertGreater(res.realtime_speedup, 1.0)

    def test_ground_truth_event_detection_accuracy(self):
        gt = evaluate_ground_truth_suite()
        self.assertGreater(gt["total_snapshots"], 500)
        self.assertGreater(gt["ground_truth_count"], 5)
        overall = gt["overall"]
        self.assertGreaterEqual(overall["precision"], 0.75)
        self.assertGreaterEqual(overall["recall"], 0.75)
        self.assertGreaterEqual(overall["f1_score"], 0.75)

    def test_export_validation_reports_files(self):
        res = benchmark_log_file(self.sample_log, division="B")
        gt = evaluate_ground_truth_suite()

        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = Path(tmpdir) / "bench.md"
            csv_path = Path(tmpdir) / "bench.csv"
            export_validation_reports([res], gt, str(md_path), str(csv_path))

            self.assertTrue(md_path.exists())
            self.assertTrue(csv_path.exists())

            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("Benchmark de Throughput", md_text)
            self.assertIn("Ground Truth", md_text)

            with open(csv_path, "r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["log_name"], "synthetic_match.log.gz")


if __name__ == "__main__":
    unittest.main()
