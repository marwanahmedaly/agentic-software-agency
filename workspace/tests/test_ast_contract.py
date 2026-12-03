"""AST contract tests (design item I9).

parse() output is compared with hand-built ast_nodes trees. The comparison is type-strict
(Literal(True) is not Literal(1); tuples are not lists) and ignores nothing else.
This module deliberately imports the internal parser/ast_nodes modules named in docs/02_design.md.
"""
import dataclasses
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: F401,E402  (sets sys.path for ../src)
from _support import SQLError  # noqa: E402

import minisql.ast_nodes as N  # noqa: E402
from minisql.parser import parse  # noqa: E402


def norm(x):
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return (type(x).__name__,) + tuple((f.name, norm(getattr(x, f.name))) for f in dataclasses.fields(x))
    if isinstance(x, tuple):
        return ("tuple",) + tuple(norm(i) for i in x)
    if isinstance(x, list):
        return ("LIST",) + tuple(norm(i) for i in x)
    return (type(x).__name__, x)


def L(v):
    return N.Literal(value=v)


def col(name, table=None):
    return N.ColumnRef(table=table, name=name)


def B(op, left, right):
    return N.Binary(op=op, left=left, right=right)


def U(op, operand):
    return N.Unary(op=op, operand=operand)


def item(expr, text, alias=None):
    return N.ExprItem(expr=expr, alias=alias, text=text)


def tref(name, alias=None):
    return N.TableRef(name=name, alias=alias)


def sel(items, from_table=None, joins=(), where=None, group_by=(), having=None, order_by=(), limit=None,
        offset=None, distinct=False):
    return N.Select(distinct=distinct, items=tuple(items), from_table=from_table, joins=tuple(joins), where=where,
                    group_by=tuple(group_by), having=having, order_by=tuple(order_by), limit=limit, offset=offset)


def sel_expr(expr, text):
    """SELECT <expr> with no FROM."""
    return sel([item(expr, text)])


class AstContractTests(unittest.TestCase):
    def same(self, sql, expected):
        self.assertEqual(norm(parse(sql)), norm(expected), sql)

    # ------------------------------------------------------------ literals
    def test_AST_01_literals(self):
        """R-EXPR-02 / design AST table: Literal value types."""
        self.same("SELECT 42, 3.14, 'it''s', TRUE, false, NULL, ''", sel([
            item(L(42), "42"), item(L(3.14), "3.14"), item(L("it's"), "'it''s'"), item(L(True), "TRUE"),
            item(L(False), "false"), item(L(None), "NULL"), item(L(""), "''")]))

    def test_AST_01b_literal_types_are_exact(self):
        """Literal(True) == Literal(1) in Python; the parse must still use bool vs int correctly."""
        s = parse("SELECT 1, TRUE, 1.0")
        values = [i.expr.value for i in s.items]
        self.assertEqual([type(v) for v in values], [int, bool, float])

    def test_AST_02_negative_numbers_are_unary_minus(self):
        """Design: -5 is Unary('-', Literal(5))."""
        self.same("SELECT -5, - -1, -2.5", sel([
            item(U("-", L(5)), "-5"), item(U("-", U("-", L(1))), "- -1"), item(U("-", L(2.5)), "-2.5")]))

    # ------------------------------------------------------------ precedence
    def test_AST_03_arithmetic_precedence(self):
        """R-EXPR-01."""
        self.same("SELECT 1 + 2 * 3", sel_expr(B("+", L(1), B("*", L(2), L(3))), "1 + 2 * 3"))
        self.same("SELECT (1 + 2) * 3", sel_expr(B("*", B("+", L(1), L(2)), L(3)), "(1 + 2) * 3"))
        self.same("SELECT 1 * 2 + 3 * 4", sel_expr(B("+", B("*", L(1), L(2)), B("*", L(3), L(4))), "1 * 2 + 3 * 4"))

    def test_AST_04_left_associativity(self):
        """R-EXPR-01: same-level binary operators nest to the left."""
        self.same("SELECT 10 - 4 - 3", sel_expr(B("-", B("-", L(10), L(4)), L(3)), "10 - 4 - 3"))
        self.same("SELECT 8 / 4 / 2", sel_expr(B("/", B("/", L(8), L(4)), L(2)), "8 / 4 / 2"))
        self.same("SELECT 2 * 3 % 4", sel_expr(B("%", B("*", L(2), L(3)), L(4)), "2 * 3 % 4"))
        self.same("SELECT 'a' || 'b' || 'c'", sel_expr(B("||", B("||", L("a"), L("b")), L("c")), "'a' || 'b' || 'c'"))
        self.same("SELECT a OR b OR c", sel_expr(B("OR", B("OR", col("a"), col("b")), col("c")), "a OR b OR c"))
        self.same("SELECT a AND b AND c", sel_expr(B("AND", B("AND", col("a"), col("b")), col("c")), "a AND b AND c"))

    def test_AST_05_boolean_precedence(self):
        """R-EXPR-01: OR < AND < NOT < comparison."""
        self.same("SELECT a OR b AND c", sel_expr(B("OR", col("a"), B("AND", col("b"), col("c"))), "a OR b AND c"))
        self.same("SELECT a AND b OR c", sel_expr(B("OR", B("AND", col("a"), col("b")), col("c")), "a AND b OR c"))
        self.same("SELECT NOT a OR b", sel_expr(B("OR", U("NOT", col("a")), col("b")), "NOT a OR b"))
        self.same("SELECT NOT a AND b", sel_expr(B("AND", U("NOT", col("a")), col("b")), "NOT a AND b"))
        self.same("SELECT NOT a = b", sel_expr(U("NOT", B("=", col("a"), col("b"))), "NOT a = b"))
        self.same("SELECT NOT NOT a", sel_expr(U("NOT", U("NOT", col("a"))), "NOT NOT a"))

    def test_AST_06_comparison_vs_concat_and_additive(self):
        """R-EXPR-01: comparison looser than ||, || looser than + -."""
        self.same("SELECT a = b || c", sel_expr(B("=", col("a"), B("||", col("b"), col("c"))), "a = b || c"))
        self.same("SELECT a || b = c", sel_expr(B("=", B("||", col("a"), col("b")), col("c")), "a || b = c"))
        self.same("SELECT a + b || c", sel_expr(B("||", B("+", col("a"), col("b")), col("c")), "a + b || c"))
        self.same("SELECT a || b + c", sel_expr(B("||", col("a"), B("+", col("b"), col("c"))), "a || b + c"))
        self.same("SELECT a + b < c * d", sel_expr(B("<", B("+", col("a"), col("b")), B("*", col("c"), col("d"))), "a + b < c * d"))

    def test_AST_07_unary_minus_binds_tighter_than_multiplication(self):
        """R-EXPR-16."""
        self.same("SELECT -a * b", sel_expr(B("*", U("-", col("a")), col("b")), "-a * b"))
        self.same("SELECT 2 - -1", sel_expr(B("-", L(2), U("-", L(1))), "2 - -1"))
        self.same("SELECT -(a + b)", sel_expr(U("-", B("+", col("a"), col("b"))), "-(a + b)"))

    def test_AST_08_comparison_operators_and_not_equal_normalisation(self):
        """Design rule 2: != becomes <>."""
        for sql_op, ast_op in [("=", "="), ("<>", "<>"), ("!=", "<>"), ("<", "<"), ("<=", "<="), (">", ">"), (">=", ">=")]:
            text = "a %s b" % sql_op
            self.same("SELECT " + text, sel_expr(B(ast_op, col("a"), col("b")), text))

    # ------------------------------------------------------------ predicates
    def test_AST_09_is_null(self):
        """Design: IsNull(operand, negated)."""
        self.same("SELECT a IS NULL, a IS NOT NULL", sel([
            item(N.IsNull(operand=col("a"), negated=False), "a IS NULL"),
            item(N.IsNull(operand=col("a"), negated=True), "a IS NOT NULL")]))
        self.same("SELECT NOT a IS NULL", sel_expr(U("NOT", N.IsNull(operand=col("a"), negated=False)), "NOT a IS NULL"))

    def test_AST_10_in_list(self):
        """Design: InList(operand, items tuple, negated)."""
        self.same("SELECT a IN (1, 2), a NOT IN (NULL)", sel([
            item(N.InList(operand=col("a"), items=(L(1), L(2)), negated=False), "a IN (1, 2)"),
            item(N.InList(operand=col("a"), items=(L(None),), negated=True), "a NOT IN (NULL)")]))
        self.same("SELECT NOT a IN (1)", sel_expr(U("NOT", N.InList(operand=col("a"), items=(L(1),), negated=False)), "NOT a IN (1)"))

    def test_AST_11_like(self):
        """Design: Like(operand, pattern, negated)."""
        self.same("SELECT a LIKE 'x%', a NOT LIKE 'y' || 'z'", sel([
            item(N.Like(operand=col("a"), pattern=L("x%"), negated=False), "a LIKE 'x%'"),
            item(N.Like(operand=col("a"), pattern=B("||", L("y"), L("z")), negated=True), "a NOT LIKE 'y' || 'z'")]))

    def test_AST_12_between(self):
        """Design: bounds parse at concat level, so the AND belongs to BETWEEN."""
        self.same("SELECT a BETWEEN 1 AND 2, a NOT BETWEEN 1 AND 2", sel([
            item(N.Between(operand=col("a"), low=L(1), high=L(2), negated=False), "a BETWEEN 1 AND 2"),
            item(N.Between(operand=col("a"), low=L(1), high=L(2), negated=True), "a NOT BETWEEN 1 AND 2")]))
        self.same("SELECT x BETWEEN 1 AND 10 AND y", sel_expr(
            B("AND", N.Between(operand=col("x"), low=L(1), high=L(10), negated=False), col("y")), "x BETWEEN 1 AND 10 AND y"))
        self.same("SELECT 1 + 2 BETWEEN 3 AND 3", sel_expr(
            N.Between(operand=B("+", L(1), L(2)), low=L(3), high=L(3), negated=False), "1 + 2 BETWEEN 3 AND 3"))
        self.same("SELECT x BETWEEN a + 1 AND b * 2", sel_expr(
            N.Between(operand=col("x"), low=B("+", col("a"), L(1)), high=B("*", col("b"), L(2)), negated=False),
            "x BETWEEN a + 1 AND b * 2"))

    # ------------------------------------------------------------ columns and aggregates
    def test_AST_13_column_refs_preserve_case_and_qualifier(self):
        """Design: names stored as written; t.c -> table='t'."""
        self.same("SeLeCt Id, T.Name, e.SAL FrOm Emp", sel(
            [item(col("Id"), "Id"), item(col("Name", "T"), "T.Name"), item(col("SAL", "e"), "e.SAL")],
            from_table=tref("Emp")))

    def test_AST_14_aggregates(self):
        """Design: Aggregate(func upper, arg, distinct)."""
        self.same("SELECT count(*), COUNT(a), Count(DISTINCT a), sum(a + 1), avg(a), MIN(a), max(a)", sel([
            item(N.Aggregate(func="COUNT", arg=None, distinct=False), "count(*)"),
            item(N.Aggregate(func="COUNT", arg=col("a"), distinct=False), "COUNT(a)"),
            item(N.Aggregate(func="COUNT", arg=col("a"), distinct=True), "Count(DISTINCT a)"),
            item(N.Aggregate(func="SUM", arg=B("+", col("a"), L(1)), distinct=False), "sum(a + 1)"),
            item(N.Aggregate(func="AVG", arg=col("a"), distinct=False), "avg(a)"),
            item(N.Aggregate(func="MIN", arg=col("a"), distinct=False), "MIN(a)"),
            item(N.Aggregate(func="MAX", arg=col("a"), distinct=False), "max(a)")]))

    def test_AST_14b_aggregate_in_expression(self):
        """Aggregates are primaries."""
        self.same("SELECT SUM(a) / COUNT(*)", sel_expr(
            B("/", N.Aggregate(func="SUM", arg=col("a"), distinct=False),
              N.Aggregate(func="COUNT", arg=None, distinct=False)), "SUM(a) / COUNT(*)"))

    # ------------------------------------------------------------ select list
    def test_AST_15_star_forms(self):
        """Design: Star, QualifiedStar(table)."""
        self.same("SELECT *, t.*, a FROM t", sel(
            [N.Star(), N.QualifiedStar(table="t"), item(col("a"), "a")], from_table=tref("t")))
        self.same("SELECT DISTINCT * FROM t", sel([N.Star()], from_table=tref("t"), distinct=True))

    def test_AST_16_aliases_and_text(self):
        """Design: ExprItem.text is the exact source slice, even when aliased."""
        self.same("SELECT a + 1 AS x, b AS y, count(*) AS n", sel([
            item(B("+", col("a"), L(1)), "a + 1", "x"), item(col("b"), "b", "y"),
            item(N.Aggregate(func="COUNT", arg=None, distinct=False), "count(*)", "n")]))

    def test_AST_16b_text_slice_trims_outer_whitespace_keeps_inner(self):
        """Design: text = sql[first.pos : last.end]."""
        self.same("SELECT   a  +  1   FROM t", sel(
            [item(B("+", col("a"), L(1)), "a  +  1")], from_table=tref("t")))
        self.same("SELECT a+1,a +1 , a+ 1 FROM t", sel([
            item(B("+", col("a"), L(1)), "a+1"), item(B("+", col("a"), L(1)), "a +1"),
            item(B("+", col("a"), L(1)), "a+ 1")], from_table=tref("t")))

    def test_AST_16c_text_slice_keeps_interior_comment_and_newline(self):
        """Design: comments inside the slice are kept verbatim."""
        self.same("SELECT a -- c\n + 1 FROM t", sel(
            [item(B("+", col("a"), L(1)), "a -- c\n + 1")], from_table=tref("t")))
        self.same("SELECT 1 -- trailing comment is not part of the text", sel([item(L(1), "1")]))

    def test_AST_16d_text_with_parentheses_and_strings(self):
        """Design: slice starts at the first token (the parenthesis) and ends at the last."""
        self.same("SELECT (a + 1) * 2 , 'x  y' || 'z'", sel([
            item(B("*", B("+", col("a"), L(1)), L(2)), "(a + 1) * 2"),
            item(B("||", L("x  y"), L("z")), "'x  y' || 'z'")]))

    def test_AST_17_no_from_with_where(self):
        """Design: from_table None, joins ()."""
        s = parse("SELECT 1 WHERE TRUE")
        self.assertIsNone(s.from_table)
        self.assertEqual(s.joins, ())
        self.same("SELECT 1 WHERE TRUE", sel([item(L(1), "1")], where=L(True)))

    def test_AST_18_trailing_semicolon_gives_same_tree(self):
        """R-API-05."""
        self.same("SELECT 1;", sel([item(L(1), "1")]))
        self.same("SELECT 1 ;  ", sel([item(L(1), "1")]))

    # ------------------------------------------------------------ FROM / JOIN
    def test_AST_19_table_refs_and_aliases(self):
        """Design: TableRef(name, alias); `emp e` and `emp AS e` are the same tree."""
        e = sel([item(col("a"), "a")], from_table=tref("Emp", "E"))
        self.same("SELECT a FROM Emp E", e)
        self.same("SELECT a FROM Emp AS E", e)
        self.same("SELECT a FROM emp", sel([item(col("a"), "a")], from_table=tref("emp")))

    def test_AST_20_join_kinds(self):
        """Design: Join(kind INNER|LEFT, table, on)."""
        on = B("=", col("x", "a"), col("y", "b"))
        for sql_kw, kind in [("JOIN", "INNER"), ("INNER JOIN", "INNER"), ("LEFT JOIN", "LEFT"), ("LEFT OUTER JOIN", "LEFT"),
                             ("left outer join", "LEFT"), ("inner join", "INNER")]:
            with self.subTest(kw=sql_kw):
                self.same("SELECT 1 FROM a %s b ON a.x = b.y" % sql_kw, sel(
                    [item(L(1), "1")], from_table=tref("a"), joins=[N.Join(kind=kind, table=tref("b"), on=on)]))

    def test_AST_21_chained_joins_with_aliases(self):
        """R-JOIN-06: joins keep source order."""
        self.same("SELECT 1 FROM emp e JOIN dept AS d ON e.dept_id = d.id LEFT JOIN dept d2 ON d2.id = d.id + 1", sel(
            [item(L(1), "1")], from_table=tref("emp", "e"), joins=[
                N.Join(kind="INNER", table=tref("dept", "d"), on=B("=", col("dept_id", "e"), col("id", "d"))),
                N.Join(kind="LEFT", table=tref("dept", "d2"),
                       on=B("=", col("id", "d2"), B("+", col("id", "d"), L(1))))]))

    # ------------------------------------------------------------ clauses
    def test_AST_22_full_select(self):
        """Design: all clause fields of Select."""
        self.same("SELECT DISTINCT a, b FROM t WHERE a > 1 GROUP BY a, b HAVING COUNT(*) > 1 ORDER BY a, b DESC LIMIT 5 OFFSET 2",
                  sel([item(col("a"), "a"), item(col("b"), "b")], from_table=tref("t"),
                      where=B(">", col("a"), L(1)), group_by=[col("a"), col("b")],
                      having=B(">", N.Aggregate(func="COUNT", arg=None, distinct=False), L(1)),
                      order_by=[N.OrderItem(expr=col("a"), descending=False), N.OrderItem(expr=col("b"), descending=True)],
                      limit=5, offset=2, distinct=True))

    def test_AST_23_order_by_forms(self):
        """Design: ordinals stay Literal(int) / Unary('-', Literal); ASC is not descending."""
        self.same("SELECT a FROM t ORDER BY 2 DESC, a ASC, -1, x + 1 desc", sel(
            [item(col("a"), "a")], from_table=tref("t"), order_by=[
                N.OrderItem(expr=L(2), descending=True), N.OrderItem(expr=col("a"), descending=False),
                N.OrderItem(expr=U("-", L(1)), descending=False),
                N.OrderItem(expr=B("+", col("x"), L(1)), descending=True)]))

    def test_AST_24_limit_offset_are_plain_ints(self):
        """Design: limit/offset non-negative Python ints; offset only with limit."""
        s = parse("SELECT a FROM t LIMIT 0")
        self.assertEqual((s.limit, s.offset), (0, None))
        self.assertIs(type(s.limit), int)
        s = parse("SELECT a FROM t LIMIT 7 OFFSET 0")
        self.assertEqual((s.limit, s.offset), (7, 0))
        s = parse("SELECT a FROM t")
        self.assertEqual((s.limit, s.offset, s.group_by, s.order_by, s.joins, s.having, s.where),
                         (None, None, (), (), (), None, None))

    # ------------------------------------------------------------ statements
    def test_AST_25_insert(self):
        """Design: Insert(table, columns|None, rows tuple of tuples)."""
        self.same("INSERT INTO T (a, B) VALUES (1, 'x'), (-2, NULL)", N.Insert(
            table="T", columns=("a", "B"), rows=((L(1), L("x")), (U("-", L(2)), L(None)))))
        self.same("insert into t values (1 + 2)", N.Insert(table="t", columns=None, rows=((B("+", L(1), L(2)),),)))

    def test_AST_26_update(self):
        """Design: Update(table, assignments, where)."""
        self.same("UPDATE t SET a = 1, B = a + 1 WHERE a > 0", N.Update(
            table="t", assignments=(N.Assignment(column="a", value=L(1)),
                                    N.Assignment(column="B", value=B("+", col("a"), L(1)))),
            where=B(">", col("a"), L(0))))
        self.same("UPDATE t SET a = NULL", N.Update(table="t", assignments=(N.Assignment(column="a", value=L(None)),), where=None))

    def test_AST_27_delete(self):
        """Design: Delete(table, where)."""
        self.same("DELETE FROM t WHERE a = 1", N.Delete(table="t", where=B("=", col("a"), L(1))))
        self.same("delete from t", N.Delete(table="t", where=None))

    def test_AST_28_create_table(self):
        """Design: ColumnDef flags exactly as written; type uppercased; name case kept."""
        self.same("CREATE TABLE T (Id int PRIMARY KEY NOT NULL, n TEXT NOT NULL, r real, b Bool, k INT PRIMARY KEY)",
                  N.CreateTable(name="T", columns=(
                      N.ColumnDef(name="Id", type_name="INT", primary_key=True, not_null=True),
                      N.ColumnDef(name="n", type_name="TEXT", primary_key=False, not_null=True),
                      N.ColumnDef(name="r", type_name="REAL", primary_key=False, not_null=False),
                      N.ColumnDef(name="b", type_name="BOOL", primary_key=False, not_null=False),
                      N.ColumnDef(name="k", type_name="INT", primary_key=True, not_null=False))))

    def test_AST_29_drop_and_transaction_statements(self):
        """Design: DropTable, Begin, Commit, Rollback."""
        self.same("DROP TABLE Foo", N.DropTable(name="Foo"))
        self.same("begin", N.Begin())
        self.same("COMMIT;", N.Commit())
        self.same("RollBack", N.Rollback())

    def test_AST_30_nodes_are_hashable_frozen_dataclasses(self):
        """Design: frozen dataclasses (hashable, immutable)."""
        s = parse("SELECT a + 1 FROM t WHERE a IN (1, 2)")
        hash(s)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s.distinct = True

    def test_AST_31_sequences_are_tuples(self):
        """Design: sequences are tuples, never lists."""
        s = parse("SELECT a, b FROM t JOIN u ON TRUE WHERE a IN (1, 2) GROUP BY a ORDER BY a")
        self.assertIs(type(s.items), tuple)
        self.assertIs(type(s.joins), tuple)
        self.assertIs(type(s.group_by), tuple)
        self.assertIs(type(s.order_by), tuple)
        self.assertIs(type(s.where.items), tuple)
        ins = parse("INSERT INTO t (a) VALUES (1)")
        self.assertIs(type(ins.rows), tuple)
        self.assertIs(type(ins.rows[0]), tuple)
        self.assertIs(type(ins.columns), tuple)

    def test_AST_32_parse_errors_raise_sqlerror(self):
        """R-API-04: parse() raises only SQLError."""
        for sql in ["", "SELECT", "SELECT 1; SELECT 2", "SELECT 1 +", "FOO", ";", "SELECT 'a", "SELECT (1",
                    "SELECT 1 IN ()", "SELECT COUNT() FROM t", "SELECT 1 FROM a JOIN b", "SELECT a FROM t LIMIT -1"]:
            with self.subTest(sql=sql):
                with self.assertRaises(SQLError):
                    parse(sql)


if __name__ == "__main__":
    unittest.main()
