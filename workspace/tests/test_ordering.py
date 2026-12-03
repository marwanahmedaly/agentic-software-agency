import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402


class OrderingTests(SQLTestCase):
    def setUp(self):
        super().setUp()
        self.load_emp()

    def test_ORD_01_null_is_smallest(self):
        """R-ORD-01, R-ORD-02 / AC-ORD-01."""
        self.check("SELECT name FROM emp ORDER BY sal", [("cy",), ("di",), ("ann",), ("bob",)])
        self.check("SELECT name FROM emp ORDER BY sal DESC", [("bob",), ("ann",), ("di",), ("cy",)])
        self.check("SELECT name FROM emp ORDER BY sal ASC", [("cy",), ("di",), ("ann",), ("bob",)])

    def test_ORD_02_stability_asc_and_desc(self):
        """R-ORD-03 / AC-ORD-02: dept_id = 1, 1, 2, NULL."""
        self.check("SELECT name FROM emp ORDER BY dept_id", [("di",), ("ann",), ("bob",), ("cy",)])
        self.check("SELECT name FROM emp ORDER BY dept_id DESC", [("cy",), ("ann",), ("bob",), ("di",)])

    def test_ORD_02b_stability_on_many_ties(self):
        """R-ORD-03: k = 1,0,1,0,1 with payload v = 1..5."""
        self.ok("CREATE TABLE t (k INT, v INT)")
        self.ok("INSERT INTO t VALUES (1,1),(0,2),(1,3),(0,4),(1,5)")
        self.check("SELECT v FROM t ORDER BY k", [(2,), (4,), (1,), (3,), (5,)])
        self.check("SELECT v FROM t ORDER BY k DESC", [(1,), (3,), (5,), (2,), (4,)])

    def test_ORD_03_alias_and_ordinal(self):
        """R-ORD-01 / AC-ORD-03."""
        self.check("SELECT name, sal * 2 AS dbl FROM emp WHERE sal IS NOT NULL ORDER BY dbl DESC",
                   [("bob", 400), ("ann", 200), ("di", 100)])
        self.check("SELECT name, sal * 2 AS dbl FROM emp WHERE sal IS NOT NULL ORDER BY 2",
                   [("di", 100), ("ann", 200), ("bob", 400)])
        # names descending: di > bob > ann
        self.check("SELECT name, sal * 2 AS dbl FROM emp WHERE sal IS NOT NULL ORDER BY 1 DESC",
                   [("di", 100), ("bob", 400), ("ann", 200)])
        self.check("SELECT name FROM emp ORDER BY 1 DESC", [("di",), ("cy",), ("bob",), ("ann",)])

    def test_ORD_03b_ordinal_refers_to_select_list_not_table(self):
        """R-ORD-01: ORDER BY 1 is the first SELECT item (name), not the first table column (id)."""
        self.check("SELECT name, id FROM emp ORDER BY 1 DESC", [("di", 4), ("cy", 3), ("bob", 2), ("ann", 1)])
        self.check("SELECT sal, id FROM emp ORDER BY 2 DESC", [(50, 4), (None, 3), (200, 2), (100, 1)])

    def test_ORD_04_multi_key_and_expression_keys(self):
        """R-ORD-01 / AC-ORD-04."""
        self.check("SELECT name FROM emp ORDER BY dept_id DESC, name DESC", [("cy",), ("bob",), ("ann",), ("di",)])
        self.check("SELECT name FROM emp ORDER BY dept_id, name DESC", [("di",), ("bob",), ("ann",), ("cy",)])
        self.check("SELECT name FROM emp ORDER BY sal * -1", [("cy",), ("bob",), ("ann",), ("di",)])
        self.check("SELECT name FROM emp ORDER BY sal IS NULL, id", [("ann",), ("bob",), ("di",), ("cy",)])

    def test_ORD_04b_first_key_dominates_second(self):
        """R-ORD-01: later keys only break ties."""
        self.check("SELECT id FROM emp ORDER BY dept_id ASC, id DESC", [(4,), (2,), (1,), (3,)])
        self.check("SELECT id FROM emp ORDER BY dept_id DESC, id ASC", [(3,), (1,), (2,), (4,)])

    def test_ORD_05_order_by_unselected_column(self):
        """R-ORD-04 / AC-ORD-05."""
        self.check("SELECT name FROM emp ORDER BY id DESC", [("di",), ("cy",), ("bob",), ("ann",)])
        self.check("SELECT name FROM emp ORDER BY sal DESC, id", [("bob",), ("ann",), ("di",), ("cy",)])

    def test_ORD_06_aggregate_queries(self):
        """R-ORD-05 / AC-ORD-06."""
        self.check("SELECT dept_id FROM emp GROUP BY dept_id ORDER BY COUNT(*) DESC, dept_id", [(1,), (None,), (2,)])
        self.check("SELECT dept_id, SUM(sal) AS s FROM emp GROUP BY dept_id ORDER BY s", [(2, None), (None, 50), (1, 300)])
        self.check("SELECT dept_id, SUM(sal) AS s FROM emp GROUP BY dept_id ORDER BY 2 DESC", [(1, 300), (None, 50), (2, None)])

    def test_ORD_06b_group_key_expression_ordering(self):
        """R-ORD-05: order by group key ascending puts NULL first."""
        self.check("SELECT dept_id, COUNT(*) FROM emp GROUP BY dept_id ORDER BY dept_id", [(None, 1), (1, 2), (2, 1)])
        self.check("SELECT dept_id, COUNT(*) FROM emp GROUP BY dept_id ORDER BY dept_id DESC", [(2, 1), (1, 2), (None, 1)])

    def test_ORD_07_valid_one_based_ordinals(self):
        """R-ORD-01: 1-based ordinals address the select list (error behaviour of bad ordinals is unspecified, untested)."""
        self.check("SELECT id, name FROM emp ORDER BY 2", [(1, "ann"), (2, "bob"), (3, "cy"), (4, "di")])
        # ordinal 1 = name, ordinal 2 = id; ordering by name DESC gives di, cy, bob, ann
        self.check("SELECT name, id FROM emp ORDER BY 1 DESC", [("di", 4), ("cy", 3), ("bob", 2), ("ann", 1)])
        self.check("SELECT name, id FROM emp ORDER BY 2 DESC", [("di", 4), ("cy", 3), ("bob", 2), ("ann", 1)])
        self.check("SELECT dept_id, id FROM emp ORDER BY 1, 2 DESC", [(None, 4), (1, 2), (1, 1), (2, 3)])

    def test_ORD_08_empty_and_single_row(self):
        """R-ORD-03 / AC-ORD-08."""
        self.ok("CREATE TABLE em (a INT)")
        self.check("SELECT a FROM em ORDER BY a", [])
        self.ok("CREATE TABLE one (a INT)")
        self.ok("INSERT INTO one VALUES (5)")
        self.check("SELECT a FROM one ORDER BY a DESC", [(5,)])

    def test_ORD_09_text_with_nulls_and_ties(self):
        """R-ORD-02 / AC-ORD-09."""
        self.ok("CREATE TABLE tx (s TEXT)")
        self.ok("INSERT INTO tx VALUES ('b'),(NULL),('a'),('b')")
        self.check("SELECT s FROM tx ORDER BY s", [(None,), ("a",), ("b",), ("b",)])
        self.check("SELECT s FROM tx ORDER BY s DESC", [("b",), ("b",), ("a",), (None,)])

    def test_ORD_10_negative_numbers_and_mixed_int_real(self):
        """R-ORD-01: numeric (not lexical) order; ints and reals interleave."""
        self.ok("CREATE TABLE n (v REAL)")
        self.ok("INSERT INTO n VALUES (10),(-2),(2.5),(0),(-0.5),(NULL),(9)")
        self.check("SELECT v FROM n ORDER BY v", [(None,), (-2.0,), (-0.5,), (0.0,), (2.5,), (9.0,), (10.0,)])
        self.check("SELECT v FROM n ORDER BY v DESC", [(10.0,), (9.0,), (2.5,), (0.0,), (-0.5,), (-2.0,), (None,)])

    def test_ORD_11_bool_ordering_false_before_true(self):
        """R-EXPR-07, R-ORD-01: FALSE < TRUE, NULL smallest."""
        self.ok("CREATE TABLE b (k INT, f BOOL)")
        self.ok("INSERT INTO b VALUES (1,TRUE),(2,FALSE),(3,NULL),(4,TRUE),(5,FALSE)")
        self.check("SELECT k FROM b ORDER BY f", [(3,), (2,), (5,), (1,), (4,)])
        self.check("SELECT k FROM b ORDER BY f DESC", [(1,), (4,), (2,), (5,), (3,)])

    def test_ORD_12_distinct_with_order_by(self):
        """R-SEL-04, R-ORD-01."""
        self.check("SELECT DISTINCT dept_id FROM emp ORDER BY dept_id", [(None,), (1,), (2,)])
        self.check("SELECT DISTINCT dept_id AS d FROM emp ORDER BY d DESC", [(2,), (1,), (None,)])

    def test_ORD_13_order_by_with_where_and_limit(self):
        """R-SEL-08."""
        self.check("SELECT name FROM emp WHERE sal IS NOT NULL ORDER BY sal DESC LIMIT 2", [("bob",), ("ann",)])
        self.check("SELECT name FROM emp ORDER BY sal LIMIT 1", [("cy",)])
        self.check("SELECT name FROM emp ORDER BY sal DESC LIMIT 1", [("bob",)])

    def test_ORD_14_text_order_is_case_sensitive_codepoint_for_ascii_lowercase(self):
        """R-EXPR-07 TEXT comparison; only lowercase ASCII used (A13)."""
        self.ok("CREATE TABLE w (s TEXT)")
        self.ok("INSERT INTO w VALUES ('b'),('ab'),('a'),(''),('abc'),('ba')")
        self.check("SELECT s FROM w ORDER BY s", [("",), ("a",), ("ab",), ("abc",), ("b",), ("ba",)])

    def test_ORD_P1_random_sorted_stable_and_null_first(self):
        """Property (seed 41): ORDER BY v, id is a stable sort with NULL smallest; DESC reverses keys, keeps ties."""
        rnd = random.Random(41)
        self.ok("CREATE TABLE r (id INT, v INT)")
        data = []
        for i in range(60):
            v = rnd.choice([None, -2, -1, 0, 1, 2, 3])
            data.append((i, v))
            self.ok("INSERT INTO r VALUES (%d, %s)" % (i, "NULL" if v is None else v))
        key = lambda row: (row[1] is not None, row[1] if row[1] is not None else 0)  # noqa: E731
        asc = sorted(data, key=key)                      # Python sort is stable
        desc = sorted(data, key=key, reverse=True)       # reverse=True keeps ties in input order
        self.check("SELECT id, v FROM r ORDER BY v", asc)
        self.check("SELECT id, v FROM r ORDER BY v DESC", desc)
        res = self.db.execute("SELECT v FROM r ORDER BY v").rows
        nulls = sum(1 for _i, v in data if v is None)
        self.assertTrue(all(r[0] is None for r in res[:nulls]))
        self.assertTrue(all(r[0] is not None for r in res[nulls:]))


if __name__ == "__main__":
    unittest.main()
