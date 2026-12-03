"""Shared helpers for the minisql black-box suite.

Only the public API (Database, SQLError, Result) is used, except in
test_ast_contract.py which imports parser/ast_nodes (documented contract).
"""
import os
import sys
import unittest

_SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from minisql import Database, SQLError, Result  # noqa: E402

__all__ = ["Database", "SQLError", "Result", "SQLTestCase", "strict_rows",
           "EMP_ROWS", "DEPT_ROWS", "SRC_DIR"]

SRC_DIR = _SRC

EMP_ROWS = [(1, "ann", 1, 100), (2, "bob", 1, 200), (3, "cy", 2, None), (4, "di", None, 50)]
DEPT_ROWS = [(1, "eng"), (2, "ops"), (3, "hr")]


def _t(v):
    return (type(v).__name__, v)


def strict_rows(rows):
    """Rows with the exact Python type of every value (int vs bool vs float)."""
    return [tuple(_t(v) for v in r) for r in rows]


class SQLTestCase(unittest.TestCase):
    """Every test gets its own fresh Database in self.db."""

    def setUp(self):
        self.db = Database()

    # ---- fixtures -------------------------------------------------------
    def run_all(self, stmts, db=None):
        db = db or self.db
        for s in stmts:
            db.execute(s)

    def load_emp(self):
        self.run_all([
            "CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept_id INT, sal INT)",
            "INSERT INTO emp VALUES (1,'ann',1,100),(2,'bob',1,200),(3,'cy',2,NULL),(4,'di',NULL,50)",
        ])

    def load_dept(self):
        self.run_all([
            "CREATE TABLE dept (id INT PRIMARY KEY, dname TEXT)",
            "INSERT INTO dept VALUES (1,'eng'),(2,'ops'),(3,'hr')",
        ])

    def load_both(self):
        self.load_emp()
        self.load_dept()

    # ---- assertions -----------------------------------------------------
    def check(self, sql, rows, cols=None, db=None):
        """Execute sql; assert exact rows (with exact types), rowcount and optionally columns."""
        db = db or self.db
        res = db.execute(sql)
        self.assertIsInstance(res, Result, sql)
        self.assertIs(type(res.rows), list, sql)
        for r in res.rows:
            self.assertIs(type(r), tuple, sql)
        if cols is not None:
            self.assertEqual(res.columns, cols, sql)
        self.assertEqual(strict_rows(res.rows), strict_rows(rows), sql)
        self.assertEqual(res.rowcount, len(rows), sql)
        return res

    def check_unordered(self, sql, rows, db=None):
        db = db or self.db
        res = db.execute(sql)
        self.assertEqual(sorted(strict_rows(res.rows), key=repr),
                         sorted(strict_rows(rows), key=repr), sql)

    def count(self, sql_rowcount_target, db=None):
        """Return SELECT COUNT(*) FROM <table> as an int."""
        db = db or self.db
        return db.execute("SELECT COUNT(*) FROM " + sql_rowcount_target).rows[0][0]

    def dump(self, table, order="", db=None):
        db = db or self.db
        return db.execute("SELECT * FROM " + table + order).rows

    def err(self, sql, db=None):
        """Assert that sql raises SQLError (non-empty message, no safety-net marker)."""
        db = db or self.db
        with self.assertRaises(SQLError, msg=sql) as cm:
            db.execute(sql)
        msg = str(cm.exception)
        self.assertIsInstance(msg, str)
        self.assertNotEqual(msg, "", sql)
        self.assertFalse(msg.startswith("internal error:"), "%s -> %s" % (sql, msg))

    def errs(self, sqls, db=None):
        for s in sqls:
            with self.subTest(sql=s):
                self.err(s, db)

    def ok(self, sql, rowcount=None, db=None):
        db = db or self.db
        res = db.execute(sql)
        self.assertIsInstance(res, Result, sql)
        if rowcount is not None:
            self.assertEqual(res.rowcount, rowcount, sql)
        return res

    def val(self, expr, db=None):
        """Value of `SELECT <expr> AS x` (asserts the shape of the result)."""
        db = db or self.db
        res = db.execute("SELECT %s AS x" % expr)
        self.assertEqual(res.columns, ["x"], expr)
        self.assertEqual(len(res.rows), 1, expr)
        self.assertEqual(res.rowcount, 1, expr)
        self.assertIs(type(res.rows[0]), tuple, expr)
        return res.rows[0][0]

    def vals(self, pairs, db=None):
        """pairs of (expression, expected). Types must match exactly."""
        for expr, expected in pairs:
            with self.subTest(expr=expr):
                actual = self.val(expr, db)
                self.assertEqual((type(actual).__name__, actual),
                                 (type(expected).__name__, expected), expr)

    def expr_errs(self, exprs, db=None):
        for e in exprs:
            with self.subTest(expr=e):
                self.err("SELECT %s AS x" % e, db)
