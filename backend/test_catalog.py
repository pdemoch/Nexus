import unittest
from datetime import date, datetime, timezone

from catalog import BEGIN, key, params, plan, start


class Contracts(unittest.TestCase):
    def test_monthly_reextract(self):
        for period in ("2026-11", "2026-11-01", "2026-11-30"):
            query = params(630, period)
            self.assertEqual(query["start_date"], "2026-11-01")
            self.assertEqual(query["end_date"], "2026-11-01")

    def test_parallel(self):
        for length in range(1, 100):
            last = date.fromordinal(BEGIN.toordinal() + length - 1)
            tasks = list(plan(BEGIN, last))
            self.assertEqual(len(tasks), len(set(tasks)))
            self.assertEqual({r for r, _ in tasks[:17]}, {r for r, _ in tasks})
            self.assertEqual(sum(r == 150 for r, _ in tasks), length)
        self.assertEqual(
            [p for r, p in list(plan(BEGIN, date(2021, 1, 9)))[:32] if r == 150],
            ["2021-01-01", "2021-01-04", "2021-01-09"],
        )

    def test_history(self):
        tasks = list(plan(BEGIN, date(2026, 12, 19)))
        self.assertEqual(len(tasks), 17582)
        self.assertEqual(len(set(tasks)), 17582)
        for r, d in tasks:
            if r == 630:
                self.assertTrue(d.endswith("-01"))
                self.assertEqual(params(r, d)["end_date"], d)

    def test_closing(self):
        dates = [p for r, p in plan(date(2024, 1, 1), date(2024, 3, 30)) if r == 619]
        self.assertEqual(dates, ["2024-02-29", "2024-01-31"])
        for d in dates:
            self.assertEqual(params(619, d)["start_date"], d)
            self.assertEqual(params(619, d)["end_date"], d)

    def test_refresh(self):
        today = date(2026, 12, 19)
        self.assertEqual(len(list(plan(start(today), today))), 894)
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

    def test_daily_snapshots_have_one_task_per_cycle(self):
        reports = {
            591: ("Estrutura", "daily"),
            624: ("Lotes", "daily"),
            625: ("Custo", "daily"),
        }
        self.assertEqual(
            list(plan(date(2026, 9, 1), date(2026, 12, 22), reports)),
            [(591, "snapshot"), (624, "snapshot"), (625, "snapshot")],
        )
