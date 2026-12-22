from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zoneinfo import ZoneInfo
import runpy

timeline = runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/timeline.py"))["timeline"]


class TimelineTest(TestCase):
    def test_interleaved_faces(self):
        with TemporaryDirectory() as folder:
            a, b = [Path(folder)/name for name in ("A.TXT", "B.TXT")]
            a.write_text("WR1 1700000000 timer 0\nWR1 1700000300 timer 0\nWR1 1700000300 reply.get -2\n")
            b.write_text("unrelated\nWR1 1700000020 timer 0\nWR1 1700000022 shown 1\nWR1 1700000023 unknown 0\n")
            rows = list(timeline([a,b], ZoneInfo("Asia/Taipei")))
            self.assertEqual(len(rows), 5)
            self.assertIn("+08:00  B  timer 0", rows[1])
            self.assertTrue(rows[3].endswith("interval=300s"))
            self.assertTrue(rows[4].endswith("reply.get -2"))
