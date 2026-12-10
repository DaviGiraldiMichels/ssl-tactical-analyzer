import socket
import tempfile
import time
import unittest
from pathlib import Path

from src.parser.binary_reader import SSLLogReader
from src.web.server import MatchCache, RecorderManager


class TestWebBackend(unittest.TestCase):
    def test_match_cache_and_frame_generation(self):
        sample_log = "data/sample_matches/synthetic_match.log.gz"
        self.assertTrue(Path(sample_log).exists())

        cache = MatchCache()
        data = cache.get_or_parse(sample_log, max_fps=20)

        # 1. Metadata checks
        self.assertIn("metadata", data)
        meta = data["metadata"]
        self.assertEqual(meta["yellow_name"], "UDESC Robotics")
        self.assertEqual(meta["blue_name"], "ER-Force")
        self.assertGreater(meta["duration_sec"], 0)
        self.assertGreater(len(data["frames"]), 0)

        # 2. KPI checks
        self.assertIn("kpis", data)
        kpis = data["kpis"]
        self.assertIn("possession_y", kpis)
        self.assertIn("passes_y_total", kpis)
        self.assertIn("xg_y", kpis)
        self.assertIn("saves_b", kpis)

        # 3. Frames structure check
        first_frame = data["frames"][0]
        self.assertIn("t", first_frame)
        self.assertIn("ball", first_frame)
        self.assertIn("y", first_frame)
        self.assertIn("b", first_frame)

        # 4. Events check
        self.assertIn("events", data)
        self.assertGreater(len(data["events"]), 0)

        # 5. Transitions, Pitch Control & Summary KPI checks
        self.assertIn("pitch_ctrl_y", kpis)
        self.assertIn("pitch_ctrl_b", kpis)
        self.assertIn("transitions", data)
        self.assertIn("yellow", data["transitions"])
        self.assertIn("blue", data["transitions"])
        self.assertIn("summary", data)
        self.assertIn("yellow", data["summary"])

    def test_recorder_manager_start_status_stop(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = RecorderManager(base_dir=Path(tmpdir))
            st_init = mgr.status()
            self.assertFalse(st_init["is_recording"])

            st_start = mgr.start(
                filename="web_test_match",
                vision_ip="127.0.0.1",
                vision_port=19223,
                referee_ip="127.0.0.1",
                referee_port=19224,
            )
            self.assertTrue(st_start["is_recording"])
            self.assertEqual(st_start["name"], "web_test_match.log.gz")

            # Send 1 UDP vision packet
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.sendto(b"web_recorder_payload", ("127.0.0.1", 19223))
            sock.close()
            time.sleep(0.25)

            st_mid = mgr.status()
            self.assertTrue(st_mid["is_recording"])
            self.assertGreaterEqual(st_mid["vision_packets"], 1)

            stop_res = mgr.stop()
            self.assertTrue(stop_res["stopped"])
            self.assertGreaterEqual(stop_res["vision_packets"], 1)

            saved_file = Path(tmpdir) / stop_res["path"]
            self.assertTrue(saved_file.exists())
            records = list(SSLLogReader(str(saved_file)).read_records())
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].payload, b"web_recorder_payload")


if __name__ == "__main__":
    unittest.main()
