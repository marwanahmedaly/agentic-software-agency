import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402


class JoinTests(SQLTestCase):
    def setUp(self):
        super().setUp()
        self.load_both()

    def test_JOIN_01_inner_join(self):
        """R-JOIN-01, R-JOIN-02 / AC-JOIN-01."""
        exp = [("ann", "eng"), ("bob", "eng"), ("cy", "ops")]
        self.check("SELECT emp.name, dept.dname FROM emp JOIN dept ON emp.dept_id = dept.id", exp, ["name", "dname"])
        self.check("SELECT emp.name, dept.dname FROM emp INNER JOIN dept ON emp.dept_id = dept.id", exp, ["name", "dname"])

    def test_JOIN_02_left_join(self):
        """R-JOIN-03, R-JOIN-04 / AC-JOIN-02."""
        exp = [("ann", "eng"), ("bob", "eng"), ("cy", "ops"), ("di", None)]
        self.check("SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id", exp)
        self.check("SELECT e.name, d.dname FROM emp e LEFT OUTER JOIN dept d ON e.dept_id = d.id", exp)

    def test_JOIN_03_left_join_duplicates_and_position(self):
        """R-JOIN-04 / AC-JOIN-03."""
        self.check("SELECT d.dname, e.name FROM dept d LEFT JOIN emp e ON d.id = e.dept_id",
                   [("eng", "ann"), ("eng", "bob"), ("ops", "cy"), ("hr", None)])

    def test_JOIN_04_on_vs_where_for_left_join(self):
        """R-JOIN-03 / AC-JOIN-04."""
        self.check("SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id AND d.dname = 'eng'",
                   [("ann", "eng"), ("bob", "eng"), ("cy", None), ("di", None)])
        self.check("SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id WHERE d.dname = 'eng'",
                   [("ann", "eng"), ("bob", "eng")])
        self.check("SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id WHERE d.dname IS NULL",
                   [("di", None)])

    def test_JOIN_05_aliases(self):
        """R-JOIN-05 / AC-JOIN-05."""
        self.err("SELECT emp.name FROM emp e JOIN dept d ON e.dept_id = d.id")
        self.err("SELECT * FROM emp JOIN emp ON emp.id = emp.id")
        self.check("SELECT a.name, b.name FROM emp a JOIN emp b ON a.dept_id = b.dept_id AND a.id < b.id",
                   [("ann", "bob")], ["name", "name"])
        self.err("SELECT 1 FROM emp e JOIN dept e ON TRUE")

    def test_JOIN_05b_same_table_twice_without_aliases_is_an_error(self):
        """R-JOIN-05."""
        self.err("SELECT 1 FROM emp JOIN emp ON TRUE")
        self.err("SELECT 1 FROM emp LEFT JOIN emp ON emp.id = emp.id")

    def test_JOIN_06_chained_joins(self):
        """R-JOIN-06 / AC-JOIN-06."""
        self.check("SELECT a.name, b.name, c.name FROM emp a JOIN emp b ON b.id = a.id + 1 JOIN emp c ON c.id = b.id + 1",
                   [("ann", "bob", "cy"), ("bob", "cy", "di")])
        self.check("SELECT e.name, d.dname, d2.dname FROM emp e JOIN dept d ON e.dept_id = d.id "
                   "LEFT JOIN dept d2 ON d2.id = d.id + 1",
                   [("ann", "eng", "ops"), ("bob", "eng", "ops"), ("cy", "ops", "hr")])

    def test_JOIN_06b_on_cannot_see_later_tables(self):
        """R-JOIN-06: ON of the first join only sees tables to its left plus its own."""
        self.ok("CREATE TABLE z (id INT)")
        self.err("SELECT 1 FROM emp e JOIN dept d ON d.id = z.id JOIN z ON z.id = e.id")

    def test_JOIN_07_star_in_joins(self):
        """R-SEL-02 / AC-JOIN-07."""
        self.check("SELECT * FROM emp e JOIN dept d ON e.dept_id = d.id WHERE e.id = 1",
                   [(1, "ann", 1, 100, 1, "eng")], ["id", "name", "dept_id", "sal", "id", "dname"])
        self.check("SELECT d.* FROM emp e JOIN dept d ON e.dept_id = d.id WHERE e.id = 1", [(1, "eng")], ["id", "dname"])
        self.check("SELECT e.*, d.dname FROM emp e JOIN dept d ON e.dept_id = d.id WHERE e.id = 3",
                   [(3, "cy", 2, None, "ops")], ["id", "name", "dept_id", "sal", "dname"])

    def test_JOIN_08_empty_tables(self):
        """R-JOIN-03 / AC-JOIN-08."""
        self.ok("CREATE TABLE z (id INT)")
        self.check("SELECT e.id, z.id FROM emp e LEFT JOIN z ON e.id = z.id", [(1, None), (2, None), (3, None), (4, None)])
        self.check("SELECT e.id FROM emp e JOIN z ON e.id = z.id", [])
        self.check("SELECT e.id FROM z LEFT JOIN emp e ON TRUE", [])
        self.check("SELECT e.id FROM z JOIN emp e ON TRUE", [])

    def test_JOIN_09_on_conditions(self):
        """R-JOIN-02 / AC-JOIN-09."""
        self.check("SELECT e.id, d.id FROM emp e JOIN dept d ON e.dept_id = d.id OR e.dept_id IS NULL AND d.id = 3",
                   [(1, 1), (2, 1), (3, 2), (4, 3)])
        self.check("SELECT e.id, d.id FROM emp e JOIN dept d ON NULL", [])
        self.check("SELECT e.id, d.id FROM emp e JOIN dept d ON 1 = 1",
                   [(1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (2, 3), (3, 1), (3, 2), (3, 3), (4, 1), (4, 2), (4, 3)])

    def test_JOIN_10_unsupported_join_forms(self):
        """R-JOIN-07 / AC-JOIN-10, I2b."""
        self.errs([
            "SELECT 1 FROM emp JOIN dept", "SELECT 1 FROM emp, dept", "SELECT 1 FROM emp JOIN nope ON TRUE",
            "SELECT 1 FROM emp CROSS JOIN dept", "SELECT 1 FROM emp RIGHT JOIN dept ON emp.dept_id = dept.id",
            "SELECT 1 FROM emp FULL JOIN dept ON emp.dept_id = dept.id", "SELECT 1 FROM emp NATURAL JOIN dept",
            "SELECT 1 FROM emp JOIN dept USING (id)", "SELECT 1 FROM emp CROSS JOIN dept ON TRUE",
            "SELECT 1 FROM emp LEFT JOIN dept", "SELECT 1 FROM emp NATURAL JOIN dept ON TRUE",
            "SELECT 1 FROM emp FULL OUTER JOIN dept ON TRUE", "SELECT 1 FROM emp RIGHT OUTER JOIN dept ON TRUE",
        ])

    def test_JOIN_11_as_alias_equivalent(self):
        """R-JOIN-05 / AC-JOIN-11."""
        self.check("SELECT e.id FROM emp AS e WHERE e.id = 1", [(1,)])
        self.check("SELECT e.id FROM emp e WHERE e.id = 1", [(1,)])
        self.check("SELECT E.ID FROM emp AS e WHERE e.id = 1", [(1,)], ["id"])

    def test_JOIN_12_non_equi_conditions(self):
        """R-JOIN-02: nested loop semantics. sal > id: ann(100), bob(200), di(50) match all 3 depts; cy NULL none."""
        self.check("SELECT e.id, d.id FROM emp e JOIN dept d ON e.sal > d.id",
                   [(1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (2, 3), (4, 1), (4, 2), (4, 3)])
        self.check("SELECT e.id, d.id FROM emp e LEFT JOIN dept d ON e.sal > d.id",
                   [(1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (2, 3), (3, None), (4, 1), (4, 2), (4, 3)])

    def test_JOIN_13_equi_key_with_residual_condition(self):
        """R-JOIN-02/03: key match AND extra predicate (only bob has sal > 150 in dept 1)."""
        self.check("SELECT e.id, d.id FROM emp e JOIN dept d ON e.dept_id = d.id AND e.sal > 150", [(2, 1)])
        self.check("SELECT e.id, d.id FROM emp e LEFT JOIN dept d ON e.dept_id = d.id AND e.sal > 150",
                   [(1, None), (2, 1), (3, None), (4, None)])
        self.check("SELECT e.id, d.id FROM emp e LEFT JOIN dept d ON e.dept_id = d.id AND d.dname <> 'eng'",
                   [(1, None), (2, None), (3, 2), (4, None)])

    def test_JOIN_14_null_keys_never_match(self):
        """R-JOIN-02: NULL = NULL is not TRUE."""
        self.ok("CREATE TABLE x (k INT)")
        self.ok("CREATE TABLE y (k INT)")
        self.ok("INSERT INTO x VALUES (NULL),(1)")
        self.ok("INSERT INTO y VALUES (NULL),(1)")
        self.check("SELECT x.k, y.k FROM x JOIN y ON x.k = y.k", [(1, 1)])
        self.check("SELECT x.k, y.k FROM x LEFT JOIN y ON x.k = y.k", [(None, None), (1, 1)])
        self.check("SELECT COUNT(*) FROM x LEFT JOIN y ON x.k = y.k WHERE y.k IS NULL", [(1,)])

    def test_JOIN_15_int_real_keys_match_numerically(self):
        """R-JOIN-02, R-EXPR-07: 1 equals 1.0."""
        self.ok("CREATE TABLE xi (k INT)")
        self.ok("CREATE TABLE yr (k REAL)")
        self.ok("INSERT INTO xi VALUES (1),(2)")
        self.ok("INSERT INTO yr VALUES (1),(2.5)")
        self.check("SELECT xi.k, yr.k FROM xi JOIN yr ON xi.k = yr.k", [(1, 1.0)])
        self.check("SELECT xi.k, yr.k FROM yr JOIN xi ON xi.k = yr.k", [(1, 1.0)], ["k", "k"])

    def test_JOIN_16_type_mismatch_in_on_is_an_error(self):
        """R-EXPR-07 in ON."""
        self.err("SELECT 1 FROM emp e JOIN dept d ON e.name = d.id")
        self.err("SELECT 1 FROM emp e JOIN dept d ON e.id = d.dname")

    def test_JOIN_17_duplicate_keys_multiply(self):
        """R-JOIN-04: 2 left x 3 right matches = 6 rows, left-major, right order inside."""
        self.ok("CREATE TABLE l (id INT, k INT)")
        self.ok("CREATE TABLE r (id INT, k INT)")
        self.ok("INSERT INTO l VALUES (1,7),(2,7),(3,8)")
        self.ok("INSERT INTO r VALUES (10,7),(11,8),(12,7),(13,7)")
        self.check("SELECT l.id, r.id FROM l JOIN r ON l.k = r.k",
                   [(1, 10), (1, 12), (1, 13), (2, 10), (2, 12), (2, 13), (3, 11)])
        self.check("SELECT l.id, r.id FROM l LEFT JOIN r ON l.k = r.k WHERE l.id = 3", [(3, 11)])

    def test_JOIN_18_aggregates_over_joins(self):
        """R-AGG-06 with R-JOIN-03: COUNT(e.id) ignores the NULL-extended row, COUNT(*) does not."""
        self.check("SELECT d.dname, COUNT(e.id) FROM dept d LEFT JOIN emp e ON e.dept_id = d.id GROUP BY d.dname",
                   [("eng", 2), ("ops", 1), ("hr", 0)])
        self.check("SELECT d.dname, COUNT(*) FROM dept d LEFT JOIN emp e ON e.dept_id = d.id GROUP BY d.dname",
                   [("eng", 2), ("ops", 1), ("hr", 1)])
        self.check("SELECT COUNT(*) FROM emp e JOIN dept d ON e.dept_id = d.id", [(3,)])
        self.check("SELECT d.dname, SUM(e.sal) FROM dept d JOIN emp e ON e.dept_id = d.id GROUP BY d.dname",
                   [("eng", 300), ("ops", None)])

    def test_JOIN_19_order_by_and_where_across_tables(self):
        """R-ORD-04 / AC-ORD-05."""
        self.check("SELECT e.name FROM emp e JOIN dept d ON e.dept_id = d.id ORDER BY d.dname, e.id DESC",
                   [("bob",), ("ann",), ("cy",)])
        self.check("SELECT e.name FROM emp e JOIN dept d ON e.dept_id = d.id WHERE d.dname = 'ops' AND e.sal IS NULL",
                   [("cy",)])

    def test_JOIN_20_three_way_left_joins_keep_unmatched_through_chain(self):
        """R-JOIN-06, R-JOIN-03."""
        self.check("SELECT e.id, d.dname, d2.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id "
                   "LEFT JOIN dept d2 ON d2.id = d.id + 1 ORDER BY e.id",
                   [(1, "eng", "ops"), (2, "eng", "ops"), (3, "ops", "hr"), (4, None, None)])

    def _null_key_tables(self):
        self.ok("CREATE TABLE nl (id INT, k INT)")
        self.ok("CREATE TABLE nr (id INT, k INT)")
        self.ok("INSERT INTO nl VALUES (1,NULL),(2,NULL),(3,7),(4,NULL)")
        self.ok("INSERT INTO nr VALUES (10,NULL),(11,7),(12,NULL),(13,8)")

    def test_JOIN_21_inner_equality_many_null_keys_on_both_sides(self):
        """R-JOIN-02 (T1): 3 NULL left keys x 2 NULL right keys = 0 matches; only 7 = 7 joins."""
        self._null_key_tables()
        self.check("SELECT nl.id, nr.id FROM nl JOIN nr ON nl.k = nr.k", [(3, 11)])
        self.check("SELECT nl.id, nr.id FROM nl INNER JOIN nr ON nr.k = nl.k", [(3, 11)])
        self.check("SELECT COUNT(*) FROM nl JOIN nr ON nl.k = nr.k", [(1,)])

    def test_JOIN_22_left_equality_null_keys_keep_unmatched_with_nulls(self):
        """R-JOIN-02, R-JOIN-03 (T1): every NULL-key left row appears exactly once, right side NULL."""
        self._null_key_tables()
        self.check("SELECT nl.id, nr.id FROM nl LEFT JOIN nr ON nl.k = nr.k",
                   [(1, None), (2, None), (3, 11), (4, None)])
        self.check("SELECT nl.id, nr.id, nr.k FROM nl LEFT OUTER JOIN nr ON nr.k = nl.k",
                   [(1, None, None), (2, None, None), (3, 11, 7), (4, None, None)])
        # reversed: right-hand NULL keys (10, 12) never match the left NULLs; 13 (k=8) has no partner
        self.check("SELECT nr.id, nl.id FROM nr LEFT JOIN nl ON nr.k = nl.k",
                   [(10, None), (11, 3), (12, None), (13, None)])

    def test_JOIN_23_composite_key_with_one_null_component_does_not_match(self):
        """R-JOIN-02 (T1): ON a.x = b.x AND a.y = b.y; a NULL in either component kills the match."""
        self.ok("CREATE TABLE ca (id INT, x INT, y INT)")
        self.ok("CREATE TABLE cb (id INT, x INT, y INT)")
        self.ok("INSERT INTO ca VALUES (1,1,1),(2,1,NULL),(3,NULL,2),(4,NULL,NULL)")
        self.ok("INSERT INTO cb VALUES (10,1,1),(11,1,NULL),(12,NULL,2),(13,NULL,NULL)")
        self.check("SELECT ca.id, cb.id FROM ca JOIN cb ON ca.x = cb.x AND ca.y = cb.y", [(1, 10)])
        self.check("SELECT ca.id, cb.id FROM ca LEFT JOIN cb ON ca.x = cb.x AND ca.y = cb.y",
                   [(1, 10), (2, None), (3, None), (4, None)])

    def test_JOIN_24_null_text_keys_and_null_vs_empty_string(self):
        """R-JOIN-02 (T1): NULL text keys never match; '' does match ''."""
        self.ok("CREATE TABLE ta (id INT, s TEXT)")
        self.ok("CREATE TABLE tb (id INT, s TEXT)")
        self.ok("INSERT INTO ta VALUES (1,NULL),(2,''),(3,'a')")
        self.ok("INSERT INTO tb VALUES (10,NULL),(11,''),(12,'a'),(13,NULL)")
        self.check("SELECT ta.id, tb.id FROM ta JOIN tb ON ta.s = tb.s", [(2, 11), (3, 12)])
        self.check("SELECT ta.id, tb.id FROM ta LEFT JOIN tb ON ta.s = tb.s", [(1, None), (2, 11), (3, 12)])

    def test_JOIN_25_null_keys_with_ordering_and_aggregation_on_top(self):
        """R-JOIN-02, R-JOIN-03 (T1): COUNT over a LEFT JOIN with NULL keys counts null-extended rows."""
        self._null_key_tables()
        self.check("SELECT COUNT(*), COUNT(nr.id) FROM nl LEFT JOIN nr ON nl.k = nr.k", [(4, 1)])
        self.check("SELECT nl.k, COUNT(nr.id) FROM nl LEFT JOIN nr ON nl.k = nr.k GROUP BY nl.k ORDER BY nl.k",
                   [(None, 0), (7, 1)])

    # ---- property: hash-friendly equality vs forced nested loop, with oracle ----
    def _rand_tables(self, seed, n=25):
        rnd = random.Random(seed)
        self.ok("CREATE TABLE ja (id INT, k INT)")
        self.ok("CREATE TABLE jb (id INT, k INT)")
        a, b = [], []
        for i in range(n):
            ka = rnd.choice([None, 0, 1, 2, 3, 4])
            kb = rnd.choice([None, 0, 1, 2, 3, 5])
            a.append((i, ka))
            b.append((100 + i, kb))
            self.ok("INSERT INTO ja VALUES (%d, %s)" % (i, "NULL" if ka is None else ka))
            self.ok("INSERT INTO jb VALUES (%d, %s)" % (100 + i, "NULL" if kb is None else kb))
        return a, b

    def test_JOIN_P1_inner_join_matches_oracle_and_nested_loop(self):
        """Property (seed 21): a JOIN b ON a.k = b.k equals the Python oracle and the `+ 0` variant."""
        a, b = self._rand_tables(21)
        expected = [(x[0], y[0]) for x in a for y in b if x[1] is not None and y[1] is not None and x[1] == y[1]]
        self.check("SELECT ja.id, jb.id FROM ja JOIN jb ON ja.k = jb.k", expected)
        self.check("SELECT ja.id, jb.id FROM ja JOIN jb ON ja.k + 0 = jb.k + 0", expected)

    def test_JOIN_P2_left_join_matches_oracle_and_nested_loop(self):
        """Property (seed 22): LEFT JOIN with duplicates and NULL keys."""
        a, b = self._rand_tables(22)
        expected = []
        for x in a:
            m = [(x[0], y[0]) for y in b if x[1] is not None and y[1] is not None and x[1] == y[1]]
            expected += m if m else [(x[0], None)]
        self.check("SELECT ja.id, jb.id FROM ja LEFT JOIN jb ON ja.k = jb.k", expected)
        self.check("SELECT ja.id, jb.id FROM ja LEFT JOIN jb ON ja.k + 0 = jb.k + 0", expected)

    def test_JOIN_P3_join_with_residual_predicate_matches_oracle(self):
        """Property (seed 23): equality plus `ja.id < jb.id - 110`."""
        a, b = self._rand_tables(23)
        expected = [(x[0], y[0]) for x in a for y in b
                    if x[1] is not None and y[1] is not None and x[1] == y[1] and x[0] < y[0] - 110]
        self.check("SELECT ja.id, jb.id FROM ja JOIN jb ON ja.k = jb.k AND ja.id < jb.id - 110", expected)


if __name__ == "__main__":
    unittest.main()
