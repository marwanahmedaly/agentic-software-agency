"""SQL parser: recursive descent for statements, iterative precedence climbing
for expressions.

``parse(sql)`` returns one ``Statement`` or raises ``SQLError`` (never any other
exception type).  Expression parsing uses an explicit stack, so no Python
recursion happens regardless of nesting; ``MAX_NEST`` bounds the number of
simultaneously open constructs (parentheses, NOT, unary minus, IN lists,
aggregate arguments) and a final iterative traversal enforces
``MAX_EXPR_DEPTH`` on the depth of every finished expression tree (this also
caps left-associative chains such as ``1+1+...``).
"""

from __future__ import annotations

from .ast_nodes import (
    Aggregate, Assignment, Begin, Between, Binary, ColumnDef, ColumnRef, Commit,
    CreateTable, Delete, DropTable, Expr, ExprItem, InList, Insert, IsNull, Join,
    Like, Literal, OrderItem, QualifiedStar, Rollback, Select, SelectItem, Star,
    Statement, TableRef, Unary, Update,
)
from .errors import SQLError
from .lexer import Token, tokenize

MAX_NEST: int = 400
MAX_EXPR_DEPTH: int = 1100

_AGG_FUNCS = frozenset(["COUNT", "SUM", "AVG", "MIN", "MAX"])
_TYPES = frozenset(["INT", "REAL", "TEXT", "BOOL"])
_CMP_OPS = frozenset(["=", "<>", "!=", "<", "<=", ">", ">="])
_UNSUPPORTED_JOIN_WORDS = frozenset(["CROSS", "RIGHT", "FULL", "NATURAL"])

# Binary operator precedence: OR < AND < (NOT) < comparison < || < +- < */% < (unary -).
_OP_PREC = {"=": 4, "<>": 4, "!=": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
            "||": 5, "+": 6, "-": 6, "*": 7, "/": 7, "%": 7}
_NOT_LEVEL = 3   # NOT is only legal where an operand of at least this loose level is expected
_NEG_PREC = 8

# Expression stack frames: (kind, prec, operand_level, nest_cost, a, b, c).
# A frame waits for its right operand; ``prec`` is the precedence at which it
# is reduced (0 = container, closed only by ')' / ','), ``operand_level`` is
# the loosest precedence level the awaited operand may have.
_BIN, _LIKE, _NOT, _NEG, _BTW0, _BTW1, _PAREN, _IN, _AGG = range(9)


class _Parser:
    def __init__(self, sql: str, tokens: list[Token]) -> None:
        self.sql = sql
        self.toks = tokens
        self.i = 0

    # ------------------------------------------------------------ primitives
    def peek(self) -> Token:
        return self.toks[self.i]

    def fail(self, what: str) -> SQLError:
        tok = self.peek()
        got = "end of input" if tok.kind == "EOF" else repr(self.sql[tok.pos:tok.end][:30])
        return SQLError(f"syntax error: expected {what}, found {got}")

    def is_kw(self, word: str) -> bool:
        tok = self.toks[self.i]
        return tok.kind == "KW" and tok.value == word

    def is_op(self, op: str) -> bool:
        tok = self.toks[self.i]
        return tok.kind == "OP" and tok.value == op

    def accept_kw(self, word: str) -> bool:
        if self.is_kw(word):
            self.i += 1
            return True
        return False

    def accept_op(self, op: str) -> bool:
        if self.is_op(op):
            self.i += 1
            return True
        return False

    def expect_kw(self, word: str) -> None:
        if not self.accept_kw(word):
            raise self.fail(word)

    def expect_op(self, op: str) -> None:
        if not self.accept_op(op):
            raise self.fail(repr(op))

    def ident(self) -> str:
        tok = self.peek()
        if tok.kind != "IDENT":
            raise self.fail("identifier")
        self.i += 1
        return str(tok.value)

    def is_word(self, word: str) -> bool:
        """Contextual (non-reserved) word: an IDENT matching case-insensitively."""
        tok = self.toks[self.i]
        return tok.kind == "IDENT" and str(tok.value).upper() == word

    # ------------------------------------------------------------ statements
    def statement(self) -> Statement:
        tok = self.peek()
        if tok.kind == "EOF":
            raise SQLError("empty statement")
        stmt: Statement
        if tok.kind != "KW":
            raise self.fail("a statement")
        word = tok.value
        if word == "SELECT":
            stmt = self.select()
        elif word == "INSERT":
            stmt = self.insert()
        elif word == "UPDATE":
            stmt = self.update()
        elif word == "DELETE":
            stmt = self.delete()
        elif word == "CREATE":
            stmt = self.create()
        elif word == "DROP":
            self.i += 1
            self.expect_kw("TABLE")
            stmt = DropTable(self.ident())
        elif word in ("BEGIN", "COMMIT", "ROLLBACK"):
            self.i += 1
            stmt = Begin() if word == "BEGIN" else Commit() if word == "COMMIT" else Rollback()
        else:
            raise self.fail("a statement")
        self.accept_op(";")
        if self.peek().kind != "EOF":
            raise self.fail("end of statement")
        return stmt

    def create(self) -> CreateTable:
        self.i += 1
        self.expect_kw("TABLE")
        name = self.ident()
        self.expect_op("(")
        cols = [self.coldef()]
        while self.accept_op(","):
            cols.append(self.coldef())
        self.expect_op(")")
        return CreateTable(name, tuple(cols))

    def coldef(self) -> ColumnDef:
        name = self.ident()
        tok = self.peek()
        if tok.kind != "IDENT" or str(tok.value).upper() not in _TYPES:
            raise self.fail("column type INT, REAL, TEXT or BOOL")
        self.i += 1
        type_name = str(tok.value).upper()
        pk = nn = False
        while True:
            if self.is_word("PRIMARY"):
                if pk:
                    raise SQLError("syntax error: PRIMARY KEY given twice")
                self.i += 1
                if not self.is_word("KEY"):
                    raise self.fail("KEY")
                self.i += 1
                pk = True
            elif self.is_kw("NOT"):
                if nn:
                    raise SQLError("syntax error: NOT NULL given twice")
                self.i += 1
                self.expect_kw("NULL")
                nn = True
            else:
                break
        return ColumnDef(name, type_name, pk, nn)

    def insert(self) -> Insert:
        self.i += 1
        self.expect_kw("INTO")
        table = self.ident()
        columns: tuple[str, ...] | None = None
        if self.accept_op("("):
            names = [self.ident()]
            while self.accept_op(","):
                names.append(self.ident())
            self.expect_op(")")
            columns = tuple(names)
        self.expect_kw("VALUES")
        rows = [self.tuple_()]
        while self.accept_op(","):
            rows.append(self.tuple_())
        return Insert(table, columns, tuple(rows))

    def tuple_(self) -> tuple[Expr, ...]:
        self.expect_op("(")
        items = [self.expr()]
        while self.accept_op(","):
            items.append(self.expr())
        self.expect_op(")")
        return tuple(items)

    def update(self) -> Update:
        self.i += 1
        table = self.ident()
        self.expect_kw("SET")
        assigns = [self.assign()]
        while self.accept_op(","):
            assigns.append(self.assign())
        where = self.expr() if self.accept_kw("WHERE") else None
        return Update(table, tuple(assigns), where)

    def assign(self) -> Assignment:
        col = self.ident()
        self.expect_op("=")
        return Assignment(col, self.expr())

    def delete(self) -> Delete:
        self.i += 1
        self.expect_kw("FROM")
        table = self.ident()
        where = self.expr() if self.accept_kw("WHERE") else None
        return Delete(table, where)

    def select(self) -> Select:
        self.i += 1
        distinct = self.accept_kw("DISTINCT")
        items = [self.item()]
        while self.accept_op(","):
            items.append(self.item())
        from_table: TableRef | None = None
        joins: list[Join] = []
        if self.accept_kw("FROM"):
            from_table = self.tref()
            while True:
                join = self.join()
                if join is None:
                    break
                joins.append(join)
        where = self.expr() if self.accept_kw("WHERE") else None
        group_by: list[Expr] = []
        if self.accept_kw("GROUP"):
            self.expect_kw("BY")
            group_by.append(self.expr())
            while self.accept_op(","):
                group_by.append(self.expr())
        having = self.expr() if self.accept_kw("HAVING") else None
        order_by: list[OrderItem] = []
        if self.accept_kw("ORDER"):
            self.expect_kw("BY")
            order_by.append(self.order_item())
            while self.accept_op(","):
                order_by.append(self.order_item())
        limit = offset = None
        if self.accept_kw("LIMIT"):
            limit = self.int_literal()
            if self.accept_kw("OFFSET"):
                offset = self.int_literal()
        return Select(distinct, tuple(items), from_table, tuple(joins), where,
                      tuple(group_by), having, tuple(order_by), limit, offset)

    def int_literal(self) -> int:
        tok = self.peek()
        if tok.kind != "INT":
            raise self.fail("a non-negative integer literal")
        self.i += 1
        return int(tok.value)  # type: ignore[arg-type]

    def item(self) -> SelectItem:
        tok = self.peek()
        if tok.kind == "OP" and tok.value == "*":
            self.i += 1
            return Star()
        if tok.kind == "IDENT":
            t1, t2 = self.toks[self.i + 1], self.toks[self.i + 2] if self.i + 2 < len(self.toks) else self.toks[-1]
            if t1.kind == "OP" and t1.value == "." and t2.kind == "OP" and t2.value == "*":
                self.i += 3
                return QualifiedStar(str(tok.value))
        first = self.peek()
        expr = self.expr()
        text = self.sql[first.pos:self.toks[self.i - 1].end]
        alias = self.ident() if self.accept_kw("AS") else None
        return ExprItem(expr, alias, text)

    def tref(self) -> TableRef:
        name = self.ident()
        alias: str | None = None
        if self.accept_kw("AS"):
            alias = self.ident()
        elif self.peek().kind == "IDENT":
            word = str(self.peek().value).upper()
            nxt = self.toks[self.i + 1]
            if word in _UNSUPPORTED_JOIN_WORDS and nxt.kind == "KW" and nxt.value in ("JOIN", "OUTER", "INNER"):
                raise SQLError(f"unsupported join type {word}")
            alias = self.ident()
        return TableRef(name, alias)

    def join(self) -> Join | None:
        if self.is_kw("INNER"):
            self.i += 1
            self.expect_kw("JOIN")
            kind = "INNER"
        elif self.is_kw("JOIN"):
            self.i += 1
            kind = "INNER"
        elif self.is_kw("LEFT"):
            self.i += 1
            self.accept_kw("OUTER")
            self.expect_kw("JOIN")
            kind = "LEFT"
        else:
            if self.peek().kind == "IDENT" and str(self.peek().value).upper() in _UNSUPPORTED_JOIN_WORDS:
                nxt = self.toks[self.i + 1]
                if nxt.kind == "KW" and nxt.value in ("JOIN", "OUTER", "INNER"):
                    raise SQLError(f"unsupported join type {str(self.peek().value).upper()}")
            return None
        table = self.tref()
        self.expect_kw("ON")
        return Join(kind, table, self.expr())

    def order_item(self) -> OrderItem:
        expr = self.expr()
        desc = False
        if self.accept_kw("DESC"):
            desc = True
        else:
            self.accept_kw("ASC")
        return OrderItem(expr, desc)

    # ----------------------------------------------------------- expressions
    def expr(self) -> Expr:
        """Parse one expression with an explicit stack (no recursion).

        Grammar levels, loosest first: OR, AND, NOT, comparison / IS / IN /
        LIKE / BETWEEN (left-chained), ``||``, ``+ -``, ``* / %``, unary minus.
        """
        toks = self.toks
        stack: list[tuple] = []
        nest = 0
        while True:
            # ---- an operand is expected: prefix operators, then a primary
            lvl = stack[-1][2] if stack else 1
            tok = toks[self.i]
            kind = tok.kind
            val = tok.value
            if kind == "KW" and val == "NOT" and lvl <= _NOT_LEVEL:
                nest += 1
                if nest > MAX_NEST:
                    raise SQLError("expression nested too deeply")
                self.i += 1
                stack.append((_NOT, _NOT_LEVEL, _NOT_LEVEL, 1, None, None, None))
                continue
            if kind == "OP" and val == "-":
                self.i += 1
                nxt = toks[self.i]
                cost = 0 if nxt.kind == "OP" and nxt.value == "(" else 1
                nest += cost
                if nest > MAX_NEST:
                    raise SQLError("expression nested too deeply")
                stack.append((_NEG, _NEG_PREC, _NEG_PREC, cost, None, None, None))
                continue
            if kind == "OP" and val == "(":
                nest += 1
                if nest > MAX_NEST:
                    raise SQLError("expression nested too deeply")
                self.i += 1
                stack.append((_PAREN, 0, 1, 1, None, None, None))
                continue
            v: Expr
            if kind in ("INT", "REAL", "STRING"):
                self.i += 1
                v = Literal(val)  # type: ignore[arg-type]
            elif kind == "KW" and val in ("TRUE", "FALSE", "NULL"):
                self.i += 1
                v = Literal(True if val == "TRUE" else False if val == "FALSE" else None)
            elif kind == "IDENT":
                self.i += 1
                if self.is_op("("):
                    func = str(val).upper()
                    if func not in _AGG_FUNCS:
                        raise SQLError(f"unknown function {val}")
                    self.i += 1
                    if self.is_op("*"):
                        if func != "COUNT":
                            raise SQLError(f"{func}(*) is not supported")
                        self.i += 1
                        self.expect_op(")")
                        v = Aggregate(func, None, False)
                    else:
                        distinct = self.accept_kw("DISTINCT")
                        if distinct and func != "COUNT":
                            raise SQLError(f"DISTINCT is only supported in COUNT, not {func}")
                        nest += 1
                        if nest > MAX_NEST:
                            raise SQLError("expression nested too deeply")
                        stack.append((_AGG, 0, 1, 1, func, distinct, None))
                        continue
                elif self.is_op("."):
                    self.i += 1
                    v = ColumnRef(str(val), self.ident())
                else:
                    v = ColumnRef(None, str(val))
            else:
                raise self.fail("an expression")

            # ---- an operand is complete: apply operators, close containers
            while True:
                tok = toks[self.i]
                kind = tok.kind
                val = tok.value
                prec = 0
                if kind == "OP":
                    prec = _OP_PREC.get(val, 0)  # type: ignore[arg-type]
                elif kind == "KW":
                    if val == "OR":
                        prec = 1
                    elif val == "AND":
                        prec = 2
                    elif val in ("IS", "IN", "LIKE", "BETWEEN"):
                        prec = 4
                    elif val == "NOT":
                        nxt = toks[self.i + 1]
                        if nxt.kind == "KW" and nxt.value in ("IN", "LIKE", "BETWEEN"):
                            prec = 4
                threshold = prec or 1
                need_operand = False
                while stack:
                    f = stack[-1]
                    if f[1] < threshold:
                        break
                    fk = f[0]
                    if fk == _BTW0:
                        if kind == "KW" and val == "AND":
                            stack[-1] = (_BTW1, 4, 5, 0, f[4], f[5], v)
                            self.i += 1
                            need_operand = True
                            break
                        raise self.fail("AND")
                    stack.pop()
                    nest -= f[3]
                    if fk == _BIN:
                        v = Binary(f[4], f[5], v)
                    elif fk == _NOT:
                        v = Unary("NOT", v)
                    elif fk == _NEG:
                        v = Unary("-", v)
                    elif fk == _LIKE:
                        v = Like(f[4], v, f[5])
                    else:  # _BTW1
                        v = Between(f[4], f[6], v, f[5])
                if need_operand:
                    break
                if prec == 0:
                    if not stack:
                        return v
                    f = stack[-1]
                    fk = f[0]
                    if fk == _IN and self.is_op(","):
                        self.i += 1
                        f[6].append(v)
                        break
                    if not self.is_op(")"):
                        raise self.fail("')'")
                    self.i += 1
                    stack.pop()
                    nest -= 1
                    if fk == _IN:
                        f[6].append(v)
                        v = InList(f[4], tuple(f[6]), f[5])
                    elif fk == _AGG:
                        v = Aggregate(f[4], v, f[5])
                    continue  # _PAREN: the inner value stands for the parenthesised expression
                negated = False
                if val == "NOT":
                    negated = True
                    self.i += 1
                    val = toks[self.i].value
                    kind = "KW"
                if kind == "OP" or val in ("OR", "AND"):
                    self.i += 1
                    op = "<>" if val == "!=" else str(val)
                    stack.append((_BIN, prec, prec + 1, 0, op, v, None))
                    break
                if val == "IS":
                    self.i += 1
                    neg = self.accept_kw("NOT")
                    self.expect_kw("NULL")
                    v = IsNull(v, neg)
                    continue
                self.i += 1
                if val == "IN":
                    self.expect_op("(")
                    nest += 1
                    if nest > MAX_NEST:
                        raise SQLError("expression nested too deeply")
                    stack.append((_IN, 0, 1, 1, v, negated, []))
                elif val == "LIKE":
                    stack.append((_LIKE, 4, 5, 0, v, negated, None))
                else:  # BETWEEN
                    stack.append((_BTW0, 4, 5, 0, v, negated, None))
                break


# ------------------------------------------------------------- depth checking
def _children(node: object) -> tuple[object, ...]:
    """Direct sub-expressions of an expression node."""
    if isinstance(node, Binary):
        return (node.left, node.right)
    if isinstance(node, Unary):
        return (node.operand,)
    if isinstance(node, IsNull):
        return (node.operand,)
    if isinstance(node, InList):
        return (node.operand, *node.items)
    if isinstance(node, Like):
        return (node.operand, node.pattern)
    if isinstance(node, Between):
        return (node.operand, node.low, node.high)
    if isinstance(node, Aggregate):
        return () if node.arg is None else (node.arg,)
    return ()


def _statement_exprs(stmt: Statement) -> list[Expr]:
    exprs: list[Expr] = []
    if isinstance(stmt, Select):
        exprs.extend(it.expr for it in stmt.items if isinstance(it, ExprItem))
        exprs.extend(j.on for j in stmt.joins)
        exprs.extend(e for e in (stmt.where, stmt.having) if e is not None)
        exprs.extend(stmt.group_by)
        exprs.extend(o.expr for o in stmt.order_by)
    elif isinstance(stmt, Insert):
        for row in stmt.rows:
            exprs.extend(row)
    elif isinstance(stmt, Update):
        exprs.extend(a.value for a in stmt.assignments)
        if stmt.where is not None:
            exprs.append(stmt.where)
    elif isinstance(stmt, Delete):
        if stmt.where is not None:
            exprs.append(stmt.where)
    return exprs


def _check_depth(stmt: Statement) -> None:
    """Iteratively reject any expression tree deeper than MAX_EXPR_DEPTH."""
    stack = [(e, 1) for e in _statement_exprs(stmt)]
    while stack:
        node, depth = stack.pop()
        if depth > MAX_EXPR_DEPTH:
            raise SQLError("expression too deeply nested")
        for child in _children(node):
            stack.append((child, depth + 1))


def parse(sql: str) -> Statement:
    """Parse exactly one SQL statement (optional trailing ';').

    Raises SQLError for invalid input, including empty input and over-deep
    nesting (more than MAX_NEST open constructs or an expression tree deeper
    than MAX_EXPR_DEPTH); no other exception type escapes.
    """
    try:
        if not isinstance(sql, str):
            raise SQLError("sql must be a string")
        parser = _Parser(sql, tokenize(sql))
        stmt = parser.statement()
        _check_depth(stmt)
        return stmt
    except RecursionError:
        raise SQLError("statement too deeply nested") from None
