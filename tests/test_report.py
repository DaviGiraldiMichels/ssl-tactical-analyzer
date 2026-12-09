import io
import tempfile
import unittest
from pathlib import Path

from src.analyzer import SSLMatchAnalyzer
from src.visualizer.report_pdf import TacticalPDFReportGenerator


class TestPDFReportGenerator(unittest.TestCase):
    def setUp(self):
        self.sample_log = "data/sample_matches/synthetic_match.log.gz"
        self.assertTrue(Path(self.sample_log).exists())

    def test_analyzer_generate_pdf_report_bytes(self):
        analyzer = SSLMatchAnalyzer(division="B")
        analyzer.analyze_log_file(self.sample_log)

        buf = io.BytesIO()
        pdf_bytes = analyzer.generate_pdf_report(buf)

        self.assertIsInstance(pdf_bytes, bytes)
        self.assertGreater(len(pdf_bytes), 2048)
        # PDF files always begin with the magic header '%PDF-'
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

    def test_analyzer_generate_pdf_report_to_file(self):
        analyzer = SSLMatchAnalyzer(division="B")
        analyzer.analyze_log_file(self.sample_log)

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            analyzer.generate_pdf_report(tmp_path)
            path_obj = Path(tmp_path)
            self.assertTrue(path_obj.exists())
            self.assertGreater(path_obj.stat().st_size, 2048)

            with open(tmp_path, "rb") as f:
                header = f.read(5)
            self.assertEqual(header, b"%PDF-")
        finally:
            Path(tmp_path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
