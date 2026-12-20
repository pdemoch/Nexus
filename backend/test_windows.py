import gzip
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from catalog import BEGIN, ZONE, plan, window
from worker import validate


class Windows(TestCase):
    def test_schedule(self):
        for hour, expanded, kind, first in [
            (2, False, "rolling", date(2026, 9, 1)),
            (3, False, "daily", date(2025, 12, 1)),
            (4, True, "rolling", date(2026, 9, 1)),
        ]:
            stamp = datetime(2026, 12, 19, hour, tzinfo=ZONE)
            self.assertEqual(window(stamp, expanded), (kind, first))
        sunday = datetime(2026, 12, 20, 6, tzinfo=timezone.utc)
        self.assertEqual(window(sunday, False), ("weekly", BEGIN))
        self.assertEqual(window(sunday, True), ("rolling", date(2026, 9, 1)))

    def test_old_sale_and_snapshots(self):
        day = datetime(2026, 12, 19, 3, tzinfo=ZONE)
        tasks = list(plan(window(day, False)[1], day.date()))
        self.assertIn((150, "2026-02-01"), tasks)
        self.assertEqual(tasks.count((624, "snapshot")), 1)
        self.assertEqual(len(tasks), len(set(tasks)))

    def test_valid_empty_only(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "payload"
            path.write_bytes(gzip.compress(b" [] "))
            for report in (150, 619, 630, 152, 624):
                self.assertEqual(validate(report, path), (0, []))
            for invalid in (b"", b"null", b"{}"):
                path.write_bytes(gzip.compress(invalid))
                with self.assertRaises(ValueError):
                    validate(150, path)
