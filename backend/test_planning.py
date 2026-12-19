import unittest
from io import BytesIO
from unittest.mock import patch

from main import template
from planning import quantity
from sources import gobi, workbook


class PlanningTests(unittest.TestCase):
    def test_template(self):
        rows, products = workbook(template().body, 2027)
        self.assertEqual(len(products), 3)
        self.assertEqual(len(rows), 39)
        self.assertEqual(rows[0], ("150", "2026-01", "EX-1", 100))

    def test_invalid(self):
        for q in [None, -1, "NaN", "Infinity", ""]:
            with self.assertRaises(ValueError):
                quantity(q)

    @patch.dict("os.environ", GOBI_API_URL="https://example.invalid", GOBI_TOKEN="test")
    @patch("sources.urllib.request.urlopen")
    def test_site(self, request):
        request.side_effect = [
            BytesIO(
                (
                    "["
                    + f'{{"produto":"A","qtd":2,"data_emissao":"202602{i:02d}"}}'
                    + "]"
                ).encode()
            )
            for i in range(1, 29)
        ]
        rows, _ = gobi(629, 2027, 2)
        self.assertEqual(rows, [("629", "2026-02", "A", 56)])
        self.assertEqual(request.call_count, 28)
