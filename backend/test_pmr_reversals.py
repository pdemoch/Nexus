"""Contract tests for SE5 reversals. No writes to the published ledger."""

import unittest

import duckdb
from finance_gold import link_reversals


class Reversals(unittest.TestCase):
    def setUp(self):
        self.db = duckdb.connect()
        self.addCleanup(self.db.close)
        self.db.execute("""
            create table base(rid int, chave varchar, sequencia varchar, valor int,
                              dia int, rota varchar, tipo varchar, recpag varchar, banco varchar)
        """)

    def pairs(self, records):
        self.db.executemany("insert into base values (?,?,?,?,?,?,?,?,?)", records)
        link_reversals(self.db)
        return self.db.sql("select * from reversal_pairs order by 1").fetchall()

    def test_only_matched_adjustment(self):
        self.assertEqual(
            self.pairs(
                [
                    (1, "a", "01", 80, 1, "PMR", "VL", "R", "001"),
                    (2, "a", "02", 20, 2, "PMR", "CP", "R", ""),
                    (3, "a", "02", 20, 3, "PMR", "ES", "P", ""),
                    (4, "a", "03", 20, 3, "PMR", "CP", "R", ""),
                ]
            ),
            [(3, 2, "CP")],
        )

    def test_bank_and_title_must_match(self):
        self.assertEqual(
            self.pairs(
                [
                    (1, "a", "01", 80, 1, "PMR", "VL", "R", "001"),
                    (2, "a", "01", 80, 3, "PMR", "ES", "P", "002"),
                    (3, "b", "01", 80, 3, "PMR", "ES", "P", "001"),
                    (4, "a", "01", 80, 3, "PMR", "ES", "P", "001"),
                    (5, "a", "02", 20, 4, "PMR", "CP", "R", ""),
                    (6, "a", "02", 20, 3, "PMR", "ES", "P", ""),
                ]
            ),
            [(4, 1, "VL")],
        )

    def test_no_reuse_or_ambiguous_pair(self):
        self.assertEqual(
            self.pairs(
                [
                    (1, "a", "01", 20, 1, "PMR", "CP", "R", ""),
                    (2, "a", "01", 20, 2, "PMR", "ES", "P", ""),
                    (3, "a", "01", 20, 3, "PMR", "ES", "P", ""),
                    (4, "b", "01", 20, 1, "PMR", "BA", "R", ""),
                    (5, "b", "01", 20, 1, "PMR", "CP", "R", ""),
                    (6, "b", "01", 20, 4, "PMR", "ES", "P", ""),
                ]
            ),
            [],
        )
