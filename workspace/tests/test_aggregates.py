import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402

ALL6 = "COUNT(*), COUNT(sal), SUM(sal), AVG(sal), MIN(sal), MAX(sal)"
ALL6_COLS = ["COUNT(*)", "COUNT(sal)", "SUM(sal)", "AVG(sal)", "MIN(sal)", "MAX(sal)"]


class AggregateTests(SQLTestCase):
    def setUp(self):
        super().setUp()
        self.load_emp()

    def test_AGG_01_basic_aggregates(self):
        """R-AGG-01/03/04 / AC-AGG-01: sal = 100, 200, NULL, 50 -> sum 350, avg 350/3."""
        res = self.check("SELECT %s FROM emp" % ALL6, [(4, 3, 350, 350 / 3, 50, 200)], ALL6_COLS)
        self.assertEqual(res.rows[0][3], 116.66666666666667)
        self.assertIs(type(res.rows[0][2]), int)
        self.assertIs(type(res.rows[0][3]), float)

    def test_AGG_02_empty_input_still_one_row(self):
        """R-AGG-02, R-AGG-06 / AC-AGG-02."""
        self.check("SELECT %s FROM emp WHERE id > 99" % ALL6, [(0, 0, None, None, None, None)])
        self.check("SELECT %s FROM emp WHERE id = 3" % ALL6, [(1, 0, None, None, None, None)])

    def test_AGG_02b_empty_table_one_row(self):
        """R-AGG-06 / AC-AGG-12."""
        self.ok("CREATE TABLE em (a INT)")
        self.check("SELECT COUNT(*) FROM em", [(0,)])
        self.check("SELECT SUM(a) FROM em", [(None,)])
        self.check("SELECT COUNT(a), AVG(a), MIN(a), MAX(a) FROM em", [(0, None, None, None)])

    def test_AGG_03_real_and_mixed_types(self):
        """R-AGG-03 / AC-AGG-03: 1.5 + 2.0 = 3.5; avg 3.5 / 2 = 1.75."""
        self.ok("CREATE TABLE r (v REAL)")
        self.ok("INSERT INTO r VALUES (1.5),(2),(NULL)")
        res = self.check("SELECT SUM(v), AVG(v), MIN(v), MAX(v), COUNT(v) FROM r", [(3.5, 1.75, 1.5, 2.0, 2)])
        self.assertIs(type(res.rows[0][3]), float)
        self.check("SELECT AVG(sal) FROM emp WHERE id = 1", [(100.0,)])
        self.check("SELECT SUM(sal) FROM emp WHERE id = 1", [(100,)])
        # 100.5 + 200.5 = 301.0
        self.check("SELECT SUM(sal + 0.5) FROM emp WHERE id <= 2", [(301.0,)])

    def test_AGG_03b_sum_of_whole_reals_is_float(self):
        """R-AGG-03: REAL column holding ints stores floats, so SUM is a float."""
        self.ok("CREATE TABLE r (v REAL)")
        self.ok("INSERT INTO r VALUES (1),(2)")
        res = self.check("SELECT SUM(v), MIN(v) FROM r", [(3.0, 1.0)])
        self.assertIs(type(res.rows[0][0]), float)

    def test_AGG_03c_avg_is_float_even_when_exact(self):
        """R-AGG-03: AVG of 2 and 4 is 3.0 (float), AVG of ints 1,2 is 1.5."""
        self.ok("CREATE TABLE i (v INT)")
        self.ok("INSERT INTO i VALUES (2),(4)")
        res = self.check("SELECT AVG(v), SUM(v) FROM i", [(3.0, 6)])
        self.assertIs(type(res.rows[0][0]), float)
        self.ok("INSERT INTO i VALUES (NULL)")
        self.check("SELECT AVG(v) FROM i", [(3.0,)])  # NULL not counted in the denominator: 6 / 2

    def test_AGG_04_min_max_text(self):
        """R-AGG-04 / AC-AGG-04."""
        self.load_dept()
        self.check("SELECT MIN(name), MAX(name) FROM emp", [("ann", "di")])
        self.check("SELECT MIN(dname) FROM dept WHERE id > 99", [(None,)])
        self.check("SELECT MIN(dname), MAX(dname) FROM dept", [("eng", "ops")])

    def test_AGG_04b_min_max_negative_and_mixed_int_real(self):
        """R-AGG-04: numbers compare numerically."""
        self.ok("CREATE TABLE n (v REAL)")
        self.ok("INSERT INTO n VALUES (-3),(2.5),(-0.5),(NULL)")
        self.check("SELECT MIN(v), MAX(v) FROM n", [(-3.0, 2.5)])
        self.ok("CREATE TABLE m (v INT)")
        self.ok("INSERT INTO m VALUES (-3),(-10),(0)")
        self.check("SELECT MIN(v), MAX(v), SUM(v) FROM m", [(-10, 0, -13)])

    def test_AGG_05_count_distinct(self):
        """R-AGG-10 / AC-AGG-05."""
        self.check("SELECT COUNT(DISTINCT dept_id), COUNT(dept_id), COUNT(*) FROM emp", [(2, 3, 4)])
        self.check("SELECT COUNT(DISTINCT sal) FROM emp", [(3,)])
        self.check("SELECT COUNT(DISTINCT dept_id) FROM emp WHERE id = 4", [(0,)])
        self.ok("INSERT INTO emp VALUES (5,'ed',1,100)")
        self.check("SELECT COUNT(DISTINCT sal) FROM emp", [(3,)])
        self.check("SELECT COUNT(sal) FROM emp", [(4,)])

    def test_AGG_05b_count_distinct_in_groups_and_on_expression(self):
        """R-AGG-10: dept 1 has sal {100, 200}; sal / 100 gives 1.0, 2.0, NULL, 0.5."""
        self.ok("INSERT INTO emp VALUES (5,'ed',1,100)")
        self.check("SELECT dept_id, COUNT(DISTINCT sal) FROM emp GROUP BY dept_id",
                   [(1, 2), (2, 0), (None, 1)])
        self.check("SELECT COUNT(DISTINCT sal / 100) FROM emp", [(3,)])

    def test_AGG_05c_count_distinct_empty_string_and_zero_are_values(self):
        """R-AGG-10 / R-AGG-01: '' and 0 are non-NULL."""
        self.ok("CREATE TABLE q (s TEXT, n INT)")
        self.ok("INSERT INTO q VALUES ('',0),('',0),(NULL,NULL),('a',1)")
        self.check("SELECT COUNT(s), COUNT(n), COUNT(DISTINCT s), COUNT(DISTINCT n), COUNT(*) FROM q",
                   [(3, 3, 2, 2, 4)])
        self.check("SELECT SUM(n), MIN(s), MIN(n) FROM q", [(1, "", 0)])

    def test_AGG_06_group_by_first_appearance_and_null_group(self):
        """R-AGG-07 / AC-AGG-06."""
        self.check("SELECT dept_id, COUNT(*), SUM(sal), AVG(sal) FROM emp GROUP BY dept_id",
                   [(1, 2, 300, 150.0), (2, 1, None, None), (None, 1, 50, 50.0)],
                   ["dept_id", "COUNT(*)", "SUM(sal)", "AVG(sal)"])
        self.ok("INSERT INTO emp VALUES (5,'ed',NULL,7)")
        self.check("SELECT dept_id, COUNT(*), SUM(sal) FROM emp GROUP BY dept_id",
                   [(1, 2, 300), (2, 1, None), (None, 2, 57)])

    def test_AGG_07_group_by_empty_and_expression_keys(self):
        """R-AGG-07 / AC-AGG-07."""
        self.check("SELECT dept_id, COUNT(*) FROM emp WHERE id > 99 GROUP BY dept_id", [], ["dept_id", "COUNT(*)"])
        self.check("SELECT dept_id FROM emp GROUP BY dept_id", [(1,), (2,), (None,)])
        self.check("SELECT COUNT(*) FROM emp GROUP BY dept_id", [(2,), (1,), (1,)])
        self.check("SELECT sal IS NULL AS n, COUNT(*) FROM emp GROUP BY sal IS NULL", [(False, 3), (True, 1)], ["n", "COUNT(*)"])

    def test_AGG_07b_group_by_two_keys(self):
        """R-AGG-07: key is the tuple; (1,'x') twice, (1,'y'), (NULL,'x') twice."""
        self.ok("CREATE TABLE g (a INT, b TEXT, v INT)")
        self.ok("INSERT INTO g VALUES (1,'x',1),(1,'y',2),(NULL,'x',3),(1,'x',4),(NULL,'x',5)")
        self.check("SELECT a, b, COUNT(*), SUM(v) FROM g GROUP BY a, b",
                   [(1, "x", 2, 5), (1, "y", 1, 2), (None, "x", 2, 8)])

    def test_AGG_07c_group_by_bool_and_int_keys_do_not_merge(self):
        """R-AGG-07 + R-API-13: TRUE and 1 are different values (two tables, one each)."""
        self.ok("CREATE TABLE b (flag BOOL, v INT)")
        self.ok("INSERT INTO b VALUES (TRUE,1),(FALSE,2),(TRUE,3),(NULL,4)")
        self.check("SELECT flag, SUM(v) FROM b GROUP BY flag", [(True, 4), (False, 2), (None, 4)])

    def test_AGG_08_bare_columns_must_be_grouped(self):
        """R-AGG-08 / AC-AGG-08."""
        self.errs(["SELECT name, COUNT(*) FROM emp", "SELECT name FROM emp GROUP BY dept_id",
                   "SELECT dept_id, name FROM emp GROUP BY dept_id",
                   "SELECT COUNT(*) FROM emp GROUP BY dept_id ORDER BY name", "SELECT * FROM emp GROUP BY dept_id",
                   "SELECT COUNT(*) FROM emp GROUP BY dept_id HAVING name = 'x'",
                   "SELECT id, SUM(sal) FROM emp", "SELECT dept_id, SUM(sal) FROM emp GROUP BY name"])
        self.check("SELECT dept_id + 1, COUNT(*) FROM emp GROUP BY dept_id", [(2, 2), (3, 1), (None, 1)])
        self.check("SELECT 1, COUNT(*) FROM emp", [(1, 4)])

    def test_AGG_08b_error_does_not_depend_on_data(self):
        """R-AGG-08: bare column error raised even for an empty table."""
        self.ok("CREATE TABLE em (a INT, b INT)")
        self.err("SELECT a, COUNT(*) FROM em")

    def test_AGG_09_having(self):
        """R-AGG-09 / AC-AGG-09."""
        self.check("SELECT dept_id, COUNT(*) AS c FROM emp GROUP BY dept_id HAVING COUNT(*) > 1", [(1, 2)], ["dept_id", "c"])
        self.check("SELECT dept_id, COUNT(*) FROM emp GROUP BY dept_id HAVING SUM(sal) > 100", [(1, 2)])
        self.check("SELECT dept_id, COUNT(*) FROM emp GROUP BY dept_id HAVING dept_id IS NULL", [(None, 1)])
        self.check("SELECT COUNT(*) FROM emp HAVING COUNT(*) > 3", [(4,)])
        self.check("SELECT COUNT(*) FROM emp HAVING COUNT(*) > 10", [])
        self.check("SELECT dept_id FROM emp GROUP BY dept_id HAVING MAX(sal) IS NULL", [(2,)])

    def test_AGG_09b_having_boundaries_and_unselected_aggregate(self):
        """R-AGG-09: HAVING can use an aggregate that is not selected; >= boundary."""
        self.check("SELECT dept_id FROM emp GROUP BY dept_id HAVING COUNT(*) >= 2", [(1,)])
        self.check("SELECT dept_id FROM emp GROUP BY dept_id HAVING COUNT(*) >= 1", [(1,), (2,), (None,)])
        self.check("SELECT dept_id FROM emp GROUP BY dept_id HAVING COUNT(*) = 1 AND dept_id IS NOT NULL", [(2,)])
        self.check("SELECT dept_id FROM emp GROUP BY dept_id HAVING AVG(sal) >= 150", [(1,)])
        self.check("SELECT dept_id FROM emp GROUP BY dept_id HAVING MIN(sal) = 50", [(None,)])

    def test_AGG_10_aggregates_not_allowed_where_or_nested(self):
        """R-AGG-05 / AC-AGG-10."""
        self.load_dept()
        self.errs(["SELECT 1 FROM emp WHERE COUNT(*) > 1", "SELECT 1 FROM emp JOIN dept ON COUNT(*) = 1",
                   "SELECT SUM(COUNT(*)) FROM emp", "SELECT MAX(MIN(sal)) FROM emp",
                   "SELECT COUNT(COUNT(sal)) FROM emp", "SELECT AVG(SUM(sal) + 1) FROM emp",
                   "DELETE FROM emp WHERE COUNT(*) > 0",
                   "UPDATE emp SET sal = 1 WHERE MAX(sal) > 1",
                   "SELECT 1 FROM emp WHERE SUM(sal) IS NULL", "SELECT 1 FROM emp WHERE MIN(id) = 1"])
        self.check("SELECT COUNT(*) FROM emp", [(4,)])

    def test_AGG_11_expressions_over_aggregates(self):
        """R-AGG-01 / AC-AGG-11: 350 / 4 = 87.5; 200 - 50 = 150."""
        self.check("SELECT SUM(sal) / COUNT(*) FROM emp", [(87.5,)], ["SUM(sal) / COUNT(*)"])
        self.check("SELECT MAX(sal) - MIN(sal) FROM emp", [(150,)])
        self.check("SELECT COUNT(*) + 1 AS c FROM emp", [(5,)], ["c"])
        self.load_dept()
        self.check("SELECT COUNT(*) FROM emp e JOIN dept d ON e.dept_id = d.id", [(3,)])
        self.check("SELECT SUM(sal + 1) FROM emp", [(353,)])
        self.check("SELECT COUNT(*) * 2, MAX(id) % 3 FROM emp", [(8, 1)])

    def test_AGG_11b_malformed_aggregate_calls(self):
        """R-AGG-01 / AC-AGG-11."""
        self.errs(["SELECT COUNT() FROM emp", "SELECT COUNT(*, 1) FROM emp", "SELECT SUM(*) FROM emp",
                   "SELECT COUNT(DISTINCT *) FROM emp", "SELECT SUM(DISTINCT sal) FROM emp",
                   "SELECT AVG(DISTINCT sal) FROM emp", "SELECT MAX() FROM emp", "SELECT COUNT(id, sal) FROM emp",
                   "SELECT COUNT(* FROM emp", "SELECT SUM(sal FROM emp"])

    def test_AGG_12_aggregate_only_in_order_by_makes_aggregate_query(self):
        """R-AGG-06 / AC-AGG-13."""
        self.check("SELECT COUNT(*) FROM emp ORDER BY COUNT(*)", [(4,)])
        self.check("SELECT 1 FROM emp ORDER BY COUNT(*)", [(1,)])

    def test_AGG_13_aggregate_over_filtered_rows(self):
        """R-AGG-01, R-SEL-08: WHERE applies before aggregation; 100 + 200 = 300."""
        self.check("SELECT COUNT(*), SUM(sal), MIN(id), MAX(id) FROM emp WHERE sal >= 100", [(2, 300, 1, 2)])
        self.check("SELECT COUNT(*) FROM emp WHERE dept_id IS NULL", [(1,)])

    def test_AGG_14_distinct_with_aggregates(self):
        """R-SEL-04 + R-AGG-07: DISTINCT applies to the grouped output rows."""
        self.check("SELECT DISTINCT COUNT(*) FROM emp GROUP BY dept_id", [(2,), (1,)])

    def test_AGG_15_aggregate_with_limit_and_order(self):
        """R-ORD-05 + R-SEL-05."""
        self.check("SELECT dept_id, COUNT(*) FROM emp GROUP BY dept_id ORDER BY COUNT(*) DESC, dept_id LIMIT 2",
                   [(1, 2), (None, 1)])
        self.check("SELECT dept_id FROM emp GROUP BY dept_id LIMIT 0", [])

    def test_AGG_16_sum_over_negative_and_cancelling(self):
        """R-AGG-03: 5 + -5 = 0 is a real value, not NULL."""
        self.ok("CREATE TABLE s (v INT)")
        self.ok("INSERT INTO s VALUES (5),(-5)")
        self.check("SELECT SUM(v), AVG(v), COUNT(v), MIN(v), MAX(v) FROM s", [(0, 0.0, 2, -5, 5)])

    def test_AGG_17_aggregate_on_text_count(self):
        """R-AGG-01: COUNT on text column."""
        self.check("SELECT COUNT(name), COUNT(DISTINCT name) FROM emp", [(4, 4)])

    def test_AGG_P1_group_sums_match_python_oracle(self):
        """Property (seed 31): GROUP BY g with COUNT/SUM/MIN/MAX/AVG equals a Python dict oracle."""
        rnd = random.Random(31)
        self.ok("CREATE TABLE r (id INT PRIMARY KEY, v INT, g INT)")
        data = []
        for i in range(80):
            v = rnd.choice([None] + list(range(-5, 10)))
            g = rnd.choice([None, 0, 1, 2, 3])
            data.append((i, v, g))
            self.ok("INSERT INTO r VALUES (%d, %s, %s)" % (i, "NULL" if v is None else v, "NULL" if g is None else g))
        order, groups = [], {}
        for (_i, v, g) in data:
            if g not in groups:
                groups[g] = []
                order.append(g)
            groups[g].append(v)
        expected = []
        for g in order:
            vs = [x for x in groups[g] if x is not None]
            expected.append((g, len(groups[g]), len(vs), sum(vs) if vs else None, min(vs) if vs else None,
                             max(vs) if vs else None, (sum(vs) / len(vs)) if vs else None))
        self.check("SELECT g, COUNT(*), COUNT(v), SUM(v), MIN(v), MAX(v), AVG(v) FROM r GROUP BY g", expected)
        total = sum(x[1] for x in expected)
        self.assertEqual(total, 80)


if __name__ == "__main__":
    unittest.main()
