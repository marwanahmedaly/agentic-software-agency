import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import Database, SQLError, Result, SQLTestCase, SRC_DIR  # noqa: E402


class ApiTests(SQLTestCase):
    def test_API_01_exports_and_result_shape(self):
        """R-API-01, R-API-02: SELECT 1 + 1 AS two."""
        res = self.check("SELECT 1 + 1 AS two", [(2,)], ["two"])
        self.assertEqual(res.rowcount, 1)
        self.assertIs(type(res.columns), list)
        self.assertIs(type(res.rows), list)
        self.assertIs(type(res.rows[0]), tuple)
        self.assertIs(type(res.rowcount), int)

    def test_API_02_rowcounts(self):
        """R-API-03 / AC-API-02."""
        self.load_emp()
        self.assertEqual(self.db.execute("INSERT INTO emp VALUES (5,'ed',1,1),(6,'flo',1,2)").rowcount, 2)
        self.assertEqual(self.db.execute("UPDATE emp SET sal = 0 WHERE dept_id = 1").rowcount, 4)
        self.assertEqual(self.db.execute("DELETE FROM emp WHERE id > 4").rowcount, 2)
        self.assertEqual(self.db.execute("CREATE TABLE q (a INT)").rowcount, 0)
        self.assertEqual(self.db.execute("SELECT * FROM q").rowcount, 0)
        self.assertEqual(self.db.execute("SELECT * FROM emp").rowcount, 4)
        self.assertEqual(self.db.execute("DROP TABLE q").rowcount, 0)

    def test_API_03_semicolon_rules(self):
        """R-API-05 / AC-API-03."""
        self.check("SELECT 1;", [(1,)])
        self.check("SELECT 1 ; ", [(1,)])
        self.err("SELECT 1; SELECT 2")
        self.err("SELECT 1;;")
        self.err("SELECT 1 SELECT 2")

    def test_API_03b_two_statements_not_partially_executed(self):
        """R-API-05: a rejected two-statement call must not run the first statement."""
        self.err("CREATE TABLE t (a INT); CREATE TABLE u (a INT)")
        self.err("SELECT * FROM t")
        self.err("SELECT * FROM u")

    def test_API_04_case_insensitivity_and_declared_casing(self):
        """R-API-06, R-API-07 / AC-API-04."""
        self.ok("CREATE TABLE Emp2 (Id INT, Nm TEXT)")
        self.ok("insert into EMP2 values (1,'x')")
        self.check("SELECT ID, nm, EMP2.id FROM emp2", [(1, "x", 1)], ["Id", "Nm", "Id"])
        self.check("SeLeCt 1", [(1,)])
        self.check("select Id from EMP2 WhErE nM = 'x'", [(1,)], ["Id"])

    def test_API_05_comments_are_whitespace(self):
        """R-API-08 / AC-API-05."""
        self.check("SELECT 1 -- trailing", [(1,)])
        self.check("SELECT -- c\n 2", [(2,)])
        self.check("SELECT 'a--b'", [("a--b",)])
        self.err("SELECT --1")
        self.check("SELECT 1 + -- note\n 2", [(3,)])
        self.check("-- lead\nSELECT 4", [(4,)])

    def test_API_06_empty_input(self):
        """R-API-09 / AC-API-06."""
        self.errs(["", "   \n\t", "-- only a comment", ";", "  ;  ", "\n"])

    def test_API_07_double_quotes_rejected(self):
        """R-API-10 / AC-API-07."""
        self.errs(['SELECT "a"', 'CREATE TABLE "t" (a INT)', 'SELECT 1 AS "q"'])
        self.check("SELECT '\"'", [('"',)])

    def test_API_08_non_select_results_empty(self):
        """R-API-11 / AC-API-08."""
        self.load_emp()
        stmts = [
            "CREATE TABLE z (a INT)", "INSERT INTO z VALUES (1)", "UPDATE z SET a = 2",
            "DELETE FROM z", "DROP TABLE z", "BEGIN", "COMMIT", "BEGIN", "ROLLBACK",
        ]
        for s in stmts:
            with self.subTest(sql=s):
                res = self.db.execute(s)
                self.assertEqual(res.columns, [])
                self.assertEqual(res.rows, [])

    def test_API_09_result_rows_are_isolated_from_state(self):
        """R-API-12 / AC-API-09."""
        self.load_emp()
        r = self.db.execute("SELECT id FROM emp ORDER BY id")
        r.rows.append((99,))
        r.rows[0:1] = []
        self.check("SELECT COUNT(*) FROM emp", [(4,)])
        self.check("SELECT id FROM emp ORDER BY id", [(1,), (2,), (3,), (4,)])
        r2 = self.db.execute("SELECT id FROM emp")
        self.db.execute("INSERT INTO emp VALUES (9,'z',NULL,NULL)")
        self.assertEqual(r2.rows, [(1,), (2,), (3,), (4,)])
        self.assertEqual(r2.rowcount, 4)

    def test_API_09b_later_update_and_delete_do_not_change_held_result(self):
        """R-API-12."""
        self.load_emp()
        r = self.db.execute("SELECT id, name, sal FROM emp ORDER BY id")
        self.db.execute("UPDATE emp SET name = 'zzz', sal = 0")
        self.db.execute("DELETE FROM emp WHERE id = 1")
        self.assertEqual(r.rows, [(1, "ann", 100), (2, "bob", 200), (3, "cy", None), (4, "di", 50)])

    def test_API_09c_two_selects_return_distinct_lists(self):
        """R-API-12: each Result owns a fresh rows list."""
        self.load_emp()
        a = self.db.execute("SELECT id FROM emp")
        b = self.db.execute("SELECT id FROM emp")
        self.assertIsNot(a.rows, b.rows)
        a.rows.clear()
        self.assertEqual(len(b.rows), 4)

    def test_API_10_value_mapping(self):
        """R-API-13 / AC-API-10."""
        res = self.db.execute("SELECT 1, 1.5, 'a', TRUE, NULL")
        self.assertEqual(res.rows, [(1, 1.5, "a", True, None)])
        row = res.rows[0]
        self.assertIs(type(row[0]), int)
        self.assertIs(type(row[1]), float)
        self.assertIs(type(row[2]), str)
        self.assertIs(type(row[3]), bool)
        self.assertIsNone(row[4])
        self.assertIs(type(self.db.execute("SELECT 1 = 1").rows[0][0]), bool)
        self.assertIs(type(self.db.execute("SELECT 1 + 1").rows[0][0]), int)

    def test_API_10b_stored_values_keep_python_types(self):
        """R-API-13: INT column never returns bool; BOOL column returns real bool; REAL float."""
        self.ok("CREATE TABLE t (i INT, r REAL, s TEXT, b BOOL)")
        self.ok("INSERT INTO t VALUES (1, 2, 'x', TRUE), (0, 2.5, '', FALSE), (NULL, NULL, NULL, NULL)")
        self.check("SELECT * FROM t", [(1, 2.0, "x", True), (0, 2.5, "", False), (None, None, None, None)])

    def test_API_11_databases_do_not_share_state(self):
        """R-API-14 / AC-API-11."""
        other = Database()
        self.ok("CREATE TABLE a (x INT)")
        self.err("SELECT * FROM a", db=other)
        other.execute("CREATE TABLE a (x TEXT)")
        self.ok("INSERT INTO a VALUES (1)")
        self.check("SELECT * FROM a", [], ["x"], db=other)

    def test_API_11b_transaction_state_not_shared(self):
        """R-API-14."""
        other = Database()
        self.ok("BEGIN")
        self.err("ROLLBACK", db=other)
        other.execute("BEGIN")
        self.ok("COMMIT")
        self.ok("ROLLBACK", db=other)

    def test_API_12_sqlerror_class(self):
        """R-API-04 / AC-API-12."""
        self.assertTrue(issubclass(SQLError, Exception))
        self.err("SELECT")

    def test_API_13_keywords_case_variants(self):
        """R-API-06: every statement keyword is case-insensitive."""
        self.ok("create table T1 (A int primary key not null, b Text)")
        self.ok("InSeRt InTo t1 VaLuEs (1, 'x'), (2, NULL)", rowcount=2)
        self.check("sElEcT dIsTiNcT a FrOm T1 wHeRe A BeTwEeN 1 aNd 2 oRdEr By a dEsC lImIt 5 oFfSeT 0",
                   [(2,), (1,)], ["A"])
        self.ok("uPdAtE t1 sEt B = 'y' wHeRe a = 1", rowcount=1)
        self.ok("dElEtE fRoM t1 wHeRe a = 2", rowcount=1)
        self.ok("dRoP tAbLe T1")

    def test_API_14_whitespace_variants(self):
        """R-API-05/08: tabs, newlines, CR as whitespace."""
        self.check("SELECT\t1\r\n+\n2\t", [(3,)])

    def test_QUAL_01_forbidden_module_absent(self):
        """R-QUAL-01, R-QUAL-02: sources never mention the forbidden module; import does not load it."""
        needle = "".join(("sql", "ite", "3"))      # a call, so the compiler cannot fold it into one literal
        hits = []
        for root, _dirs, files in os.walk(SRC_DIR):
            for f in files:
                if f.endswith(".py"):
                    with open(os.path.join(root, f), encoding="utf-8") as fh:
                        if needle in fh.read().lower():
                            hits.append(os.path.join(root, f))
        self.assertEqual(hits, [])
        code = ("import sys; sys.path.insert(0, %r); import minisql; "
                "db = minisql.Database(); db.execute('SELECT 1'); "
                "print(%r in sys.modules)" % (SRC_DIR, needle))
        out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)

    def test_QUAL_02_package_exports(self):
        """R-API-01, R-QUAL-03."""
        import minisql
        self.assertTrue(hasattr(minisql, "Database"))
        self.assertTrue(hasattr(minisql, "SQLError"))
        self.assertTrue(hasattr(minisql, "Result"))
        self.assertTrue(os.path.isfile(os.path.join(SRC_DIR, "minisql", "__init__.py")))
        self.assertIs(minisql.Database, Database)
        self.assertIsInstance(Database().execute("SELECT 1"), Result)


if __name__ == "__main__":
    unittest.main()
