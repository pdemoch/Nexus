from unittest import TestCase
from unittest.mock import Mock

from relationships import hierarchy


class HierarchyTests(TestCase):
    def inspect(self, edges):
        db = Mock()
        db.execute.return_value.fetchall.return_value = [
            (None, *edge) for edge in edges
        ]
        return hierarchy(db)

    def test_shared_subassembly_and_branch_boundaries(self):
        result = self.inspect(
            [(1, "A", "B"), (1, "C", "B"), (1, "B", "D"), (2, "D", "A")]
        )
        self.assertEqual(result["depth"], 2)
        self.assertEqual(result["intermediate"], 1)
        self.assertEqual(result["cycles"], 0)

    def test_cycle_has_no_finite_depth(self):
        result = self.inspect([(1, "A", "B"), (1, "B", "A")])
        self.assertIsNone(result["depth"])
        self.assertGreater(result["cycles"], 0)

    def test_deep_chain(self):
        result = self.inspect([(1, i, i + 1) for i in range(1, 1501)])
        self.assertEqual(result["depth"], 1500)
