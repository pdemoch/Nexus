from unittest import TestCase

from audit import compare, replay


class Audit(TestCase):
    def test_replace(self):
        diff = compare(
            {"a": "v1", "b": "keep"}, {"a": "v2", "b": "keep", "c": "today"}, {"a", "c"}
        )
        self.assertEqual(diff["substituidas"], 1)
        self.assertEqual(diff["novas"], 1)
        self.assertEqual(sum(diff.values()), 2)

    def test_faults(self):
        diff = compare(
            {"a": "old", "b": "old", "c": "keep"},
            {"a": "old", "b": "new", "d": "extra"},
            {"a"},
        )
        for key in (
            "perdidas",
            "sem_substituicao",
            "alteradas_fora_da_janela",
            "novas_inesperadas",
        ):
            self.assertEqual(diff[key], 1)

    def test_replay(self):
        tasks = [{"started": i, "seconds": s} for i, s in enumerate([10, 3, 5])]
        self.assertEqual(replay(tasks, 2), 10)
        self.assertEqual(replay(tasks, 1), 18)
