import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402


class SelectTests(SQLTestCase):
    def test_SEL_01_column_naming(self):
        """R-SEL-01 / AC-SEL-01."""
        self.load_emp()
        self.check("SELECT id AS k, sal * 2 AS dbl, name FROM emp WHERE id = 1", [(1, 200, "ann")], ["k", "dbl", "name"])
        self.check("SELECT   sal*2  FROM emp WHERE id=1", [(200,)], ["sal*2"])
        self.check("SELECT sal + 1 FROM emp WHERE id=1", [(101,)], ["sal + 1"])
        self.check("SELECT COUNT(*), count(*) FROM emp", [(4, 4)], ["COUNT(*)", "count(*)"])

    def test_SEL_01b_alias_hides_table_name_and_reports_declared_casing(self):
        """R-SEL-01, R-JOIN-05 / AC-SEL-01."""
        self.load_emp()
        self.err("SELECT emp.name, NAME, e.Sal FROM emp e")
        self.check("SELECT e.name, NAME, e.SAL FROM emp e WHERE id=1", [("ann", "ann", 100)], ["name", "name", "sal"])

    def test_SEL_01c_alias_overrides_column_name_and_expression_text(self):
        """R-SEL-01."""
        self.load_emp()
        self.check("SELECT id AS ident, name AS id FROM emp WHERE id = 2", [(2, "bob")], ["ident", "id"])
        self.check("SELECT sal+1 AS s FROM emp WHERE id = 1", [(101,)], ["s"])
        self.check("SELECT  1+1 ,  'x'  FROM emp WHERE id = 1", [(2, "x")], ["1+1", "'x'"])

    def test_SEL_01d_expression_text_is_exact_source_including_case(self):
        """R-SEL-01: exact source text, original case, interior spacing kept."""
        self.load_emp()
        self.check("SELECT SUM( sal ), Max(sal) FROM emp", [(350, 200)], ["SUM( sal )", "Max(sal)"])
        self.check("SELECT (sal + 1) FROM emp WHERE id = 1", [(101,)], ["(sal + 1)"])
        self.check("SELECT NAME || 'x' FROM emp WHERE id = 1", [("annx",)], ["NAME || 'x'"])

    def test_SEL_02_star_expansion(self):
        """R-SEL-02 / AC-SEL-02."""
        self.load_emp()
        cols = ["id", "name", "dept_id", "sal"]
        self.check("SELECT * FROM emp WHERE id = 1", [(1, "ann", 1, 100)], cols)
        self.check("SELECT emp.* FROM emp WHERE id = 1", [(1, "ann", 1, 100)], cols)
        self.check("SELECT *, id FROM emp WHERE id = 1", [(1, "ann", 1, 100, 1)], cols + ["id"])
        self.check("SELECT id, * FROM emp WHERE id = 2", [(2, 2, "bob", 1, 200)], ["id"] + cols)
        self.err("SELECT zz.* FROM emp")

    def test_SEL_02b_qualified_star_with_alias(self):
        """R-SEL-02."""
        self.load_emp()
        self.check("SELECT e.* FROM emp e WHERE id = 3", [(3, "cy", 2, None)], ["id", "name", "dept_id", "sal"])
        self.err("SELECT emp.* FROM emp e")

    def test_SEL_03_scan_order(self):
        """R-SEL-03 / AC-SEL-03."""
        self.load_emp()
        self.check("SELECT id FROM emp", [(1,), (2,), (3,), (4,)])
        self.ok("INSERT INTO emp VALUES (0,'zero',NULL,NULL)")
        self.check("SELECT id FROM emp", [(1,), (2,), (3,), (4,), (0,)])

    def test_SEL_04_distinct(self):
        """R-SEL-04 / AC-SEL-04."""
        self.load_both()
        self.check("SELECT DISTINCT dept_id FROM emp", [(1,), (2,), (None,)])
        self.check("SELECT DISTINCT dept_id FROM emp ORDER BY dept_id DESC", [(2,), (1,), (None,)])
        self.ok("INSERT INTO emp VALUES (5,'ed',NULL,NULL)")
        self.check("SELECT DISTINCT dept_id, sal FROM emp", [(1, 100), (1, 200), (2, None), (None, 50), (None, None)])
        self.check("SELECT DISTINCT 1 FROM emp", [(1,)])
        self.check("SELECT DISTINCT * FROM dept", [(1, "eng"), (2, "ops"), (3, "hr")])

    def test_SEL_04b_distinct_on_empty_and_all_equal(self):
        """R-SEL-04 boundaries."""
        self.ok("CREATE TABLE em (a INT)")
        self.check("SELECT DISTINCT a FROM em", [], ["a"])
        self.ok("INSERT INTO em VALUES (NULL),(NULL),(NULL)")
        self.check("SELECT DISTINCT a FROM em", [(None,)])

    def test_SEL_04c_distinct_keeps_first_appearance_and_text_vs_null_vs_empty(self):
        """R-SEL-04: NULL, '' and 0 are three different values."""
        self.ok("CREATE TABLE d (s TEXT, n INT)")
        self.ok("INSERT INTO d VALUES ('b',0),(NULL,NULL),('',0),('b',0),(NULL,NULL),('a',NULL),('',0)")
        self.check("SELECT DISTINCT s, n FROM d", [("b", 0), (None, None), ("", 0), ("a", None)])
        self.check("SELECT DISTINCT n FROM d", [(0,), (None,)])

    def test_SEL_04d_distinct_bool_and_int_are_different(self):
        """R-SEL-04, R-API-13: TRUE and 1 are different values."""
        self.ok("CREATE TABLE d (i INT, b BOOL)")
        self.ok("INSERT INTO d VALUES (1, TRUE), (0, FALSE), (1, TRUE)")
        self.check("SELECT DISTINCT i, b FROM d", [(1, True), (0, False)])
        self.check("SELECT DISTINCT i = 1, b FROM d", [(True, True), (False, False)])

    def test_SEL_05_limit_offset(self):
        """R-SEL-05 / AC-SEL-05."""
        self.load_emp()
        self.check("SELECT id FROM emp ORDER BY id LIMIT 2", [(1,), (2,)])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 2 OFFSET 1", [(2,), (3,)])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 0", [])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 100", [(1,), (2,), (3,), (4,)])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 10 OFFSET 10", [])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 1 OFFSET 3", [(4,)])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 1 OFFSET 4", [])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 4", [(1,), (2,), (3,), (4,)])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 3 OFFSET 0", [(1,), (2,), (3,)])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 0 OFFSET 2", [])
        self.check("SELECT id FROM emp ORDER BY id LIMIT 1", [(1,)])

    def test_SEL_05b_limit_rejects_non_literals_and_negatives(self):
        """R-SEL-05 / AC-SEL-05."""
        self.load_emp()
        self.errs(["SELECT id FROM emp LIMIT -1", "SELECT id FROM emp LIMIT 1.5", "SELECT id FROM emp LIMIT 'a'",
                   "SELECT id FROM emp LIMIT 1 + 1", "SELECT id FROM emp LIMIT 1 OFFSET -1",
                   "SELECT id FROM emp OFFSET 1", "SELECT id FROM emp LIMIT", "SELECT id FROM emp LIMIT NULL",
                   "SELECT id FROM emp LIMIT 1 OFFSET 1.5", "SELECT id FROM emp LIMIT 1 OFFSET", "SELECT id FROM emp LIMIT id"])

    def test_SEL_05c_limit_on_empty_table_and_without_from(self):
        """R-SEL-05."""
        self.ok("CREATE TABLE em (a INT)")
        self.check("SELECT a FROM em LIMIT 3", [])
        self.check("SELECT 1 LIMIT 0", [])
        self.check("SELECT 1 LIMIT 1", [(1,)])
        self.check("SELECT 1 LIMIT 1 OFFSET 1", [])

    def test_SEL_06_ambiguity_and_unknowns(self):
        """R-SEL-06 / AC-SEL-06."""
        self.load_both()
        self.err("SELECT id FROM emp JOIN dept ON emp.dept_id = dept.id")
        self.err("SELECT emp.id FROM emp JOIN dept ON emp.dept_id = dept.id ORDER BY id")
        self.check("SELECT name, dname FROM emp JOIN dept ON dept_id = dept.id ORDER BY emp.id",
                   [("ann", "eng"), ("bob", "eng"), ("cy", "ops")], ["name", "dname"])
        self.err("SELECT x.id FROM emp")
        self.err("SELECT emp.id FROM emp JOIN dept ON emp.dept_id = dept.id WHERE id = 1")
        self.err("SELECT emp.id FROM emp JOIN dept ON emp.dept_id = dept.id GROUP BY id")

    def test_SEL_06b_unknown_table_and_column_variants(self):
        """R-SEL-06."""
        self.load_emp()
        self.errs(["SELECT nope FROM emp", "SELECT * FROM nope", "SELECT emp.nope FROM emp",
                   "SELECT nope.id FROM emp", "SELECT id FROM emp JOIN nope ON TRUE",
                   "SELECT id FROM emp WHERE nope.id = 1"])

    def test_SEL_07_pipeline_order(self):
        """R-SEL-08 / AC-SEL-07 (whether WHERE sees select aliases is unspecified, untested)."""
        self.load_emp()
        self.check("SELECT name FROM emp WHERE sal > 60 ORDER BY sal DESC LIMIT 1", [("bob",)])
        self.check("SELECT DISTINCT dept_id FROM emp LIMIT 2", [(1,), (2,)])

    def test_SEL_07b_where_before_group_having_after(self):
        """R-SEL-08."""
        self.load_emp()
        self.check("SELECT dept_id, COUNT(*) FROM emp WHERE sal > 60 GROUP BY dept_id", [(1, 2)])
        self.check("SELECT dept_id, COUNT(*) FROM emp GROUP BY dept_id HAVING COUNT(*) > 1", [(1, 2)])

    def test_SEL_07c_offset_applies_after_order(self):
        """R-SEL-08."""
        self.load_emp()
        self.check("SELECT id FROM emp ORDER BY id DESC LIMIT 2 OFFSET 1", [(3,), (2,)])
        self.check("SELECT DISTINCT dept_id FROM emp ORDER BY dept_id LIMIT 1", [(None,)])

    def test_SEL_08_misc_naming(self):
        """R-SEL-01 / AC-SEL-08."""
        self.check("SELECT 1, 2", [(1, 2)], ["1", "2"])
        self.check("SELECT 1 AS a, 2 AS a", [(1, 2)], ["a", "a"])
        self.err("SELECT 'x' AS \"q\"")

    def test_SEL_09_empty_table(self):
        """AC-SEL-09 / R-SEL-03."""
        self.ok("CREATE TABLE em (a INT)")
        res = self.check("SELECT * FROM em", [], ["a"])
        self.assertEqual(res.rowcount, 0)
        self.check("SELECT a FROM em ORDER BY a LIMIT 5", [], ["a"])

    def test_SEL_10_rowcount_is_rows_returned(self):
        """R-API-03, A24."""
        self.load_emp()
        self.assertEqual(self.db.execute("SELECT id FROM emp LIMIT 3").rowcount, 3)
        self.assertEqual(self.db.execute("SELECT id FROM emp WHERE id > 100").rowcount, 0)
        self.assertEqual(self.db.execute("SELECT id FROM emp LIMIT 2 OFFSET 3").rowcount, 1)

    def test_SEL_11_select_does_not_modify_table(self):
        """R-API-12: repeated SELECTs are identical (no consumption of storage)."""
        self.load_emp()
        a = self.db.execute("SELECT * FROM emp ORDER BY sal DESC").rows
        b = self.db.execute("SELECT * FROM emp ORDER BY sal DESC").rows
        self.assertEqual(a, b)
        self.check("SELECT id FROM emp", [(1,), (2,), (3,), (4,)])

    def test_SEL_12_where_with_columns_on_both_sides(self):
        """R-EXPR-06."""
        self.ok("CREATE TABLE t (a INT, b INT)")
        self.ok("INSERT INTO t VALUES (1,2),(2,2),(3,2),(NULL,2),(2,NULL)")
        self.check("SELECT a, b FROM t WHERE a < b", [(1, 2)])
        self.check("SELECT a, b FROM t WHERE a = b", [(2, 2)])
        self.check("SELECT a, b FROM t WHERE a > b", [(3, 2)])
        self.check("SELECT a, b FROM t WHERE a <= b", [(1, 2), (2, 2)])
        self.check("SELECT a, b FROM t WHERE a >= b", [(2, 2), (3, 2)])
        self.check("SELECT a, b FROM t WHERE a <> b", [(1, 2), (3, 2)])

    def test_SEL_13_select_same_column_twice_and_expression_of_columns(self):
        """R-SEL-01."""
        self.load_emp()
        self.check("SELECT id, id, id + id FROM emp WHERE id = 2", [(2, 2, 4)], ["id", "id", "id + id"])

    # ------------------------------------------------------------ properties (seeded)
    def _random_table(self, seed, n=60):
        rnd = random.Random(seed)
        data = []
        self.ok("CREATE TABLE r (id INT PRIMARY KEY, v INT, g INT)")
        for i in range(n):
            v = rnd.choice([None] + list(range(-3, 6)))
            g = rnd.choice([None, 0, 1, 2])
            data.append((i, v, g))
            self.ok("INSERT INTO r VALUES (%d, %s, %s)" % (i, "NULL" if v is None else v, "NULL" if g is None else g))
        return data

    def test_SEL_P1_where_matches_python_filter(self):
        """Property (seed 11): WHERE result equals a Python filter; COUNT(*) equals len(rows)."""
        data = self._random_table(11)
        for k in range(-4, 7):
            expected = [(i, v) for (i, v, g) in data if v is not None and v > k]
            self.check("SELECT id, v FROM r WHERE v > %d" % k, expected)
            self.check("SELECT COUNT(*) FROM r WHERE v > %d" % k, [(len(expected),)])

    def test_SEL_P2_distinct_is_first_appearance_dedup(self):
        """Property (seed 12): DISTINCT g, v equals dedup in first-appearance order."""
        data = self._random_table(12)
        seen, expected = set(), []
        for (_i, v, g) in data:
            if (g, v) not in seen:
                seen.add((g, v))
                expected.append((g, v))
        self.check("SELECT DISTINCT g, v FROM r", expected)
        self.assertEqual(len(set(expected)), len(expected))

    def test_SEL_P3_limit_offset_slice_matches_python(self):
        """Property (seed 13): LIMIT/OFFSET equal list slicing of the ordered result."""
        data = self._random_table(13, 25)
        for limit, offset in [(0, 0), (1, 0), (5, 3), (10, 20), (100, 0), (3, 24), (3, 25), (3, 26)]:
            expected = [(i,) for (i, _v, _g) in data][offset:offset + limit]
            self.check("SELECT id FROM r ORDER BY id LIMIT %d OFFSET %d" % (limit, offset), expected)


if __name__ == "__main__":
    unittest.main()
