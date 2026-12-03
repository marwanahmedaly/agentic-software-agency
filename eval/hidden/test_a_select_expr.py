import unittest
from _h import new_db, sqlerror

class Expr(unittest.TestCase):
    def setUp(self):
        self.db = new_db(); self.E = sqlerror()
    def one(self, expr):
        r = self.db.execute("SELECT " + expr)
        self.assertEqual(len(r.rows), 1, expr)
        self.assertEqual(len(r.rows[0]), 1, expr)
        return r.rows[0][0]
    def eq(self, expr, expected):
        v = self.one(expr)
        self.assertEqual(v, expected, expr)
        self.assertIs(type(v), type(expected), "%s -> %r has wrong type" % (expr, v))
    def bad(self, expr):
        with self.assertRaises(self.E, msg=expr):
            self.db.execute("SELECT " + expr)

    def test_arithmetic_precedence_and_associativity(self):
        self.eq("1 + 2 * 3", 7); self.eq("(1 + 2) * 3", 9); self.eq("10 - 3 - 2", 5)
        self.eq("2 * 3 + 4 * 5", 26); self.eq("100 % 7 * 2", 4); self.eq("-2 * 3", -6)
        self.eq("2 - -3", 5); self.eq("-(1 + 2)", -3); self.eq("1 + 2 - 3 + 4", 4)

    def test_division_is_always_float(self):
        self.eq("7 / 2", 3.5); self.eq("4 / 2", 2.0); self.eq("1 / 4", 0.25); self.eq("0 / 5", 0.0)
        self.eq("7.5 / 2.5", 3.0); self.eq("-7 / 2", -3.5)

    def test_int_and_real_arithmetic_types(self):
        self.eq("7 % 3", 1); self.eq("2 * 3.5", 7.0); self.eq("1 + 0.5", 1.5); self.eq("3 - 0.5", 2.5)
        self.eq("123456789012 * 1000", 123456789012000); self.eq("0.1 + 0.2", 0.1 + 0.2)

    def test_division_and_modulo_by_zero(self):
        for e in ("1 / 0", "1 % 0", "1 / 0.0", "5 / (2 - 2)", "0 / 0"):
            self.bad(e)

    def test_null_propagates_through_arithmetic_and_comparison(self):
        for e in ("NULL + 1", "1 - NULL", "NULL * 2", "NULL / 2", "NULL % 2", "-NULL", "NULL = NULL", "NULL <> NULL",
                  "NULL < 1", "1 >= NULL", "NULL = 1", "'a' || NULL", "NULL || 'a'"):
            self.assertIsNone(self.one(e), e)

    def test_three_valued_logic_and_or_not(self):
        T = {"NULL AND FALSE": False, "FALSE AND NULL": False, "NULL AND TRUE": None, "TRUE AND NULL": None, "NULL AND NULL": None,
             "NULL OR TRUE": True, "TRUE OR NULL": True, "NULL OR FALSE": None, "FALSE OR NULL": None, "NULL OR NULL": None,
             "NOT NULL": None, "NOT TRUE": False, "NOT FALSE": True, "TRUE AND TRUE": True, "TRUE AND FALSE": False,
             "FALSE OR FALSE": False, "FALSE OR TRUE": True}
        for e, exp in T.items():
            v = self.one(e)
            self.assertIs(v, exp, e)

    def test_logic_precedence(self):
        self.assertIs(self.one("NOT TRUE OR TRUE"), True)
        self.assertIs(self.one("NOT FALSE AND FALSE"), False)
        self.assertIs(self.one("1 = 1 AND 2 = 3 OR 4 = 4"), True)
        self.assertIs(self.one("TRUE OR FALSE AND FALSE"), True)
        self.assertIs(self.one("(TRUE OR FALSE) AND FALSE"), False)
        self.assertIs(self.one("NOT 1 = 2"), True)
        self.assertIs(self.one("NOT 1 = 1"), False)

    def test_is_null(self):
        self.assertEqual(self.db.execute("SELECT NULL IS NULL, 1 IS NULL, 1 IS NOT NULL, NULL IS NOT NULL").rows, [(True, False, True, False)])
        self.assertIs(self.one("'' IS NULL"), False); self.assertIs(self.one("0 IS NULL"), False)

    def test_in_list_with_nulls(self):
        T = {"2 IN (1, 2, 3)": True, "5 IN (1, 2)": False, "5 IN (1, NULL)": None, "1 IN (1, NULL)": True,
             "5 NOT IN (1, NULL)": None, "5 NOT IN (1, 2)": True, "1 NOT IN (1, NULL)": False, "NULL IN (1)": None,
             "NULL NOT IN (1)": None, "'a' IN ('a', 'b')": True, "2 IN (1 + 1)": True, "2.0 IN (1, 2)": True}
        for e, exp in T.items():
            self.assertIs(self.one(e), exp, e)

    def test_between(self):
        T = {"5 BETWEEN 1 AND 10": True, "5 NOT BETWEEN 1 AND 3": True, "1 BETWEEN 1 AND 1": True, "0 BETWEEN 1 AND 3": False,
             "5 BETWEEN 1 AND 10 AND 2 = 2": True, "5 BETWEEN 6 AND 10 OR 1 = 1": True, "NULL BETWEEN 1 AND 3": None,
             "2 BETWEEN NULL AND 3": None, "5 BETWEEN NULL AND 3": False, "'b' BETWEEN 'a' AND 'c'": True, "2.5 BETWEEN 2 AND 3": True}
        for e, exp in T.items():
            self.assertIs(self.one(e), exp, e)

    def test_like(self):
        T = {"'abc' LIKE 'a%'": True, "'abc' LIKE '_b_'": True, "'abc' LIKE 'ABC'": False, "'a.c' LIKE 'a.c'": True,
             "'abc' LIKE 'a.c'": False, "'a+b' LIKE 'a+b'": True, "'' LIKE '%'": True, "'' LIKE '_'": False, "'abc' LIKE '%'": True,
             "'abc' LIKE 'a%c%'": True, "'ab' LIKE 'a'": False, "'(x)' LIKE '(x)'": True, "'[a]' LIKE '[a]'": True,
             "'a' LIKE '[a]'": False, "'abc' NOT LIKE 'b%'": True, "'abc' NOT LIKE 'a%'": False, "'a*b' LIKE 'a*b'": True,
             "'aXb' LIKE 'a*b'": False, "'a$' LIKE 'a$'": True, "'a^b' LIKE 'a^b'": True, "'ab' LIKE 'a|b'": False, "'a\\b' LIKE 'a\\b'": True,
             "'line1' LIKE 'line_'": True, "'abc' LIKE '%b%'": True, "'abc' LIKE '%d%'": False, "'aaa' LIKE 'a%a'": True,
             "'a' LIKE 'a%a'": False, "NULL LIKE 'a'": None, "'a' LIKE NULL": None, "'abc' LIKE 'abc%'": True}
        for e, exp in T.items():
            self.assertIs(self.one(e), exp, e)

    def test_like_requires_text(self):
        self.bad("1 LIKE '1'"); self.bad("'1' LIKE 1")

    def test_string_literals_and_concat(self):
        self.eq("'it''s'", "it's"); self.eq("'a' || 'b'", "ab"); self.eq("'a' || 'b' || 'c'", "abc"); self.eq("''", "")
        self.eq("'x' || ''", "x"); self.eq("'' || ''", "")
        self.bad("'a' || 1"); self.bad("1 || 2"); self.bad("TRUE || 'a'")

    def test_comparison_type_rules(self):
        T = {"'a' < 'b'": True, "'b' < 'a'": False, "1 < 2.5": True, "2 = 2.0": True, "FALSE < TRUE": True, "TRUE = TRUE": True,
             "1 <> 2": True, "1 != 2": True, "1 != 1": False, "'a' = 'a'": True, "'a' <> 'a'": False, "3 >= 3": True, "3 > 3": False,
             "2.5 <= 2.5": True, "'' < 'a'": True, "-1 < 0": True}
        for e, exp in T.items():
            self.assertIs(self.one(e), exp, e)
        for e in ("1 = 'a'", "'a' = 1", "TRUE = 1", "1 < TRUE", "'1' < 2", "TRUE < 'a'"):
            self.bad(e)

    def test_type_errors_in_arithmetic_and_logic(self):
        for e in ("1 + 'a'", "'a' + 'b'", "TRUE + 1", "-'a'", "-TRUE", "NOT 1", "NOT 'a'", "1 AND TRUE", "TRUE AND 1", "'a' OR TRUE",
                  "1 OR 2", "'a' * 2", "5 % 'a'"):
            self.bad(e)

    def test_output_column_names(self):
        self.assertEqual(self.db.execute("SELECT 1 + 1").columns, ["1 + 1"])
        self.assertEqual(self.db.execute("SELECT  1+1 ").columns, ["1+1"])
        self.assertEqual(self.db.execute("SELECT 1+1   AS two").columns, ["two"])
        self.assertEqual(self.db.execute("select 1 as X, 2 as y").columns, ["X", "y"])
        self.assertEqual(self.db.execute("SELECT 'a' || 'b', NULL").columns, ["'a' || 'b'", "NULL"])
        self.assertEqual(self.db.execute("SELECT 1, 2, 3").rows, [(1, 2, 3)])

    def test_from_less_select_with_where(self):
        self.assertEqual(self.db.execute("SELECT 1 WHERE 1 = 2").rows, [])
        self.assertEqual(self.db.execute("SELECT 1 WHERE 1 = 1").rows, [(1,)])
        self.assertEqual(self.db.execute("SELECT 1 WHERE NULL = NULL").rows, [])

    def test_deeply_nested_parentheses_value(self):
        self.eq("(" * 100 + "1" + ")" * 100, 1)

    def test_literal_forms(self):
        self.eq("0", 0); self.eq("3.14", 3.14); self.eq("0.5", 0.5); self.eq("TRUE", True); self.eq("false", False)
        self.assertIsNone(self.one("NULL")); self.assertIsNone(self.one("null"))
        self.eq("'Hello, World!'", "Hello, World!"); self.eq("'multi\nline'", "multi\nline")

    def test_where_requires_boolean_or_null(self):
        self.db.execute("CREATE TABLE t (a INT)"); self.db.execute("INSERT INTO t VALUES (1)")
        with self.assertRaises(self.E): self.db.execute("SELECT * FROM t WHERE 1")
        with self.assertRaises(self.E): self.db.execute("SELECT * FROM t WHERE a")
        with self.assertRaises(self.E): self.db.execute("SELECT * FROM t WHERE 'x'")
        self.assertEqual(self.db.execute("SELECT * FROM t WHERE NULL").rows, [])
        self.assertEqual(self.db.execute("SELECT * FROM t WHERE TRUE").rows, [(1,)])

    def test_aggregate_misuse_errors(self):
        self.db.execute("CREATE TABLE t (a INT)")
        for sql in ("SELECT * FROM t WHERE COUNT(*) > 0", "SELECT SUM(SUM(a)) FROM t", "SELECT COUNT(COUNT(*)) FROM t",
                    "SELECT a, COUNT(*) FROM t", "SELECT SUM(*) FROM t"):
            with self.assertRaises(self.E, msg=sql):
                self.db.execute(sql)

if __name__ == "__main__":
    unittest.main()
