import unittest
from datetime import date, datetime, timezone

from catalog import BEGIN, key, params, plan, start


class Contracts(unittest.TestCase):
    def test_history(self):
        tasks = list(plan(BEGIN, date(2026, 12, 19)))
        self.assertEqual(len(tasks), 19690)
        self.assertEqual(len(set(tasks)), 19690)
        for r, d in tasks:
            if r == 630:
                self.assertTrue(d.endswith("-01"))
                self.assertEqual(params(r, d)["end_date"], d)

    def test_refresh(self):
        today = date(2026, 12, 19)
        self.assertEqual(len(list(plan(start(today), today))), 1001)
        self.assertEqual(start(date(2027, 1, 1)), date(2026, 10, 1))

    def test_snapshots(self):
        for report in (591, 624, 625):
            self.assertEqual(
                key(
                    report,
                    "snapshot",
                    datetime(2026, 12, 20, 2, 59, tzinfo=timezone.utc),
                ),
                "2026-12-19",
            )
            self.assertEqual(
                key(report, "snapshot", datetime(2026, 12, 20, 3, tzinfo=timezone.utc)),
                "2026-12-20",
            )
            self.assertNotIn("start_date", params(report, "snapshot"))
        self.assertEqual(key(152, "snapshot", None), "current")
