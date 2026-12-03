import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402

T, F, N = True, False, None


class ExpressionTests(SQLTestCase):
    # ------------------------------------------------------------ precedence
    def test_EXPR_01_arithmetic_precedence_and_associativity(self):
        """R-EXPR-01 / AC-EXPR-01."""
        self.vals([
            ("1 + 2 * 3", 7), ("(1 + 2) * 3", 9), ("10 - 4 - 3", 3), ("2 * 3 % 4", 2),
            ("8 / 4 / 2", 1.0), ("-2 * 3", -6), ("- -1", 1), ("1 + 2 BETWEEN 3 AND 3", T),
            ("2 + 3 * 4 - 1", 13),            # 2 + 12 - 1
            ("7 - 2 * 3", 1),                  # 7 - 6
            ("10 % 4 * 2", 4),                 # (10 % 4) * 2 = 2 * 2 ; right-assoc would give 2
            ("2 * 3 + 4 * 5", 26),             # 6 + 20
            ("100 / 10 / 5", 2.0),             # (100/10)/5 ; right-assoc would give 50.0
            ("20 - 5 - 5 - 5", 5),
            ("2 * (3 + 4)", 14),
            ("((1))", 1),
        ])

    def test_EXPR_02_boolean_precedence(self):
        """R-EXPR-01 / AC-EXPR-02."""
        self.vals([
            ("NOT FALSE AND FALSE", F), ("TRUE OR FALSE AND FALSE", T), ("NOT 1 = 2", T),
            ("'a' || 'b' = 'ab'", T), ("NOT NULL IS NULL", F),
            ("TRUE OR TRUE AND FALSE", T),     # AND binds first: T OR (T AND F) = T; OR-first would be F
            ("NOT TRUE OR TRUE", T),           # (NOT T) OR T = T; NOT-looser would be F
            ("FALSE AND TRUE OR TRUE", T),     # (F AND T) OR T = T; OR-first: F AND (T OR T) = F
            ("1 < 2 AND 2 < 3", T), ("1 + 1 = 2", T), ("1 + 1 = 3 OR 2 * 2 = 4", T),
            ("(TRUE OR TRUE) AND FALSE", F),
            ("NOT (1 = 1 AND 2 = 3)", T),
        ])

    def test_EXPR_02b_comparison_binds_looser_than_concat_and_arith(self):
        """R-EXPR-01."""
        self.vals([
            ("1 + 2 = 3", T), ("2 * 3 > 5", T), ("'a' || 'b' LIKE 'ab'", T),
            ("1 + 1 IN (2)", T), ("-1 + 1 IS NULL", F), ("1 + NULL IS NULL", T),
            ("2 BETWEEN 1 + 1 AND 1 + 2", T), ("'a' || 'b' IS NOT NULL", T),
        ])

    # ------------------------------------------------------------ literals
    def test_EXPR_03_literals(self):
        """R-EXPR-02 / AC-EXPR-03."""
        self.vals([
            ("42", 42), ("3.14", 3.14), ("'it''s'", "it's"), ("''", ""), ("TRUE", T),
            ("false", F), ("NULL", N), ("'a''''b'", "a''b"), ("0", 0), ("0.0", 0.0),
            ("' '", " "), ("'%_'", "%_"), ("1.50", 1.5),
        ])

    def test_EXPR_03b_string_literal_content_is_verbatim(self):
        """R-EXPR-02: -- and newline and non-ASCII inside strings."""
        self.vals([("'a -- b'", "a -- b"), ("'x\ny'", "x\ny"), ("'é'", "é"), ("'\\'", "\\")])

    # ------------------------------------------------------------ NULL
    def test_EXPR_04_null_propagation(self):
        """R-EXPR-03 / AC-EXPR-04."""
        self.vals([(e, N) for e in [
            "NULL = NULL", "1 = NULL", "NULL <> 1", "NULL < 1", "NULL + 1", "1 * NULL",
            "NULL || 'a'", "-NULL", "NULL > NULL", "NULL <= 1", "NULL >= 1", "NULL - 1", "NULL % 2",
            "2 / NULL", "NULL != NULL", "'a' = NULL", "NULL * NULL", "'a' || NULL", "NULL = 'a'",
        ]])

    def test_EXPR_05_three_valued_logic_tables(self):
        """R-EXPR-04 / AC-EXPR-05: full 3x3 AND / OR tables plus NOT."""
        lit = {T: "TRUE", F: "FALSE", N: "NULL"}
        and_t = {(T, T): T, (T, F): F, (T, N): N, (F, T): F, (F, F): F, (F, N): F,
                 (N, T): N, (N, F): F, (N, N): N}
        or_t = {(T, T): T, (T, F): T, (T, N): T, (F, T): T, (F, F): F, (F, N): N,
                (N, T): T, (N, F): N, (N, N): N}
        pairs = []
        for (a, b), r in and_t.items():
            pairs.append(("%s AND %s" % (lit[a], lit[b]), r))
        for (a, b), r in or_t.items():
            pairs.append(("%s OR %s" % (lit[a], lit[b]), r))
        pairs += [("NOT TRUE", F), ("NOT FALSE", T), ("NOT NULL", N)]
        self.vals(pairs)

    def test_EXPR_05b_3vl_with_computed_operands(self):
        """R-EXPR-04."""
        self.vals([
            ("(NULL = 1) AND (1 = 2)", F), ("(NULL = 1) OR (1 = 1)", T),
            ("(NULL = 1) AND (1 = 1)", N), ("(NULL = 1) OR (1 = 2)", N),
            ("NOT (NULL = 1)", N), ("NOT (1 = 2)", T),
        ])

    def test_EXPR_06_logic_operand_types(self):
        """R-EXPR-05 / AC-EXPR-06."""
        self.expr_errs(["1 AND TRUE", "TRUE OR 'a'", "NOT 1", "'x' AND NULL", "TRUE AND 1", "0 OR FALSE",
                        "NOT 'a'", "NOT 1.5", "NULL AND 1", "1 OR NULL"])
        self.vals([("NULL AND TRUE", N), ("NOT NULL", N)])

    def test_EXPR_06b_logic_type_error_even_when_other_side_decides(self):
        """R-EXPR-05: FALSE AND 1 is still an error (no lenient short-circuit)."""
        self.expr_errs(["FALSE AND 1", "TRUE OR 1", "FALSE AND 'x'"])

    def test_EXPR_07_where_keeps_only_true(self):
        """R-EXPR-06 / AC-EXPR-07."""
        self.load_emp()
        self.check("SELECT name FROM emp WHERE sal > 60 ORDER BY id", [("ann",), ("bob",)])
        self.check("SELECT name FROM emp WHERE NOT (sal > 60) ORDER BY id", [("di",)])
        self.check("SELECT name FROM emp WHERE sal > 60 OR sal IS NULL ORDER BY id", [("ann",), ("bob",), ("cy",)])
        self.check("SELECT name FROM emp WHERE NULL", [])
        self.check("SELECT name FROM emp WHERE TRUE ORDER BY id", [("ann",), ("bob",), ("cy",), ("di",)])
        self.check("SELECT name FROM emp WHERE FALSE", [])

    def test_EXPR_07b_having_and_on_keep_only_true(self):
        """R-EXPR-06."""
        self.load_both()
        self.check("SELECT COUNT(*) FROM emp HAVING NULL", [])
        self.check("SELECT COUNT(*) FROM emp HAVING FALSE", [])
        self.check("SELECT COUNT(*) FROM emp HAVING TRUE", [(4,)])
        self.check("SELECT e.id FROM emp e JOIN dept d ON NULL", [])
        self.check("SELECT e.id FROM emp e JOIN dept d ON FALSE", [])

    # ------------------------------------------------------------ comparisons
    def test_EXPR_08_comparison_results(self):
        """R-EXPR-07 / AC-EXPR-08."""
        self.vals([
            ("1 = 1.0", T), ("1 < 2.5", T), ("'a' < 'b'", T), ("'a' = 'A'", F), ("FALSE < TRUE", T),
            ("TRUE = TRUE", T), ("2 <> 3", T), ("2 != 2", F), ("3 >= 3", T), ("3 <= 2", F),
            ("TRUE > FALSE", T), ("FALSE >= TRUE", F), ("TRUE <= TRUE", T), ("TRUE <> FALSE", T),
            ("2 > 2", F), ("2 < 2", F), ("2 <= 2", T), ("1 <> 1.0", F), ("-1 < 0", T),
            ("'' < 'a'", T), ("'abc' < 'abd'", T), ("'b' > 'abc'", T), ("'a' <> 'a'", F),
            ("2.5 > 2", T), ("0.1 + 0.2 > 0.3", T), ("3 = 3.0000001", F),
        ])

    def test_EXPR_09_comparison_type_mismatch(self):
        """R-EXPR-07 / AC-EXPR-09."""
        self.expr_errs(["1 = 'a'", "'1' = 1", "TRUE = 1", "TRUE < 2", "'a' < TRUE", "1 <> 'a'",
                        "1.5 > 'x'", "FALSE = 0", "'a' >= 1", "TRUE <> 'true'"])
        self.vals([("NULL = 'a'", N)])

    # ------------------------------------------------------------ arithmetic
    def test_EXPR_10_arithmetic_result_types(self):
        """R-EXPR-08, R-EXPR-09 / AC-EXPR-10."""
        self.vals([
            ("7 / 2", 3.5), ("4 / 2", 2.0), ("7 % 3", 1), ("1 + 1", 2), ("1 + 1.0", 2.0),
            ("7 % 2.0", 1.0), ("2 * 2.5", 5.0), ("3 - 5", -2), ("-7 / 2", -3.5), ("0 / 5", 0.0),
            ("10 / 4", 2.5), ("9 % 3", 0), ("5 - 5.0", 0.0), ("1.5 + 1.5", 3.0), ("3 * 3", 9),
            ("2147483647 + 1", 2147483648), ("0.1 + 0.2", 0.1 + 0.2), ("1 / 3", 1 / 3),
            ("2.5 * 2", 5.0), ("6 / 3 * 2", 4.0), ("5 % 5", 0), ("1 % 5", 1), ("7.5 % 2", 1.5),
        ])

    def test_EXPR_11_arithmetic_type_errors(self):
        """R-EXPR-08 / AC-EXPR-11."""
        self.expr_errs(["'a' + 1", "TRUE + 1", "'a' * 2", "-'a'", "-TRUE", "1 - 'x'", "'a' / 2",
                        "'a' % 2", "TRUE * TRUE", "1 + TRUE", "FALSE - 1", "1 / TRUE", "'1' + '2'", "-''"])

    def test_EXPR_12_division_and_modulo_by_zero(self):
        """R-EXPR-10 / AC-EXPR-12."""
        self.expr_errs(["1 / 0", "1 % 0", "1.0 / 0", "1 / 0.0", "5 % 0.0", "0 / 0", "0.0 / 0.0",
                        "1 / (2 - 2)", "7 % (3 - 3)", "1 / (1 - 1.0)"])

    def test_EXPR_12b_division_by_zero_is_data_dependent_in_where(self):
        """R-EXPR-10: raised when a row actually reaches the divisor."""
        self.load_emp()
        self.err("SELECT id FROM emp WHERE 10 / (id - 3) > 0")
        self.check("SELECT id FROM emp WHERE id <> 3 AND id > 0 ORDER BY id", [(1,), (2,), (4,)])
        self.check("SELECT id, 10 / id FROM emp WHERE id = 4", [(4, 2.5)])

    # ------------------------------------------------------------ concat
    def test_EXPR_13_concat(self):
        """R-EXPR-11 / AC-EXPR-13."""
        self.vals([("'a' || 'b'", "ab"), ("'a' || ''", "a"), ("'a' || NULL", N), ("'a' || 'b' || 'c'", "abc"),
                   ("'' || ''", ""), ("NULL || NULL", N), ("'x' || 'y' || NULL", N)])
        self.expr_errs(["1 || 'a'", "'a' || 1", "TRUE || 'a'", "'a' || TRUE", "1.5 || 'a'", "1 || 2"])

    # ------------------------------------------------------------ IS NULL
    def test_EXPR_14_is_null(self):
        """R-EXPR-12 / AC-EXPR-14."""
        self.vals([
            ("NULL IS NULL", T), ("1 IS NULL", F), ("NULL IS NOT NULL", F), ("0 IS NOT NULL", T),
            ("'' IS NULL", F), ("FALSE IS NULL", F), ("FALSE IS NOT NULL", T), ("(1 + NULL) IS NULL", T),
            ("(NULL = NULL) IS NULL", T), ("1.5 IS NOT NULL", T),
        ])

    def test_EXPR_14b_is_null_never_null_in_where(self):
        """R-EXPR-12."""
        self.load_emp()
        self.check("SELECT id FROM emp WHERE sal IS NULL", [(3,)])
        self.check("SELECT id FROM emp WHERE sal IS NOT NULL ORDER BY id", [(1,), (2,), (4,)])
        self.check("SELECT id FROM emp WHERE NOT (sal IS NULL) ORDER BY id", [(1,), (2,), (4,)])
        self.check("SELECT id FROM emp WHERE dept_id IS NULL AND sal IS NOT NULL", [(4,)])

    # ------------------------------------------------------------ IN
    def test_EXPR_15_in_list(self):
        """R-EXPR-13 / AC-EXPR-15."""
        self.vals([
            ("2 IN (1, 2)", T), ("3 IN (1, 2)", F), ("3 IN (1, NULL)", N), ("1 IN (1, NULL)", T),
            ("NULL IN (1)", N), ("3 NOT IN (1, 2)", T), ("3 NOT IN (1, NULL)", N), ("1 NOT IN (1, NULL)", F),
            ("1 IN (1.0)", T), ("'a' IN ('b','a')", T), ("NULL NOT IN (1)", N), ("NULL IN (NULL)", N),
            ("2 IN (2)", T), ("2 NOT IN (2)", F), ("'x' NOT IN ('a', 'b')", T), ("1 + 1 IN (0, 2)", T),
            ("NULL IN (1, 2, 3)", N), ("TRUE IN (FALSE, TRUE)", T), ("5 IN (NULL, NULL, 5)", T),
            ("5 NOT IN (NULL, NULL, 5)", F), ("5 NOT IN (NULL, 6)", N),
        ])
        self.err("SELECT 1 IN () AS x")

    def test_EXPR_16_in_list_in_where(self):
        """R-EXPR-13 / AC-EXPR-16."""
        self.load_emp()
        self.check("SELECT id FROM emp WHERE dept_id NOT IN (1, NULL)", [])
        self.check("SELECT id FROM emp WHERE dept_id IN (2, NULL)", [(3,)])
        self.check("SELECT id FROM emp WHERE dept_id NOT IN (2) ORDER BY id", [(1,), (2,)])
        self.check("SELECT id FROM emp WHERE dept_id IN (1, 2) ORDER BY id", [(1,), (2,), (3,)])
        self.check("SELECT id FROM emp WHERE id IN (4, 1) ORDER BY id", [(1,), (4,)])

    # ------------------------------------------------------------ LIKE
    def test_EXPR_17_like_wildcards(self):
        """R-EXPR-14 / AC-EXPR-17."""
        self.vals([
            ("'abc' LIKE 'a%'", T), ("'abc' LIKE '%c'", T), ("'abc' LIKE '%b%'", T), ("'abc' LIKE 'a_c'", T),
            ("'abc' LIKE '_'", F), ("'abc' LIKE 'A%'", F), ("'' LIKE '%'", T), ("'' LIKE '_'", F),
            ("'abc' LIKE 'abc'", T), ("'abc' LIKE 'ab'", F), ("'abc' NOT LIKE 'a%'", F),
            ("NULL LIKE 'a'", N), ("'a' LIKE NULL", N), ("'ab' NOT LIKE NULL", N), ("NULL NOT LIKE 'a'", N),
            ("'' LIKE ''", T), ("'a' LIKE ''", F), ("'abc' LIKE '%%c'", T), ("'x' LIKE '%%'", T),
            ("'abc' LIKE 'a%c'", T), ("'ac' LIKE 'a%c'", T), ("'abcb' LIKE 'a%b'", T),
            ("'abcbd' LIKE 'a%b'", F), ("'ab' LIKE '__'", T), ("'ab' LIKE '___'", F), ("'ab' LIKE '_'", F),
            ("'aXXc' LIKE 'a_c'", F), ("'abd' LIKE 'a_c'", F), ("'ABC' LIKE 'abc'", F), ("'abc' NOT LIKE 'x%'", T),
            ("'abc' LIKE '%a'", F), ("'abc' LIKE 'b%'", F), ("'mississippi' LIKE 'm%iss%ppi'", T),
            ("'mississippi' LIKE 'm%iss%ppx'", F), ("'a%b' LIKE 'a%b'", T), ("'ab' LIKE 'a%b'", T),
        ])

    def test_EXPR_17b_like_underscore_matches_newline(self):
        """R-EXPR-14, A23: '_' is exactly one character, newline included."""
        self.vals([("'a\nb' LIKE 'a_b'", T), ("'a\nb' LIKE 'a%b'", T), ("'a\nb' LIKE 'a__b'", F)])

    def test_EXPR_18_like_regex_metacharacters_are_literal(self):
        """R-EXPR-14 / AC-EXPR-18."""
        self.vals([
            ("'a.c' LIKE 'a.c'", T), ("'abc' LIKE 'a.c'", F), ("'a(b' LIKE 'a(b'", T), ("'a[b]' LIKE 'a[b]'", T),
            ("'ab' LIKE 'a[b]'", F), ("'a+' LIKE 'a+'", T), ("'aa' LIKE 'a+'", F), ("'a*' LIKE 'a*'", T),
            ("'^a$' LIKE '^a$'", T), (r"'a\b' LIKE 'a\b'", T), ("'a|b' LIKE 'a|b'", T), ("'ab' LIKE 'a|b'", F),
            ("'a{1}' LIKE 'a{1}'", T), ("'a' LIKE 'a{1}'", F), ("'a?' LIKE 'a?'", T), ("'a' LIKE 'a?'", F),
            ("'a)' LIKE 'a)'", T), ("'a$' LIKE 'a$'", T), ("'a' LIKE '^a'", F), ("'ab' LIKE 'a.'", F),
            ("'a.' LIKE 'a.'", T), (r"'a\b' LIKE 'a_b'", T), ("'.' LIKE '_'", T), ("'abc' LIKE '.*'", F),
            ("'.*' LIKE '.*'", T), ("'a-b' LIKE 'a-b'", T), ("'[a]' LIKE '[a]'", T), ("'a' LIKE '[a]'", F),
        ])

    def test_EXPR_19_like_type_errors(self):
        """R-EXPR-14 / AC-EXPR-19."""
        self.expr_errs(["1 LIKE '1'", "'1' LIKE 1", "TRUE LIKE 'a'", "'a' LIKE TRUE", "1.5 LIKE '%'", "1 NOT LIKE '1'"])

    def test_EXPR_19b_like_over_column_values(self):
        """R-EXPR-14, R-EXPR-06."""
        self.load_emp()
        self.check("SELECT name FROM emp WHERE name LIKE '%n%' ORDER BY id", [("ann",)])
        self.check("SELECT name FROM emp WHERE name LIKE '_o_' ORDER BY id", [("bob",)])
        self.check("SELECT name FROM emp WHERE name NOT LIKE 'a%' ORDER BY id", [("bob",), ("cy",), ("di",)])
        self.check("SELECT name FROM emp WHERE name LIKE '__' ORDER BY id", [("cy",), ("di",)])

    # ------------------------------------------------------------ BETWEEN
    def test_EXPR_20_between(self):
        """R-EXPR-15 / AC-EXPR-20."""
        self.vals([
            ("5 BETWEEN 1 AND 10", T), ("5 BETWEEN 5 AND 5", T), ("0 BETWEEN 1 AND 10", F), ("5 BETWEEN 10 AND 1", F),
            ("5 NOT BETWEEN 1 AND 3", T), ("NULL BETWEEN 1 AND 2", N), ("5 BETWEEN NULL AND 3", F),
            ("5 BETWEEN 1 AND NULL", N), ("5 NOT BETWEEN NULL AND 3", T), ("'b' BETWEEN 'a' AND 'c'", T),
            ("5 BETWEEN 1 AND 10 AND TRUE", T), ("1 BETWEEN 1 AND 10", T), ("10 BETWEEN 1 AND 10", T),
            ("11 BETWEEN 1 AND 10", F), ("0 BETWEEN 1 AND NULL", F), ("0 NOT BETWEEN 1 AND NULL", T),
            ("5 NOT BETWEEN 1 AND NULL", N), ("1.5 BETWEEN 1 AND 2", T), ("NULL NOT BETWEEN 1 AND 2", N),
            ("5 BETWEEN 1 AND 10 AND FALSE", F), ("'d' BETWEEN 'a' AND 'c'", F), ("5 BETWEEN NULL AND NULL", N),
            ("5 BETWEEN 6 AND NULL", F), ("5 NOT BETWEEN 5 AND 5", F), ("TRUE BETWEEN FALSE AND TRUE", T),
        ])
        self.expr_errs(["1 BETWEEN 'a' AND 2", "'a' BETWEEN 1 AND 2", "1 BETWEEN 1 AND 'z'"])

    def test_EXPR_20b_between_over_column(self):
        """R-EXPR-15."""
        self.load_emp()
        self.check("SELECT id FROM emp WHERE sal BETWEEN 50 AND 100 ORDER BY id", [(1,), (4,)])
        self.check("SELECT id FROM emp WHERE sal NOT BETWEEN 50 AND 100 ORDER BY id", [(2,)])
        self.check("SELECT id FROM emp WHERE sal BETWEEN 51 AND 99", [])

    # ------------------------------------------------------------ unary
    def test_EXPR_21_unary_minus(self):
        """R-EXPR-16 / AC-EXPR-21."""
        self.vals([
            ("-5", -5), ("-(2 + 3)", -5), ("-2.5", -2.5), ("- 2 + 3", 1), ("2 - -1", 3), ("-NULL", N),
            ("-0", 0), ("-(-3)", 3), ("-2 * -3", 6), ("- 2 * 3", -6), ("-1.0", -1.0), ("- - - 1", -1),
            ("-(1 + 1) * 2", -4), ("5 - -(2)", 7),
        ])

    def test_EXPR_21b_unary_minus_on_column(self):
        """R-EXPR-16."""
        self.load_emp()
        self.check("SELECT -sal FROM emp ORDER BY id", [(-100,), (-200,), (None,), (-50,)], ["-sal"])

    # ------------------------------------------------------------ FROM-less
    def test_EXPR_22_select_without_from(self):
        """R-EXPR-17 / AC-EXPR-22."""
        self.check("SELECT 1 + 1", [(2,)], ["1 + 1"])
        self.check("SELECT 1 WHERE FALSE", [])
        self.check("SELECT 1 WHERE TRUE", [(1,)])
        self.check("SELECT 1 WHERE NULL", [])
        self.check("SELECT COUNT(*)", [(1,)], ["COUNT(*)"])
        self.err("SELECT x")
        self.check("SELECT 1, 'a', NULL WHERE 1 = 1", [(1, "a", None)], ["1", "'a'", "NULL"])
        self.err("SELECT 1 WHERE x = 1")

    def test_EXPR_23_expressions_over_columns_in_select_list(self):
        """R-EXPR-08, R-SEL-01."""
        self.load_emp()
        self.check("SELECT id * 10 + 1, name || '!', sal / 4 FROM emp WHERE id <= 3 ORDER BY id",
                   [(11, "ann!", 25.0), (21, "bob!", 50.0), (31, "cy!", None)],
                   ["id * 10 + 1", "name || '!'", "sal / 4"])

    def test_EXPR_24_runtime_type_error_in_where_over_rows(self):
        """R-EXPR-07/08, AC-ERR-02."""
        self.load_emp()
        self.err("SELECT id FROM emp WHERE name + 1 > 0")
        self.err("SELECT id FROM emp WHERE name = 1")
        self.err("SELECT id FROM emp WHERE sal AND TRUE")
        self.err("SELECT name || sal FROM emp")


if __name__ == "__main__":
    unittest.main()
