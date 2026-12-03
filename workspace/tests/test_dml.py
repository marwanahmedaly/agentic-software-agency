import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402


class DmlTests(SQLTestCase):
    def make_t(self):
        self.ok("CREATE TABLE t (i INT, r REAL, s TEXT, b BOOL)")

    # ------------------------------------------------------------ types
    def test_DML_01_int_column_rejects_non_ints(self):
        """R-DML-01 / AC-DML-01 (INSERT)."""
        self.make_t()
        self.errs(["INSERT INTO t (i) VALUES (1.5)", "INSERT INTO t (i) VALUES (TRUE)",
                   "INSERT INTO t (i) VALUES (FALSE)", "INSERT INTO t (i) VALUES ('1')",
                   "INSERT INTO t (i) VALUES (4 / 2)", "INSERT INTO t (i) VALUES (2.0)",
                   "INSERT INTO t (i) VALUES (7 / 2)", "INSERT INTO t (i) VALUES (1 + 0.0)"])
        self.check("SELECT COUNT(*) FROM t", [(0,)])
        self.assertEqual(self.db.execute("INSERT INTO t (i) VALUES (-5)").rowcount, 1)
        self.check("SELECT i FROM t", [(-5,)])

    def test_DML_01b_int_column_rejects_in_update(self):
        """R-DML-01 (UPDATE)."""
        self.make_t()
        self.ok("INSERT INTO t (i) VALUES (1)")
        self.errs(["UPDATE t SET i = 1.5", "UPDATE t SET i = TRUE", "UPDATE t SET i = '2'",
                   "UPDATE t SET i = 4 / 2"])
        self.check("SELECT i FROM t", [(1,)])
        self.ok("UPDATE t SET i = 1 + 1")
        self.check("SELECT i FROM t", [(2,)])

    def test_DML_01c_int_accepts_zero_and_large(self):
        """R-DML-01: boundaries 0, negative, large."""
        self.make_t()
        self.ok("INSERT INTO t (i) VALUES (0), (-1), (2147483648), (-2147483649)")
        self.check("SELECT i FROM t", [(0,), (-1,), (2147483648,), (-2147483649,)])

    def test_DML_02_real_column_stores_float(self):
        """R-DML-02 / AC-DML-02."""
        self.make_t()
        self.ok("INSERT INTO t (r) VALUES (1)")
        res = self.db.execute("SELECT r FROM t")
        self.assertEqual(res.rows, [(1.0,)])
        self.assertIs(type(res.rows[0][0]), float)
        self.ok("INSERT INTO t (r) VALUES (2.5)")
        self.errs(["INSERT INTO t (r) VALUES ('x')", "INSERT INTO t (r) VALUES (TRUE)"])
        self.check("SELECT r FROM t", [(1.0,), (2.5,)])

    def test_DML_02b_real_update_converts_int(self):
        """R-DML-02 (UPDATE): int assigned to REAL becomes float."""
        self.make_t()
        self.ok("INSERT INTO t (r) VALUES (0.5)")
        self.ok("UPDATE t SET r = 3")
        self.check("SELECT r FROM t", [(3.0,)])
        self.ok("UPDATE t SET r = 1 + 1")
        self.check("SELECT r FROM t", [(2.0,)])
        self.err("UPDATE t SET r = 'q'")
        self.err("UPDATE t SET r = FALSE")
        self.check("SELECT r FROM t", [(2.0,)])

    def test_DML_03_text_column(self):
        """R-DML-03 / AC-DML-03."""
        self.make_t()
        self.ok("INSERT INTO t (s) VALUES ('ok')")
        self.ok("INSERT INTO t (s) VALUES ('')")
        self.errs(["INSERT INTO t (s) VALUES (1)", "INSERT INTO t (s) VALUES (TRUE)",
                   "INSERT INTO t (s) VALUES (1.5)", "UPDATE t SET s = 1"])
        self.check("SELECT s FROM t", [("ok",), ("",)])

    def test_DML_04_bool_column(self):
        """R-DML-04 / AC-DML-04."""
        self.make_t()
        self.ok("INSERT INTO t (b) VALUES (TRUE),(FALSE),(NULL)", rowcount=3)
        self.errs(["INSERT INTO t (b) VALUES (1)", "INSERT INTO t (b) VALUES (0)",
                   "INSERT INTO t (b) VALUES ('true')", "UPDATE t SET b = 1", "UPDATE t SET b = 'x'"])
        self.check("SELECT b FROM t", [(True,), (False,), (None,)])
        self.ok("UPDATE t SET b = 1 = 1 WHERE b IS NULL")
        self.check("SELECT b FROM t", [(True,), (False,), (True,)])

    def test_DML_05_null_and_not_null(self):
        """R-DML-05 / AC-DML-05."""
        self.ok("CREATE TABLE n (a INT PRIMARY KEY, b TEXT NOT NULL, c TEXT)")
        self.err("INSERT INTO n VALUES (NULL,'x',NULL)")
        self.err("INSERT INTO n VALUES (1,NULL,NULL)")
        self.ok("INSERT INTO n VALUES (1,'x',NULL)")
        self.err("UPDATE n SET b = NULL")
        self.err("UPDATE n SET a = NULL")
        self.ok("UPDATE n SET c = NULL")
        self.check("SELECT a, b, c FROM n", [(1, "x", None)])

    def test_DML_05b_nullable_columns_accept_null_for_every_type(self):
        """R-DML-05."""
        self.make_t()
        self.ok("INSERT INTO t VALUES (NULL, NULL, NULL, NULL)")
        self.check("SELECT * FROM t", [(None, None, None, None)])

    def test_DML_05c_empty_string_zero_false_are_not_null(self):
        """R-DML-05 trap: '' / 0 / FALSE are legal for NOT NULL columns."""
        self.ok("CREATE TABLE n (a INT NOT NULL, b TEXT NOT NULL, c BOOL NOT NULL)")
        self.ok("INSERT INTO n VALUES (0, '', FALSE)")
        self.check("SELECT * FROM n", [(0, "", False)])
        self.check("SELECT a IS NULL, b IS NULL, c IS NULL FROM n", [(False, False, False)])

    def test_DML_05d_pk_implies_not_null_when_omitted(self):
        """R-DML-05: omitted PRIMARY KEY column is an error."""
        self.ok("CREATE TABLE p (k INT PRIMARY KEY, v INT)")
        self.err("INSERT INTO p (v) VALUES (1)")
        self.check("SELECT COUNT(*) FROM p", [(0,)])

    # ------------------------------------------------------------ PK
    def test_DML_06_primary_key_unique(self):
        """R-DML-06 / AC-DML-06."""
        self.ok("CREATE TABLE n (a INT PRIMARY KEY, b TEXT NOT NULL, c TEXT)")
        self.ok("INSERT INTO n VALUES (1,'x',NULL)")
        self.err("INSERT INTO n VALUES (1,'y',NULL)")
        self.err("INSERT INTO n VALUES (2,'a',NULL),(3,'b',NULL),(2,'c',NULL)")
        self.check("SELECT COUNT(*) FROM n", [(1,)])
        self.check("SELECT a, b FROM n", [(1, "x")])

    def test_DML_06b_duplicate_against_existing_inside_multirow(self):
        """R-DML-06, R-DML-10: bad row last -> good rows not inserted."""
        self.ok("CREATE TABLE p (id INT PRIMARY KEY)")
        self.ok("INSERT INTO p VALUES (5)")
        self.err("INSERT INTO p VALUES (1),(2),(5)")
        self.check("SELECT id FROM p", [(5,)])
        self.ok("INSERT INTO p VALUES (1),(2)")
        self.check("SELECT id FROM p", [(5,), (1,), (2,)])

    def test_DML_06c_pk_one_vs_one_point_zero_collide(self):
        """R-DML-06, R-DML-02: REAL PK stores floats, so 1 and 1.0 are the same key."""
        self.ok("CREATE TABLE p (k REAL PRIMARY KEY)")
        self.ok("INSERT INTO p VALUES (1)")
        self.err("INSERT INTO p VALUES (1.0)")
        self.check("SELECT k FROM p", [(1.0,)])

    def test_DML_06d_pk_zero_is_a_valid_distinct_key(self):
        """R-DML-06 boundary: key 0 and FALSE-like confusion."""
        self.ok("CREATE TABLE p (k INT PRIMARY KEY)")
        self.ok("INSERT INTO p VALUES (0)")
        self.ok("INSERT INTO p VALUES (1)")
        self.err("INSERT INTO p VALUES (0)")
        self.check("SELECT k FROM p", [(0,), (1,)])

    def test_DML_06e_bool_pk_two_values_only(self):
        """R-DML-06: BOOL PK, TRUE and 1-like confusion."""
        self.ok("CREATE TABLE p (k BOOL PRIMARY KEY)")
        self.ok("INSERT INTO p VALUES (TRUE)")
        self.ok("INSERT INTO p VALUES (FALSE)")
        self.err("INSERT INTO p VALUES (TRUE)")
        self.err("INSERT INTO p VALUES (FALSE)")
        self.check("SELECT k FROM p", [(True,), (False,)])

    # ------------------------------------------------------------ INSERT shape
    def test_DML_07_insert_column_list(self):
        """R-DML-07 / AC-DML-07."""
        self.load_emp()
        self.ok("INSERT INTO emp (name, id) VALUES ('zed', 7)")
        self.check("SELECT id, name, dept_id, sal FROM emp WHERE id = 7", [(7, "zed", None, None)])
        self.err("INSERT INTO emp (dept_id) VALUES (1)")
        self.ok("INSERT INTO emp VALUES (8,'x',1,1)")
        self.check("SELECT id, name, dept_id, sal FROM emp WHERE id = 8", [(8, "x", 1, 1)])
        self.check("SELECT COUNT(*) FROM emp", [(6,)])

    def test_DML_07b_column_list_maps_by_name_not_position(self):
        """R-DML-07."""
        self.load_emp()
        self.ok("INSERT INTO emp (sal, name, id) VALUES (9, 'q', 11), (8, 'r', 12)")
        self.check("SELECT id, name, dept_id, sal FROM emp WHERE id > 10 ORDER BY id",
                   [(11, "q", None, 9), (12, "r", None, 8)])

    def test_DML_07c_column_list_is_case_insensitive(self):
        """R-DML-07, R-API-06."""
        self.load_emp()
        self.ok("INSERT INTO EMP (ID, NAME) VALUES (20, 'k')")
        self.check("SELECT id, name FROM emp WHERE id = 20", [(20, "k")])

    def test_DML_07d_omitted_columns_are_null_not_zero_or_empty(self):
        """R-DML-07."""
        self.make_t()
        self.ok("INSERT INTO t (i) VALUES (3)")
        self.check("SELECT i, r, s, b FROM t", [(3, None, None, None)])
        self.check("SELECT COUNT(*) FROM t WHERE s IS NULL AND r IS NULL AND b IS NULL", [(1,)])

    def test_DML_08_wrong_value_count(self):
        """R-DML-08 / AC-DML-08."""
        self.load_emp()
        self.errs(["INSERT INTO emp VALUES (9,'x',1)", "INSERT INTO emp VALUES (9,'x',1,1,1)",
                   "INSERT INTO emp (id, name) VALUES (9)", "INSERT INTO emp (id, name) VALUES (9,'a',1)",
                   "INSERT INTO emp (id, name) VALUES (9,'a'),(10)", "INSERT INTO emp VALUES ()"])
        self.check("SELECT COUNT(*) FROM emp", [(4,)])

    def test_DML_09_values_are_constant_expressions(self):
        """R-DML-09 / AC-DML-09."""
        self.make_t()
        self.ok("INSERT INTO t (i, s) VALUES (1 + 2 * 3, 'a' || 'b')")
        self.check("SELECT i, s FROM t", [(7, "ab")])
        self.ok("INSERT INTO t (i) VALUES (-(2+3))")
        self.check("SELECT i FROM t ORDER BY i", [(-5,), (7,)])
        self.ok("INSERT INTO t (r) VALUES (10 / 4)")
        self.check("SELECT r FROM t WHERE r IS NOT NULL", [(2.5,)])

    def test_DML_09b_column_refs_and_aggregates_rejected_in_values(self):
        """R-DML-09."""
        self.make_t()
        self.errs(["INSERT INTO t (i) VALUES (i)", "INSERT INTO t (s) VALUES (s || 'x')",
                   "INSERT INTO t (i) VALUES (COUNT(*))", "INSERT INTO t (i) VALUES (t.i)",
                   "INSERT INTO t (i) VALUES (1 + i)", "INSERT INTO t (i) VALUES (SUM(1))"])
        self.check("SELECT COUNT(*) FROM t", [(0,)])

    def test_DML_09c_string_quote_escape_roundtrip(self):
        """R-DML-09, R-EXPR-02."""
        self.make_t()
        self.ok("INSERT INTO t (s) VALUES ('it''s'), (''), ('a--b')")
        self.check("SELECT s FROM t", [("it's",), ("",), ("a--b",)])

    # ------------------------------------------------------------ atomicity
    def test_DML_10_failed_insert_changes_nothing(self):
        """R-DML-10 / AC-DML-10."""
        self.load_emp()
        self.err("INSERT INTO emp VALUES (10,'a',1,1),(11,NULL,1,1)")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])
        self.err("INSERT INTO emp VALUES (10,'a',1,1),(11,'b',1,1.5)")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])
        self.check("SELECT id FROM emp WHERE id >= 10", [])

    def test_DML_10b_failed_insert_does_not_burn_primary_keys(self):
        """R-DML-10: key of a rolled-back row can be inserted later."""
        self.load_emp()
        self.err("INSERT INTO emp VALUES (10,'a',1,1),(11,NULL,1,1)")
        self.ok("INSERT INTO emp VALUES (10,'a',1,1)")
        self.check("SELECT id FROM emp WHERE id >= 10", [(10,)])

    def test_DML_10c_runtime_error_in_later_row_value_expression(self):
        """R-DML-10: error evaluating the 3rd row's expression leaves table empty."""
        self.make_t()
        self.err("INSERT INTO t (i) VALUES (1), (2), (1 / 0)")
        self.check("SELECT COUNT(*) FROM t", [(0,)])

    def test_DML_16_insert_rowcount(self):
        """R-DML-16."""
        self.make_t()
        self.assertEqual(self.db.execute("INSERT INTO t (i) VALUES (1)").rowcount, 1)
        self.assertEqual(self.db.execute("INSERT INTO t (i) VALUES (1),(2),(3)").rowcount, 3)

    # ------------------------------------------------------------ UPDATE
    def test_DML_11_update_basic(self):
        """R-DML-11 / AC-DML-11."""
        self.load_emp()
        self.assertEqual(self.db.execute("UPDATE emp SET sal = sal + 1 WHERE dept_id = 1").rowcount, 2)
        self.check("SELECT sal FROM emp ORDER BY id", [(101,), (201,), (None,), (50,)])
        self.err("UPDATE emp SET sal = 'x'")
        self.ok("UPDATE emp SET name = 'z', sal = 0 WHERE id = 4")
        self.check("SELECT name, sal FROM emp WHERE id = 4", [("z", 0)])
        self.assertEqual(self.db.execute("UPDATE emp SET sal = 9").rowcount, 4)
        self.check("SELECT sal FROM emp ORDER BY id", [(9,), (9,), (9,), (9,)])

    def test_DML_11b_update_with_text_expression(self):
        """R-DML-11."""
        self.load_emp()
        self.ok("UPDATE emp SET name = name || '!' WHERE id <= 2")
        self.check("SELECT name FROM emp ORDER BY id", [("ann!",), ("bob!",), ("cy",), ("di",)])

    def test_DML_12_update_rhs_sees_old_values(self):
        """R-DML-12 / AC-DML-12."""
        self.ok("CREATE TABLE s (a INT, b INT)")
        self.ok("INSERT INTO s VALUES (1,2)")
        self.assertEqual(self.db.execute("UPDATE s SET a = b, b = a").rowcount, 1)
        self.check("SELECT a, b FROM s", [(2, 1)])
        self.ok("UPDATE s SET a = a + 1, b = a")
        self.check("SELECT a, b FROM s", [(3, 2)])

    def test_DML_13_update_atomic_and_final_state_uniqueness(self):
        """R-DML-13 / AC-DML-13."""
        self.ok("CREATE TABLE p (id INT PRIMARY KEY)")
        self.ok("INSERT INTO p VALUES (1),(2)")
        self.assertEqual(self.db.execute("UPDATE p SET id = id + 1").rowcount, 2)
        self.check("SELECT id FROM p", [(2,), (3,)])
        self.err("UPDATE p SET id = 5")
        self.check("SELECT id FROM p", [(2,), (3,)])

    def test_DML_13b_update_runtime_error_midway_changes_nothing(self):
        """R-DML-13 / AC-DML-13: 10 / 0 hits the second row."""
        self.ok("CREATE TABLE zr (x REAL)")
        self.ok("INSERT INTO zr VALUES (5),(0),(2)")
        self.err("UPDATE zr SET x = 10 / x")
        self.check("SELECT x FROM zr", [(5.0,), (0.0,), (2.0,)])

    def test_DML_13c_update_swap_of_pks_is_legal(self):
        """R-DML-13: 3 - id maps 1->2 and 2->1; final state is unique."""
        self.ok("CREATE TABLE p (id INT PRIMARY KEY)")
        self.ok("INSERT INTO p VALUES (1),(2)")
        self.ok("UPDATE p SET id = 3 - id")
        self.check("SELECT id FROM p", [(2,), (1,)])
        self.err("INSERT INTO p VALUES (1)")
        self.err("INSERT INTO p VALUES (2)")
        self.ok("INSERT INTO p VALUES (3)")

    def test_DML_13d_update_partial_assignment_failure_is_atomic(self):
        """R-DML-13: second assignment violates NOT NULL -> first not applied either."""
        self.load_emp()
        self.err("UPDATE emp SET sal = sal + 1, name = NULL WHERE id = 1")
        self.check("SELECT id, name, sal FROM emp ORDER BY id",
                   [(1, "ann", 100), (2, "bob", 200), (3, "cy", None), (4, "di", 50)])

    def test_DML_13e_update_type_error_on_late_row_changes_nothing(self):
        """R-DML-13: sal + name is a type error on the first row; also check no partial update."""
        self.load_emp()
        self.err("UPDATE emp SET sal = name")
        self.check("SELECT sal FROM emp ORDER BY id", [(100,), (200,), (None,), (50,)])

    def test_DML_13f_update_pk_to_existing_other_row_key_fails(self):
        """R-DML-13: moving only one row onto another's key."""
        self.ok("CREATE TABLE p (id INT PRIMARY KEY, v INT)")
        self.ok("INSERT INTO p VALUES (1, 10), (2, 20)")
        self.err("UPDATE p SET id = 2 WHERE v = 10")
        self.check("SELECT id, v FROM p", [(1, 10), (2, 20)])
        self.ok("UPDATE p SET id = 3 WHERE v = 10")
        self.check("SELECT id, v FROM p", [(3, 10), (2, 20)])

    def test_DML_14_update_rowcount_is_rows_matched(self):
        """R-DML-14 / AC-DML-14."""
        self.ok("CREATE TABLE p (id INT PRIMARY KEY)")
        self.ok("INSERT INTO p VALUES (2),(3)")
        self.assertEqual(self.db.execute("UPDATE p SET id = id WHERE id > 0").rowcount, 2)
        self.assertEqual(self.db.execute("UPDATE p SET id = 1 WHERE id = 99").rowcount, 0)
        self.check("SELECT id FROM p", [(2,), (3,)])

    def test_DML_14b_update_null_condition_does_not_match(self):
        """R-DML-14, R-EXPR-06 / AC-DML-14."""
        self.load_emp()
        self.assertEqual(self.db.execute("UPDATE emp SET name = 'q' WHERE sal > 60").rowcount, 2)
        self.check("SELECT name FROM emp ORDER BY id", [("q",), ("q",), ("cy",), ("di",)])

    def test_DML_17_update_keeps_row_position(self):
        """R-DML-17."""
        self.load_emp()
        self.ok("UPDATE emp SET sal = 0 WHERE id = 3")
        self.check("SELECT id, sal FROM emp", [(1, 100), (2, 200), (3, 0), (4, 50)])
        self.ok("UPDATE emp SET id = 30 WHERE id = 1")
        self.check("SELECT id FROM emp", [(30,), (2,), (3,), (4,)])

    # ------------------------------------------------------------ DELETE
    def test_DML_15_delete(self):
        """R-DML-15 / AC-DML-15."""
        self.load_emp()
        self.assertEqual(self.db.execute("DELETE FROM emp WHERE sal > 60").rowcount, 2)
        self.check("SELECT id FROM emp", [(3,), (4,)])
        self.assertEqual(self.db.execute("DELETE FROM emp WHERE dept_id = 99").rowcount, 0)
        self.assertEqual(self.db.execute("DELETE FROM emp").rowcount, 2)
        self.check("SELECT * FROM emp", [], ["id", "name", "dept_id", "sal"])
        self.err("DELETE FROM nope")

    def test_DML_15b_delete_where_null_or_false_keeps_row(self):
        """R-DML-15, R-EXPR-06: NULL condition rows survive."""
        self.load_emp()
        self.assertEqual(self.db.execute("DELETE FROM emp WHERE NOT (sal > 60)").rowcount, 1)
        self.check("SELECT id FROM emp", [(1,), (2,), (3,)])
        self.assertEqual(self.db.execute("DELETE FROM emp WHERE NULL").rowcount, 0)
        self.assertEqual(self.db.execute("DELETE FROM emp WHERE FALSE").rowcount, 0)
        self.assertEqual(self.db.execute("DELETE FROM emp WHERE TRUE").rowcount, 3)

    def test_DML_15c_delete_error_in_where_is_atomic(self):
        """R-DML-15, R-ERR-04: type error on a row aborts the whole delete."""
        self.load_emp()
        self.err("DELETE FROM emp WHERE name + 1 > 0")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])

    def test_DML_15d_delete_frees_primary_key(self):
        """R-DML-15, R-DML-06."""
        self.load_emp()
        self.ok("DELETE FROM emp WHERE id = 2")
        self.ok("INSERT INTO emp VALUES (2,'bob2',1,1)")
        self.check("SELECT id, name FROM emp", [(1, "ann"), (3, "cy"), (4, "di"), (2, "bob2")])
        self.err("INSERT INTO emp VALUES (3,'dup',1,1)")

    def test_DML_17b_insert_appends_and_delete_preserves_order(self):
        """R-DML-17 / AC-DML-16."""
        self.load_emp()
        self.ok("DELETE FROM emp WHERE id = 1")
        self.ok("INSERT INTO emp VALUES (1,'ann',1,100)")
        self.check("SELECT id FROM emp", [(2,), (3,), (4,), (1,)])

    def test_DML_18_empty_table_dml(self):
        """R-DML-11/15 boundary: UPDATE/DELETE on empty table affect 0 rows."""
        self.make_t()
        self.assertEqual(self.db.execute("UPDATE t SET i = 1").rowcount, 0)
        self.assertEqual(self.db.execute("DELETE FROM t").rowcount, 0)
        self.check("SELECT * FROM t", [], ["i", "r", "s", "b"])


if __name__ == "__main__":
    unittest.main()
