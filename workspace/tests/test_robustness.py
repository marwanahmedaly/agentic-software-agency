import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import Database, SQLError, SQLTestCase  # noqa: E402

TOKENS = [
    "SELECT", "FROM", "WHERE", "GROUP", "BY", "HAVING", "ORDER", "LIMIT", "OFFSET", "JOIN", "LEFT", "OUTER", "INNER", "ON",
    "AS", "AND", "OR", "NOT", "IS", "NULL", "IN", "LIKE", "BETWEEN", "TRUE", "FALSE", "INSERT", "INTO", "VALUES",
    "UPDATE", "SET", "DELETE", "CREATE", "TABLE", "DROP", "DISTINCT", "ASC", "DESC", "COUNT", "SUM", "AVG", "MIN", "MAX",
    "PRIMARY", "KEY", "INT", "TEXT", "BEGIN", "COMMIT", "ROLLBACK", "(", ")", ",", ";", "*", "+", "-", "/", "%", "=", "<>",
    "!=", "<", ">", "<=", ">=", "||", ".", "emp", "dept", "id", "name", "sal", "dept_id", "dname", "e", "d", "1", "0", "42",
    "3.14", "'x'", "'a%'", "''", "'it''s'", "--", "\"", "@", "emp.id", "d.id", "COUNT(*)", "x", "t",
]

VALID = [
    "SELECT * FROM emp", "SELECT id, name FROM emp WHERE sal > 60 ORDER BY id DESC LIMIT 2 OFFSET 1",
    "SELECT dept_id, COUNT(*), SUM(sal), AVG(sal) FROM emp GROUP BY dept_id HAVING COUNT(*) > 0 ORDER BY 2",
    "SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id WHERE d.dname IS NULL",
    "SELECT DISTINCT dept_id FROM emp ORDER BY dept_id DESC",
    "SELECT name FROM emp WHERE name LIKE 'a%' AND id BETWEEN 1 AND 3 OR sal IN (1, 2, NULL)",
    "SELECT 1 + 2 * 3 - -4 / 2 % 3, 'a' || 'b', NOT TRUE, NULL IS NOT NULL",
    "INSERT INTO emp (id, name) VALUES (10, 'x'), (11, 'y' || 'z')", "UPDATE emp SET sal = sal + 1, name = name || '!' WHERE id <> 2",
    "DELETE FROM emp WHERE sal IS NULL", "CREATE TABLE q (a INT PRIMARY KEY NOT NULL, b REAL, c TEXT, d BOOL)",
    "DROP TABLE dept", "BEGIN", "COMMIT", "ROLLBACK", "SELECT COUNT(DISTINCT sal) FROM emp WHERE (id + 1) * 2 > 4",
    "SELECT a.name, b.name FROM emp a JOIN emp b ON a.dept_id = b.dept_id AND a.id < b.id",
    "SELECT MIN(name), MAX(name) FROM emp -- trailing comment", "SELECT 'it''s' AS s, 3.14 AS pi FROM dept LIMIT 1",
]

CHARS = list("abcXYZ019 _\t\r\n\x0b\x0c'\"();,.*+-/%=<>!|@#$^&~`\\[]{}?:") + ["\x00", "\x01", "\x7f", "é", "中", " ", "\U0001F600"]


class RobustnessTests(SQLTestCase):
    def _fresh(self):
        db = Database()
        for s in ("CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept_id INT, sal INT)",
                  "INSERT INTO emp VALUES (1,'ann',1,100),(2,'bob',1,200),(3,'cy',2,NULL),(4,'di',NULL,50)",
                  "CREATE TABLE dept (id INT PRIMARY KEY, dname TEXT)",
                  "INSERT INTO dept VALUES (1,'eng'),(2,'ops'),(3,'hr')"):
            db.execute(s)
        return db

    def only_sqlerror(self, db, sql):
        """Run sql; a Result or SQLError (without the safety-net marker) is acceptable, anything else fails."""
        try:
            return db.execute(sql)
        except SQLError as e:
            self.assertTrue(str(e) != "", repr(sql[:80]))
            self.assertFalse(str(e).startswith("internal error:"), "%r -> %s" % (sql[:120], e))
            return None
        except Exception as e:  # noqa: BLE001 - the whole point of this test
            self.fail("%s escaped for %r: %s" % (type(e).__name__, sql[:120], e))

    def test_ROB_01_token_soup_fuzz(self):
        """R-ERR-02 / AC-ERR-04: 3000 seeded random token concatenations."""
        rnd = random.Random(1001)
        for _ in range(3000):
            sql = " ".join(rnd.choice(TOKENS) for _ in range(rnd.randint(1, 14)))
            self.only_sqlerror(self._fresh(), sql)

    def test_ROB_02_mutated_valid_statements_fuzz(self):
        """R-ERR-02: 2500 seeded delete/insert/swap/duplicate mutations of valid statements."""
        rnd = random.Random(1002)
        for _ in range(2500):
            s = list(rnd.choice(VALID))
            for _m in range(rnd.randint(1, 3)):
                op = rnd.randint(0, 3)
                i = rnd.randrange(len(s)) if s else 0
                if op == 0 and s:
                    del s[i]
                elif op == 1:
                    s.insert(i, rnd.choice(CHARS))
                elif op == 2 and len(s) > 1:
                    j = rnd.randrange(len(s))
                    s[i], s[j] = s[j], s[i]
                elif op == 3 and s:
                    s[i:i] = s[max(0, i - 3):i + 3]
            self.only_sqlerror(self._fresh(), "".join(s))

    def test_ROB_03_random_characters_and_bytes_fuzz(self):
        """R-ERR-02: random characters (incl. NUL, control, non-ASCII) and latin-1 decoded bytes."""
        rnd = random.Random(1003)
        db = self._fresh()
        for _ in range(1500):
            n = rnd.randint(0, 40)
            self.only_sqlerror(db, "".join(rnd.choice(CHARS) for _ in range(n)))
        for _ in range(700):
            raw = bytes(rnd.randrange(256) for _ in range(rnd.randint(0, 60)))
            self.only_sqlerror(db, raw.decode("latin-1"))
        self.check("SELECT COUNT(*) FROM emp", [(4,)], db=db)

    def test_ROB_04_select_only_fuzz_never_changes_data(self):
        """R-ERR-04: 1500 mutated SELECT/garbage statements that begin with SELECT never alter the tables."""
        rnd = random.Random(1004)
        db = self._fresh()
        before_emp = db.execute("SELECT * FROM emp").rows
        before_dept = db.execute("SELECT * FROM dept").rows
        selects = [v for v in VALID if v.startswith("SELECT")]
        for _ in range(1500):
            s = list(rnd.choice(selects))
            for _m in range(rnd.randint(0, 3)):
                i = rnd.randrange(len(s))
                if rnd.random() < 0.5:
                    del s[i]
                else:
                    s.insert(i, rnd.choice(CHARS))
            sql = "".join(s)
            if sql.lstrip().upper().startswith("SELECT"):
                self.only_sqlerror(db, sql)
        self.assertEqual(db.execute("SELECT * FROM emp").rows, before_emp)
        self.assertEqual(db.execute("SELECT * FROM dept").rows, before_dept)

    def test_ROB_05_fixed_hostile_inputs(self):
        """R-ERR-02."""
        db = self._fresh()
        for sql in ["\x00", "\x00" * 100, "'", "''", "'''", "--", "-- x\n--", ";", ";;;", "(", ")", "()", "*", "SELECT *",
                    "SELECT * FROM", "SELECT 1 FROM emp WHERE", "\r\n\r\n", "\t", "\x0b\x0c", "SELECT '\x00'", "SELECT 1 --\x00",
                    "é", "SELECT \U0001F600", "﻿SELECT 1", "SELECT 1 ", "select 1"]:
            self.only_sqlerror(db, sql)

    def test_ROB_06_non_ascii_whitespace_and_digits_are_not_accepted(self):
        """R-ERR-02, lexer ASCII-only rule: Unicode digits/letters/spaces outside strings -> SQLError."""
        self.errs(["SELECT ١", "SELECT ²", "SELECT α FROM emp"], db=self._fresh())

    def test_ROB_07_deep_parentheses_100000(self):
        """R-ERR-03 / AC-ERR-03: Result [(1,)] or SQLError only."""
        r = self.only_sqlerror(self._fresh(), "SELECT " + "(" * 100000 + "1" + ")" * 100000)
        if r is not None:
            self.assertEqual(r.rows, [(1,)])
        self.only_sqlerror(self._fresh(), "SELECT 1 WHERE " + "(" * 100000)
        self.only_sqlerror(self._fresh(), "(" * 100000)
        self.only_sqlerror(self._fresh(), ")" * 100000)

    def test_ROB_08_parentheses_300_deep(self):
        """R-ERR-03: 300-deep nesting is a Result or SQLError; shallow nesting must still work."""
        r = self.only_sqlerror(self._fresh(), "SELECT " + "(" * 300 + "1" + ")" * 300)
        if r is not None:
            self.assertEqual(r.rows, [(1,)])
        self.only_sqlerror(self._fresh(), "SELECT " + "(" * 300)
        self.check("SELECT " + "(" * 10 + "1" + ")" * 10, [(1,)], db=self._fresh())
        self.check("SELECT " + "(" * 10 + "1 + 1" + ")" * 10 + " * 2", [(4,)], db=self._fresh())

    def test_ROB_09_long_chains(self):
        """R-ERR-03: NOT, unary minus, + chains; if a Result comes back it must be correct."""
        r = self.only_sqlerror(self._fresh(), "SELECT " + "NOT " * 100000 + "TRUE")
        if r is not None:
            self.assertEqual(r.rows, [(True,)])      # even number of NOTs
        r = self.only_sqlerror(self._fresh(), "SELECT " + "- " * 50000 + "1")
        if r is not None:
            self.assertEqual(r.rows, [(1,)])         # even number of minus signs
        r = self.only_sqlerror(self._fresh(), "SELECT " + "1 + " * 100000 + "1")
        if r is not None:
            self.assertEqual(r.rows, [(100001,)])
        self.err("SELECT " + "-" * 50000 + "1", db=self._fresh())          # '--' starts a comment, nothing left to select
        r = self.only_sqlerror(self._fresh(), "SELECT " + "TRUE OR " * 50000 + "TRUE")
        if r is not None:
            self.assertEqual(r.rows, [(True,)])

    def test_ROB_09b_moderate_chains_work(self):
        """R-EXPR-01 basic sanity: 30-long chains evaluate correctly (limits are far above this)."""
        self.check("SELECT " + "1 + " * 30 + "1", [(31,)], db=self._fresh())
        self.check("SELECT " + "NOT " * 6 + "TRUE", [(True,)], db=self._fresh())
        self.check("SELECT " + "- " * 6 + "5", [(5,)], db=self._fresh())

    def test_ROB_16_valid_100_nested_parentheses_accepted(self):
        """R-ERR-03, R-EXPR-01 (T2): valid SQL at modest depth must be accepted, not rejected as 'too deep'."""
        self.check("SELECT " + "(" * 100 + "1" + ")" * 100, [(1,)], db=self._fresh())
        # parentheses must still change precedence at depth: (1+2)*3 = 9, wrapped 100 times
        self.check("SELECT " + "(" * 100 + "(1 + 2) * 3" + ")" * 100, [(9,)], db=self._fresh())
        self.check("SELECT " + "(" * 100 + "1" + ")" * 100 + " AS one", [(1,)], ["one"], db=self._fresh())

    def test_ROB_17_valid_500_term_arithmetic_chain_accepted(self):
        """R-ERR-03, R-EXPR-01 (T2): 1+1+...+1 with 500 terms = 500 (INT); 500-term subtraction chain."""
        self.check("SELECT " + "+".join(["1"] * 500), [(500,)], db=self._fresh())
        self.check("SELECT " + " + ".join(["2"] * 500) + " AS s", [(1000,)], ["s"], db=self._fresh())
        # left associative: 1000 - 1 - 1 ... (499 times) = 1000 - 499 = 501
        self.check("SELECT 1000" + " - 1" * 499, [(501,)], db=self._fresh())

    def test_ROB_18_valid_500_term_and_or_chains_accepted(self):
        """R-ERR-03, R-EXPR-06 (T2): 500 ANDed / ORed terms in WHERE are valid."""
        db = self._fresh()
        self.check("SELECT 1 WHERE " + " AND ".join(["TRUE"] * 500), [(1,)], db=db)
        self.check("SELECT 1 WHERE " + " AND ".join(["TRUE"] * 499 + ["FALSE"]), [], db=db)
        self.check("SELECT 1 WHERE " + " OR ".join(["FALSE"] * 499 + ["TRUE"]), [(1,)], db=db)
        self.check("SELECT 1 WHERE " + " OR ".join(["FALSE"] * 500), [], db=db)
        # against a real table: id = 1 repeated 500 times keeps only id 1
        self.check("SELECT id FROM emp WHERE " + " AND ".join(["id = 1"] * 500), [(1,)], db=db)
        # 300-term generated OR list over ids 1 and 2 only
        self.check("SELECT id FROM emp WHERE " + " OR ".join("id = %d" % (1 + i % 2) for i in range(300)) + " ORDER BY id",
                   [(1,), (2,)], db=db)

    def test_ROB_19_valid_100_nested_not_accepted(self):
        """R-ERR-03, R-EXPR-04 (T2): 100 NOTs = TRUE (even), 101 NOTs = FALSE (odd)."""
        self.check("SELECT " + "NOT " * 100 + "TRUE", [(True,)], db=self._fresh())
        self.check("SELECT " + "NOT " * 101 + "TRUE", [(False,)], db=self._fresh())
        self.check("SELECT " + "NOT " * 100 + "NULL", [(None,)], db=self._fresh())
        self.check("SELECT 1 WHERE " + "NOT " * 100 + "TRUE", [(1,)], db=self._fresh())

    def test_ROB_20_valid_50_nested_parenthesised_not_accepted(self):
        """R-ERR-03 (T2): (NOT (NOT (... TRUE))) 50 levels deep = TRUE."""
        self.check("SELECT " + "(NOT " * 50 + "TRUE" + ")" * 50, [(True,)], db=self._fresh())
        self.check("SELECT " + "(NOT " * 49 + "TRUE" + ")" * 49, [(False,)], db=self._fresh())

    def test_ROB_21_100000_deep_input_raises_clean_sqlerror(self):
        """R-ERR-03 (T2): 100,000 nested parentheses raise SQLError, not RecursionError, no 'internal error:' prefix."""
        for sql in ["SELECT " + "(" * 100000 + "1" + ")" * 100000,
                    "SELECT " + "(" * 100000,
                    "SELECT 1 WHERE " + "(" * 100000 + "TRUE" + ")" * 100000]:
            with self.subTest(prefix=sql[:20]):
                with self.assertRaises(SQLError) as cm:
                    self._fresh().execute(sql)
                msg = str(cm.exception)
                self.assertNotEqual(msg, "")
                self.assertFalse(msg.startswith("internal error:"), msg)

    def test_ROB_22_100000_long_chains_never_leak_internal_error(self):
        """R-ERR-03 (T2): NOT / unary minus / + chains of 100,000 yield a Result or a clean SQLError."""
        for sql in ["SELECT " + "NOT " * 100000 + "TRUE", "SELECT " + "- " * 100000 + "1",
                    "SELECT " + "1 + " * 100000 + "1", "SELECT " + "TRUE AND " * 100000 + "TRUE"]:
            with self.subTest(prefix=sql[:20]):
                try:
                    self._fresh().execute(sql)
                except SQLError as e:
                    self.assertNotEqual(str(e), "")
                    self.assertFalse(str(e).startswith("internal error:"), str(e))

    def test_ROB_10_huge_inputs(self):
        """R-ERR-02 / AC-ERR-03: 1 MB identifier, 1 MB string literal, digit runs."""
        db = self._fresh()
        self.only_sqlerror(db, "a" * 1000000)
        self.only_sqlerror(db, "SELECT " + "a" * 1000000)
        r = self.only_sqlerror(db, "SELECT '" + "x" * 1000000 + "'")
        self.assertIsNotNone(r)
        self.assertEqual(len(r.rows[0][0]), 1000000)
        self.assertEqual(r.rows[0][0], "x" * 1000000)
        self.only_sqlerror(db, "SELECT " + "9" * 5000)
        self.only_sqlerror(db, "SELECT " + "9" * 400000)
        self.only_sqlerror(db, "SELECT 1." + "9" * 5000)
        self.only_sqlerror(db, "SELECT " + "1," * 20000 + "1")
        self.only_sqlerror(db, "SELECT 1 FROM emp WHERE id IN (" + "1," * 20000 + "1)")
        self.only_sqlerror(db, "SELECT " + "'a' || " * 20000 + "'b'")
        self.only_sqlerror(db, "INSERT INTO emp VALUES " + "(1,'a',1,1)," * 3000 + "(1,'a',1,1)")

    def test_ROB_11_big_literals_behave(self):
        """R-ERR-02, R-API-13: a big INT is either an int result or SQLError, never a float."""
        r = self.only_sqlerror(self._fresh(), "SELECT 99999999999999999999999999")
        if r is not None:
            self.assertEqual(r.rows, [(99999999999999999999999999,)])
            self.assertIs(type(r.rows[0][0]), int)

    def test_ROB_12_float_overflow_and_division_are_sqlerrors_or_results(self):
        """R-ERR-02, A27."""
        db = self._fresh()
        for sql in ["SELECT 1 / 99999999999999999999999999999999999999", "SELECT 1e308 * 10", "SELECT 9" + "9" * 400 + " / 1",
                    "SELECT 99999999999999999999 * 99999999999999999999 / 3", "SELECT 2 * 1.5 * 99999999999999999999999999"]:
            self.only_sqlerror(db, sql)

    def test_ROB_13_deep_python_stack(self):
        """R-ERR-03 (I2c): executing inside an already deep call stack (about half the recursion limit)."""
        depth = max(50, sys.getrecursionlimit() // 2)
        outcomes = []

        def go(n):
            if n == 0:
                for sql in ["SELECT " + "(" * 5000 + "1" + ")" * 5000, "SELECT " + "NOT " * 5000 + "TRUE",
                            "SELECT " + "1 + " * 5000 + "1", "SELECT 1 + 1", "SELECT * FROM emp WHERE id = 2"]:
                    try:
                        outcomes.append(("ok", self._fresh().execute(sql)))
                    except SQLError as e:
                        outcomes.append(("err", str(e)))
                    except BaseException as e:  # noqa: BLE001
                        outcomes.append(("BAD", "%s: %s" % (type(e).__name__, e)))
                return None
            return go(n - 1)

        go(depth)
        self.assertEqual([o[0] for o in outcomes if o[0] == "BAD"], [], outcomes)
        for kind, payload in outcomes:
            if kind == "err":
                self.assertFalse(payload.startswith("internal error:"), payload)
        self.assertEqual(len(outcomes), 5)
        self.assertEqual(outcomes[3][0], "ok")
        self.assertEqual(outcomes[3][1].rows, [(2,)])
        self.assertEqual(outcomes[4][0], "ok")
        self.assertEqual(outcomes[4][1].rows, [(2, "bob", 1, 200)])

    def test_ROB_14_database_still_works_after_hostile_inputs(self):
        """R-ERR-04."""
        db = self._fresh()
        for sql in ["SELECT " + "(" * 100000, "SELECT '", "\x00", "SELECT 1 / 0", "SELECT " + "NOT " * 100000 + "TRUE"]:
            self.only_sqlerror(db, sql)
        self.check("SELECT id FROM emp ORDER BY id", [(1,), (2,), (3,), (4,)], db=db)
        self.check("SELECT 2 * 21", [(42,)], db=db)

    def test_ROB_15_random_valid_expressions_never_crash(self):
        """R-ERR-02: random well-formed expressions over mixed types: Result or SQLError only (seed 1005)."""
        rnd = random.Random(1005)
        atoms = ["1", "0", "2.5", "-3", "'a'", "''", "TRUE", "FALSE", "NULL", "id", "name", "sal", "dept_id"]
        ops = ["+", "-", "*", "/", "%", "||", "=", "<>", "<", ">=", "AND", "OR", "LIKE"]
        db = self._fresh()
        for _ in range(1500):
            e = rnd.choice(atoms)
            for _k in range(rnd.randint(0, 3)):
                e = "(%s %s %s)" % (e, rnd.choice(ops), rnd.choice(atoms))
            if rnd.random() < 0.2:
                e = "NOT %s" % e
            suffix = rnd.choice(["", " IS NULL", " BETWEEN 1 AND 5", " IN (1, NULL)"])
            self.only_sqlerror(db, "SELECT %s%s FROM emp" % (e, suffix))
            self.only_sqlerror(db, "SELECT id FROM emp WHERE %s%s" % (e, suffix))


if __name__ == "__main__":
    unittest.main()
