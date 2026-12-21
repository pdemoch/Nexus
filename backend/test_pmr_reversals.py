"""Contract tests for SE5 reversals. No writes to the published ledger."""

import unittest

import duckdb
from finance_gold import link_reversals, original_receipts


class Comparison(unittest.TestCase):
    def test_original_weights(self):
        with duckdb.connect() as db:
            db.execute("""
                create table base as select *, 'NF' especie, '01' filial,'2' serie,
                    '42' documento, '' parcela, 'A' fornecedor_se5, '01' loja, 10 data_nf_comparativo
                from (values (1,'VL',100,5,9,1), (2,'ES',100,0,14,1),
                             (3,'DC',5,0,12,1), (4,'CP',20,0,13,2),
                             (5,'VL',10,10,13,3), (6,'DC',5,0,14,4))
                t(rid,tipo,valor,desconto_informado,dia,sequencia)
            """)
            original_receipts(db)
            self.assertEqual(db.sql("select * from original_receipts order by rid").fetchall(),
                             [(1, 95, 0), (4, 20, 3), (6, 5, 4)])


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
