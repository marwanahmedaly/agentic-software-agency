import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLError, SQLTestCase  # noqa: E402

EMP = [(1, "ann", 1, 100), (2, "bob", 1, 200), (3, "cy", 2, None), (4, "di", None, 50)]


class ErrorTests(SQLTestCase):
    def test_ERR_01_syntax_errors(self):
        """R-ERR-01 / AC-ERR-01: each is SQLError with a non-empty message."""
        self.load_emp()
        self.errs([
            "SELEC 1", "SELECT", "SELECT FROM emp", "SELECT 1 FROM", "SELECT 1 +", "SELECT (1", "SELECT 1)",
            "SELECT 'abc", "INSERT INTO emp", "INSERT emp VALUES (1)", "UPDATE emp", "UPDATE emp SET",
            "DELETE emp", "CREATE emp", "SELECT 1 2", "SELECT 1,", "SELECT * FROM emp WHERE", "SELECT 1 @ 2",
            "SELECT #", "foo", "SELECT 1 FROM emp GROUP", "SELECT 1 FROM emp ORDER id", "SELECT 1 LIMIT",
            "SELECT sum FROM emp",
        ])

    def test_ERR_01b_more_syntax_errors(self):
        """R-ERR-01: trailing comma, double operators, bad keywords, stray tokens."""
        self.load_emp()
        self.errs([
            "SELECT id, FROM emp", "SELECT id FROM emp WHERE id = ", "SELECT id FROM emp WHERE = 1",
            "SELECT id FROM emp ORDER BY", "SELECT id FROM emp GROUP BY", "SELECT id FROM emp HAVING",
            "SELECT * * FROM emp", "SELECT 1 * * 2", "SELECT id FROM emp emp2 emp3",
            "INSERT INTO emp VALUES", "INSERT INTO emp VALUES (1,", "INSERT INTO emp VALUES (1,2,3,4),",
            "INSERT INTO emp (id,) VALUES (1)", "INSERT INTO emp () VALUES ()", "UPDATE emp SET sal =",
            "UPDATE emp SET = 1", "UPDATE emp SET sal 1", "UPDATE SET sal = 1", "DELETE FROM", "DELETE FROM emp WHERE",
            "SELECT id FROM emp WHERE id BETWEEN 1", "SELECT id FROM emp WHERE id BETWEEN 1 AND",
            "SELECT id FROM emp WHERE id IN (1,", "SELECT id FROM emp WHERE id IN 1", "SELECT id FROM emp WHERE id LIKE",
            "SELECT id FROM emp WHERE id IS", "SELECT id FROM emp WHERE id IS NOT", "SELECT id FROM emp WHERE NOT",
            "SELECT id FROM emp WHERE (id = 1", "SELECT id FROM emp WHERE id = 1)", "SELECT id AS FROM emp",
            "SELECT 1 FROM emp JOIN dept ON", "SELECT .", "SELECT 1 .", "SELECT 1 FROM emp;;", "SELECT ,",
            "SELECT 1 FROM emp WHERE id = 1 AND", "SELECT 1 FROM emp WHERE id = 1 OR", "SELECT 1 ORDER BY",
            "SELECT 1 FROM emp LIMIT 1 LIMIT 2", "SELECT 1 FROM emp WHERE id = 1 WHERE id = 2",
            "SELECT COUNT(*) FROM", "SELECT * FROM emp ORDER BY id ASC DESC", "SELECT emp. FROM emp",
        ])
        self.check("SELECT COUNT(*) FROM emp", [(4,)])

    def test_ERR_02_runtime_errors(self):
        """R-ERR-01 / AC-ERR-02."""
        self.load_emp()
        self.errs(["SELECT 1 / 0", "SELECT 'a' + 1", "SELECT x FROM nope", "SELECT id FROM emp WHERE name + 1 > 0",
                   "SELECT 1 % 0", "SELECT -'a'", "SELECT 'a' < 1", "SELECT 1 AND 2", "SELECT 'a' LIKE 1",
                   "SELECT 1 || 2", "SELECT 1 BETWEEN 'a' AND 'b'"])

    def test_ERR_03_every_brief_error_category_maps_to_sqlerror(self):
        """R-API-04: syntax, unknown table/column, type, constraint, txn state, div by zero."""
        self.load_emp()
        cats = {
            "syntax": "SELECT FROM",
            "unknown table": "SELECT * FROM nope",
            "unknown column": "SELECT nope FROM emp",
            "type": "SELECT 1 + 'a'",
            "constraint pk": "INSERT INTO emp VALUES (1,'x',1,1)",
            "constraint not null": "INSERT INTO emp VALUES (9,NULL,1,1)",
            "column type": "INSERT INTO emp VALUES (9,'x',1,'z')",
            "txn state": "COMMIT",
            "div zero": "SELECT 1 / 0",
            "create existing": "CREATE TABLE emp (a INT)",
            "drop unknown": "DROP TABLE nope",
            "dup column": "CREATE TABLE d (a INT, a INT)",
            "two pk": "CREATE TABLE d (a INT PRIMARY KEY, b INT PRIMARY KEY)",
            "wrong count": "INSERT INTO emp VALUES (9)",
            "ambiguous": "SELECT id FROM emp e JOIN emp f ON TRUE",
            "agg misuse": "SELECT 1 FROM emp WHERE COUNT(*) > 0",
            "bare column": "SELECT name, COUNT(*) FROM emp",
        }
        for name, sql in cats.items():
            with self.subTest(category=name):
                self.err(sql)

    def test_ERR_04_unsupported_syntax(self):
        """R-ERR-01 / AC-ERR-07."""
        self.load_emp()
        self.load_dept()
        self.errs([
            "SELECT * FROM emp WHERE id IN (SELECT id FROM dept)", "SELECT UPPER(name) FROM emp",
            "SELECT CASE WHEN 1 THEN 1 END", "ALTER TABLE emp ADD c INT", "CREATE INDEX i ON emp (id)",
            "SELECT 1 UNION SELECT 2", "TRUNCATE emp", "INSERT INTO emp SELECT * FROM emp",
            "SELECT * FROM (SELECT 1)", "WITH x AS (SELECT 1) SELECT * FROM x", "SELECT LENGTH(name) FROM emp",
            "SELECT COALESCE(sal, 0) FROM emp", "SELECT ABS(-1)", "SELECT CAST(1 AS TEXT)",
            "SELECT name FROM emp WHERE name ILIKE 'a%'", "SELECT name FROM emp WHERE name LIKE 'a%' ESCAPE '\\'",
            "SELECT ?", "SELECT :x", "SELECT 1 & 1", "SELECT 1 | 1", "SELECT 2 ^ 2", "SELECT id FROM emp ORDER BY id NULLS FIRST",
            "INSERT INTO emp DEFAULT VALUES",
            "SELECT EXISTS (SELECT 1)", "SELECT id FROM emp EXCEPT SELECT id FROM dept",
            "SELECT id FROM emp INTERSECT SELECT id FROM dept",
            "BEGIN; COMMIT", "SELECT id FROM emp WHERE id = 1 ESCAPE 'x'",
        ])

    def test_ERR_05_failed_statement_leaves_state_identical(self):
        """R-ERR-04 / AC-ERR-05."""
        self.load_emp()
        before = self.dump("emp", " ORDER BY id")
        self.assertEqual(before, EMP)
        bad = [
            "INSERT INTO emp VALUES (1,'dup',1,1)", "UPDATE emp SET name = NULL", "UPDATE emp SET sal = 'x'",
            "DELETE FROM nope", "SELECT zz FROM emp", "INSERT INTO emp VALUES (9,'x')",
            "UPDATE emp SET id = 1", "UPDATE emp SET sal = sal / 0", "DELETE FROM emp WHERE sal / 0 > 1",
            "INSERT INTO emp VALUES (20,'a',1,1),(21,'b',1,'q')", "INSERT INTO emp VALUES (30,'a',1,1),(30,'b',1,1)",
            "UPDATE emp SET id = 7 WHERE id < 3", "DROP TABLE nope", "CREATE TABLE emp (a INT)",
        ]
        for sql in bad:
            with self.subTest(sql=sql):
                self.err(sql)
                self.assertEqual(self.dump("emp", " ORDER BY id"), before)
                self.assertEqual(self.dump("emp"), before)       # scan order too
        self.ok("INSERT INTO emp VALUES (9,'ok',1,1)")
        self.check("SELECT COUNT(*) FROM emp", [(5,)])

    def test_ERR_06_database_usable_after_many_errors(self):
        """R-ERR-04."""
        self.load_emp()
        for _ in range(50):
            self.err("SELECT FROM")
            self.err("INSERT INTO emp VALUES (1,'x',1,1)")
        self.check("SELECT id FROM emp ORDER BY id", [(1,), (2,), (3,), (4,)])

    def test_ERR_07_sqlerror_is_exception_with_message(self):
        """R-API-04, R-ERR-01."""
        with self.assertRaises(SQLError) as cm:
            self.db.execute("SELECT 1 / 0")
        self.assertIsInstance(cm.exception, Exception)
        self.assertIsInstance(str(cm.exception), str)
        self.assertNotEqual(str(cm.exception), "")
        with self.assertRaises(Exception):
            self.db.execute("")

    def test_ERR_08_numeric_literal_edge_cases_never_crash(self):
        """R-ERR-02 / AC-ERR-06: only a Result or SQLError may come out."""
        for sql in ["SELECT 99999999999999999999999999", "SELECT 1e5", "SELECT .5", "SELECT 5.", "SELECT 0x10",
                    "SELECT 1.2.3", "SELECT 1e", "SELECT 1.e5", "SELECT 00", "SELECT 1_000"]:
            with self.subTest(sql=sql):
                try:
                    self.db.execute(sql)
                except SQLError as e:
                    self.assertFalse(str(e).startswith("internal error:"), str(e))

    def test_ERR_09_unicode_text_and_identifiers(self):
        """R-ERR-02 / AC-ERR-04: non-ASCII is fine inside strings, an error elsewhere."""
        self.check("SELECT 'é'", [("é",)])
        self.err("SELECT é")
        self.check("SELECT '中文' || 'x'", [("中文x",)])

    def test_ERR_10_unterminated_and_stray_characters(self):
        """R-ERR-02."""
        self.check("SELECT ''''", [("'",)])        # '' is an escaped quote, so this is a valid one-character string
        self.errs(["SELECT 'abc", "SELECT '", "SELECT '''", "SELECT 1 @", "SELECT \x00", "SELECT 1;\x00",
                   "SELECT \x01 1", "SELECT 1 \\ 2", "SELECT `a`", "SELECT [a]", "SELECT {1}", "SELECT 1 ! 2", "SELECT 1 | 2"])

    def test_ERR_11_semantic_checks_independent_of_data(self):
        """R-DDL-06: unknown names raise even on an empty table."""
        self.ok("CREATE TABLE em (a INT)")
        self.errs(["SELECT b FROM em", "SELECT a FROM em WHERE b = 1", "SELECT a FROM em ORDER BY b",
                   "UPDATE em SET b = 1", "INSERT INTO em (b) VALUES (1)", "SELECT em2.a FROM em"])

    def test_ERR_12_insert_into_unknown_column_list_member(self):
        """R-DDL-06."""
        self.load_emp()
        self.err("INSERT INTO emp (id, name, nope) VALUES (9, 'x', 1)")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])


if __name__ == "__main__":
    unittest.main()
