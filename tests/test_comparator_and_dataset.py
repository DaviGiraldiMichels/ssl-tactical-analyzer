import csv
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from src.analyzer import SSLMatchAnalyzer
from src.comparator import compare_match_summaries, format_comparison_table


class TestDatasetExporterAndComparator(unittest.TestCase):
    def setUp(self):
        self.sample_log = "data/sample_matches/synthetic_match.log.gz"
        self.assertTrue(Path(self.sample_log).exists())

    def test_export_structured_dataset_directory(self):
        analyzer = SSLMatchAnalyzer(division="B")
        analyzer.analyze_log_file(self.sample_log)

        with tempfile.TemporaryDirectory() as tmpdir:
            info = analyzer.export_structured_dataset(tmpdir)
            self.assertGreater(info["total_frames"], 0)

            frames_path = Path(info["frames_csv"])
            robots_path = Path(info["robots_csv"])
            events_path = Path(info["events_csv"])
            summary_path = Path(info["summary_json"])

            self.assertTrue(frames_path.exists())
            self.assertTrue(robots_path.exists())
            self.assertTrue(events_path.exists())
            self.assertTrue(summary_path.exists())

            with open(frames_path, "r", encoding="utf-8") as f:
                frame_rows = list(csv.DictReader(f))
            self.assertEqual(len(frame_rows), info["total_frames"])
            self.assertIn("ball_x", frame_rows[0])
            self.assertIn("in_play", frame_rows[0])

            with open(robots_path, "r", encoding="utf-8") as f:
                robot_rows = list(csv.DictReader(f))
            self.assertGreater(len(robot_rows), 0)
            self.assertIn("omega_rads", robot_rows[0])

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertIn("yellow", summary)
            self.assertIn("blue", summary)
            self.assertIn("pitch_control_pct", summary["yellow"])

    def test_export_dataset_zip_bytes(self):
        analyzer = SSLMatchAnalyzer(division="B")
        analyzer.analyze_log_file(self.sample_log)

        zip_bytes = analyzer.export_dataset_zip()
        self.assertGreater(len(zip_bytes), 1024)

        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = set(zf.namelist())
            self.assertEqual(names, {"frames.csv", "robots.csv", "events.csv", "summary.json"})

    def test_compare_match_summaries_and_formatting(self):
        summary_a = {
            "match_name": "match_a.log.gz",
            "division": "B",
            "duration_sec": 60.0,
            "yellow": {
                "name": "Baseline STP",
                "possession_pct": 42.0,
                "pass_accuracy_pct": 55.0,
                "avg_recovery_time_sec": 6.5,
                "xg": 0.45,
            },
            "blue": {"name": "Opp", "possession_pct": 58.0},
        }
        summary_b = {
            "match_name": "match_b.log.gz",
            "division": "B",
            "duration_sec": 62.0,
            "yellow": {
                "name": "RL Strategy",
                "possession_pct": 54.5,
                "pass_accuracy_pct": 70.0,
                "avg_recovery_time_sec": 3.0,
                "xg": 1.15,
            },
            "blue": {"name": "Opp", "possession_pct": 45.5},
        }

        comp = compare_match_summaries(summary_a, summary_b, team_focus="yellow")
        self.assertEqual(comp["team_focus"], "yellow")

        by_key = {m["key"]: m for m in comp["metrics"]}
        self.assertAlmostEqual(by_key["possession_pct"]["delta"], 12.5, places=2)
        self.assertEqual(by_key["possession_pct"]["trend"], "improved")
        # Lower recovery time is better
        self.assertAlmostEqual(by_key["avg_recovery_time_sec"]["delta"], -3.5, places=2)
        self.assertEqual(by_key["avg_recovery_time_sec"]["trend"], "improved")

        table_text = format_comparison_table(comp)
        self.assertIn("COMPARADOR TÁTICO MULTI-PARTIDAS", table_text)
        self.assertIn("match_a.log.gz", table_text)
        self.assertIn("match_b.log.gz", table_text)


if __name__ == "__main__":
    unittest.main()
