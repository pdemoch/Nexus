from unittest import TestCase

from worker import quality


class Quality(TestCase):
    def test_empty(self):
        with self.assertRaisesRegex(ValueError, "Vazio bloqueado"):
            quality({"rows_count": 1, "fields": ["id"]}, 0, [])
        self.assertIsNone(quality(None, 0, []))

    def test_changes(self):
        old = {"rows_count": 10, "fields": ["id"]}
        self.assertIsNone(quality(old, 5, ["id"]))
        self.assertIn("Queda", quality(old, 4, ["id"]))
        self.assertIn("Colunas", quality(old, 10, ["id", "value"]))
