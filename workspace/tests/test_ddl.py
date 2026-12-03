import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402


class DdlTests(SQLTestCase):
    def test_DDL_01_create_table_and_columns(self):
        """R-DDL-01 / AC-DDL-01."""
        res = self.db.execute("CREATE TABLE t (a INT PRIMARY KEY NOT NULL, b REAL, c TEXT, d BOOL)")
        self.assertEqual(res.rowcount, 0)
        self.check("SELECT * FROM t", [], ["a", "b", "c", "d"])

    def test_DDL_01b_all_types_accept_matching_values(self):
        """R-DDL-01: each TYPE keyword creates a usable column."""
        self.ok("CREATE TABLE t (a int, b real, c text, d bool)")
        self.ok("INSERT INTO t VALUES (1, 1.5, 'x', TRUE)")
        self.check("SELECT * FROM t", [(1, 1.5, "x", True)], ["a", "b", "c", "d"])

    def test_DDL_01c_single_column_table(self):
        """R-DDL-01."""
        self.ok("CREATE TABLE one (only_col TEXT)")
        self.check("SELECT * FROM one", [], ["only_col"])

    def test_DDL_01d_declared_casing_reported(self):
        """R-API-07, R-DDL-01."""
        self.ok("CREATE TABLE Mixed (CamelCol INT, lower_col TEXT, UPPER INT)")
        self.check("SELECT * FROM mixed", [], ["CamelCol", "lower_col", "UPPER"])
        self.check("SELECT camelcol, LOWER_COL FROM MIXED", [], ["CamelCol", "lower_col"])

    def test_DDL_02_create_existing_table(self):
        """R-DDL-02 / AC-DDL-02."""
        self.ok("CREATE TABLE t (a INT)")
        self.ok("INSERT INTO t VALUES (7)")
        self.err("CREATE TABLE t (a INT)")
        self.err("CREATE TABLE T (b TEXT)")
        self.check("SELECT * FROM t", [(7,)], ["a"])

    def test_DDL_03_drop_table(self):
        """R-DDL-03 / AC-DDL-03."""
        self.ok("CREATE TABLE t (a INT)")
        self.ok("INSERT INTO t VALUES (1)")
        res = self.db.execute("DROP TABLE t")
        self.assertEqual(res.rowcount, 0)
        self.err("SELECT * FROM t")
        self.ok("CREATE TABLE t (a INT)")
        self.check("SELECT * FROM t", [], ["a"])

    def test_DDL_03b_drop_unknown_and_twice(self):
        """R-DDL-03."""
        self.err("DROP TABLE nope")
        self.ok("CREATE TABLE t (a INT)")
        self.ok("DROP TABLE t")
        self.err("DROP TABLE t")

    def test_DDL_03c_drop_case_insensitive_and_recreate_with_new_schema(self):
        """R-DDL-03: name reusable with a different schema."""
        self.ok("CREATE TABLE t (a INT)")
        self.ok("INSERT INTO t VALUES (1)")
        self.ok("DROP TABLE T")
        self.ok("CREATE TABLE t (x TEXT, y TEXT)")
        self.check("SELECT * FROM t", [], ["x", "y"])
        self.err("SELECT a FROM t")

    def test_DDL_03d_drop_only_removes_named_table(self):
        """R-DDL-03."""
        self.load_both()
        self.ok("DROP TABLE dept")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])
        self.err("SELECT * FROM dept")

    def test_DDL_04_duplicate_column_names(self):
        """R-DDL-04 / AC-DDL-04."""
        self.err("CREATE TABLE t (a INT, a TEXT)")
        self.err("CREATE TABLE t (a INT, A INT)")
        self.err("CREATE TABLE t (x INT, b INT, B TEXT)")
        self.err("SELECT * FROM t")

    def test_DDL_05_primary_key_rules(self):
        """R-DDL-05 / AC-DDL-05."""
        self.err("CREATE TABLE t (a INT PRIMARY KEY, b INT PRIMARY KEY)")
        self.err("SELECT * FROM t")
        self.ok("CREATE TABLE t (a INT PRIMARY KEY, b INT)")
        self.ok("CREATE TABLE u (a INT, b INT)")

    def test_DDL_05b_text_primary_key_unique(self):
        """R-DDL-05, R-DML-06: PK works for non-INT types."""
        self.ok("CREATE TABLE t (k TEXT PRIMARY KEY, v INT)")
        self.ok("INSERT INTO t VALUES ('a', 1)")
        self.err("INSERT INTO t VALUES ('a', 2)")
        self.ok("INSERT INTO t VALUES ('A', 3)")
        self.check("SELECT k, v FROM t", [("a", 1), ("A", 3)])

    def test_DDL_06_unknown_names_in_every_statement(self):
        """R-DDL-06 / AC-DDL-06."""
        self.load_emp()
        self.errs([
            "SELECT zzz FROM emp", "SELECT * FROM nope", "INSERT INTO nope VALUES (1)",
            "INSERT INTO emp (zzz) VALUES (1)", "UPDATE emp SET zzz = 1", "UPDATE nope SET a = 1",
            "DELETE FROM nope", "SELECT 1 FROM emp WHERE zzz = 1", "DELETE FROM emp WHERE zzz = 1",
            "UPDATE emp SET sal = zzz", "UPDATE emp SET sal = 1 WHERE zzz = 1",
            "SELECT id FROM emp ORDER BY zzz", "SELECT id FROM emp GROUP BY zzz",
            "SELECT emp.zzz FROM emp", "INSERT INTO emp (id, name, zzz) VALUES (9,'x',1)",
        ])
        self.check("SELECT COUNT(*) FROM emp", [(4,)])

    def test_DDL_07_malformed_ddl(self):
        """R-DDL-07 / AC-DDL-07."""
        self.errs([
            "CREATE TABLE t (a VARCHAR)", "CREATE TABLE t ()", "CREATE TABLE t",
            "CREATE TABLE (a INT)", "DROP t", "DROP TABLE", "CREATE TABLE t (a)",
            "CREATE TABLE t (a INT,)", "CREATE TABLE t (a INT b INT)", "CREATE TABLE t (INT a)",
            "CREATE TABLE t (a INT", "CREATE TABLE t a INT)", "DROP TABLE t u",
        ])
        self.err("SELECT * FROM t")

    def test_DDL_08_omitted_not_null_column(self):
        """R-DDL-01 / AC-DDL-08."""
        self.ok("CREATE TABLE t (a INT NOT NULL, b TEXT)")
        self.err("INSERT INTO t (b) VALUES ('x')")
        self.check("SELECT COUNT(*) FROM t", [(0,)])

    def test_DDL_09_out_of_scope_ddl_rejected(self):
        """R-DDL-07 / Out of scope: only the documented forms are accepted."""
        self.errs([
            "CREATE TABLE IF NOT EXISTS t (a INT)", "DROP TABLE IF EXISTS t",
            "CREATE INDEX i ON t (a)", "ALTER TABLE t ADD c INT", "TRUNCATE t",
            "CREATE TABLE t (a INT UNIQUE)", "CREATE TABLE t (a INT DEFAULT 1)",
            "CREATE TABLE t (a INT, PRIMARY KEY (a))", "CREATE TABLE t (a INT CHECK (a > 0))",
            "CREATE TABLE t AS SELECT 1",
        ])


if __name__ == "__main__":
    unittest.main()
