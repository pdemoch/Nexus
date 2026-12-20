from unittest import TestCase

from dispatcher import group, rank


class Dispatch(TestCase):
    def test_interleave(self):
        ready = {i: [(j, i) for j in range(27)] for i in range(17)}
        order = rank(ready, [], {}, 27)
        self.assertEqual(len(set(order[:17])), 17)

    def test_tail(self):
        self.assertEqual(group(619, "2024-02-29"), "closing")
        self.assertEqual(group(619, "2024-02-28"), 619)
        ready = {"closing": [(1, 1)], 619: [(2, 2)]}
        self.assertEqual(rank(ready, ["closing"] * 6, {}, 2), [2, 1])

    def test_response_time(self):
        ready = {i: [(j, i) for j in range(10)] for i in (150, 595)}
        order = rank(ready, [], {150: [2], 595: [20]}, 9)
        self.assertEqual(order.count(595), 6)
