"""Name resolution and expression compilation (AST -> closure over a flat row)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import partial
from operator import itemgetter

from .ast_nodes import (
    Aggregate, Between, Binary, ColumnRef, Expr, InList, IsNull, Like, Literal, Unary,
)
from .errors import SQLError
from .storage import Column, Table
from .values import (
    and3, arith, check_bool, compare, concat, like, negate, not3, or3,
)

Evaluator = Callable[[Sequence[object]], object]

_CMP = frozenset(["=", "<>", "<", "<=", ">", ">="])
_ARITH = frozenset(["+", "-", "*", "/", "%"])


@dataclass(frozen=True, slots=True)
class Source:
    """One table in FROM/JOIN as seen by name resolution."""
    binding: str
    table_name: str
    columns: tuple[Column, ...]
    offset: int


class Scope:
    """Ordered FROM sources; maps column references to flat-row indexes."""

    def __init__(self) -> None:
        self.sources: list[Source] = []
        self.width = 0
        self.interned: dict[tuple, int] = {}

    def add(self, table: Table, alias: str | None) -> Source:
        """Append a source; duplicate binding (alias or name) is an error."""
        binding = (alias or table.name).lower()
        if any(s.binding == binding for s in self.sources):
            raise SQLError(f"duplicate table name or alias: {binding}")
        src = Source(binding, table.name, table.columns, self.width)
        self.sources.append(src)
        self.width += len(table.columns)
        return src

    def resolve(self, table: str | None, name: str) -> int:
        """Flat index of a column reference; unknown/ambiguous is an error."""
        lname = name.lower()
        if table is not None:
            ltable = table.lower()
            for s in self.sources:
                if s.binding == ltable:
                    for i, c in enumerate(s.columns):
                        if c.name.lower() == lname:
                            return s.offset + i
                    raise SQLError(f"no such column: {table}.{name}")
            raise SQLError(f"unknown table qualifier: {table}")
        found = -1
        for s in self.sources:
            for i, c in enumerate(s.columns):
                if c.name.lower() == lname:
                    if found >= 0:
                        raise SQLError(f"ambiguous column name: {name}")
                    found = s.offset + i
        if found < 0:
            raise SQLError(f"no such column: {name}")
        return found

    def column_at(self, index: int) -> Column:
        """Column definition at a flat index."""
        for s in self.sources:
            if s.offset <= index < s.offset + len(s.columns):
                return s.columns[index - s.offset]
        raise SQLError("column index out of range")


@dataclass
class GroupContext:
    """Slots of the pseudo-row (base row + aggregates + group keys)."""
    scope: Scope
    key_slots: dict[int, int] = field(default_factory=dict)
    agg_slots: dict[int, int] = field(default_factory=dict)


def _node_keys(expr: Expr, scope: Scope) -> dict[int, int]:
    """Interned structural key (a small int) of every node, by ``id(node)``.

    Columns are keyed by resolved index, literals by type and value.  Keys are
    hash-consed in ``scope.interned`` so they stay O(1) to compare and hash
    however deep the tree is; computed iteratively (post-order).
    """
    keys: dict[int, int] = {}
    interned = scope.interned
    stack: list[tuple[Expr, bool]] = [(expr, False)]
    while stack:
        node, expanded = stack.pop()
        if not expanded:
            stack.append((node, True))
            stack.extend((c, False) for c in reversed(_children(node)))
            continue
        t = type(node)
        if t is Literal:
            raw: tuple = ("lit", type(node.value).__name__, node.value)
        elif t is ColumnRef:
            raw = ("col", scope.resolve(node.table, node.name))
        else:
            kids = tuple(keys[id(c)] for c in _children(node))
            if t is Unary or t is Binary:
                raw = ("op", node.op, kids)
            elif t is IsNull:
                raw = ("isnull", node.negated, kids)
            elif t is InList:
                raw = ("in", node.negated, kids)
            elif t is Like:
                raw = ("like", node.negated, kids)
            elif t is Between:
                raw = ("between", node.negated, kids)
            elif t is Aggregate:
                raw = ("agg", node.func, node.distinct, kids)
            else:
                raise SQLError("unsupported expression")
        keys[id(node)] = interned.setdefault(raw, len(interned))
    return keys


def node_key(expr: Expr, scope: Scope) -> int:
    """Structural key of ``expr``: equal keys iff structurally equal (per scope)."""
    return _node_keys(expr, scope)[id(expr)]


def _children(expr: Expr) -> tuple:
    t = type(expr)
    if t is Unary:
        return (expr.operand,)
    if t is Binary:
        return (expr.left, expr.right)
    if t is IsNull:
        return (expr.operand,)
    if t is InList:
        return (expr.operand, *expr.items)
    if t is Like:
        return (expr.operand, expr.pattern)
    if t is Between:
        return (expr.operand, expr.low, expr.high)
    if t is Aggregate:
        return () if expr.arg is None else (expr.arg,)
    return ()


def walk(expr: Expr) -> Iterator[Expr]:
    """Iterative pre-order traversal."""
    stack = [expr]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(_children(node)))


def contains_aggregate(expr: Expr) -> bool:
    """True if any node of ``expr`` is an aggregate call."""
    return any(type(n) is Aggregate for n in walk(expr))


def collect_aggregates(expr: Expr) -> list[Aggregate]:
    """Outermost aggregates in walk order; nested aggregates are an error."""
    found: list[Aggregate] = []
    for node in walk(expr):
        if type(node) is Aggregate:
            if node.arg is not None and contains_aggregate(node.arg):
                raise SQLError("aggregate functions cannot be nested")
            found.append(node)
    return found


def is_true(v: object) -> bool:
    """Condition test: only ``True`` keeps; NULL/FALSE drop; other values are errors."""
    if v is True:
        return True
    if v is None or v is False:
        return False
    raise SQLError("condition must be BOOL or NULL")


# A compiled op is (arity, fn, variadic).  Arity 0: ``fn(row)`` yields a value.
# Otherwise ``fn`` maps the child values (positional, or one list if variadic).
_Op = tuple[int, Callable, bool]

_CLOSURE_DEPTH = 80   # deeper trees use the iterative stack evaluator


def _and(a: object, b: object) -> object:
    return and3(check_bool(a), check_bool(b))


def _or(a: object, b: object) -> object:
    return or3(check_bool(a), check_bool(b))


def _not(a: object) -> object:
    return not3(check_bool(a))


def _is_null(a: object) -> bool:
    return a is None


def _is_not_null(a: object) -> bool:
    return a is not None


def _not_like(a: object, p: object) -> object:
    return not3(like(a, p))


def _between(x: object, lo: object, hi: object) -> object:
    return and3(compare(">=", x, lo), compare("<=", x, hi))


def _not_between(x: object, lo: object, hi: object) -> object:
    return not3(_between(x, lo, hi))


def _in(vals: list, negated: bool) -> object:
    v = vals[0]
    if v is None:
        return None
    saw_null = False
    res: bool | None = False
    for x in vals[1:]:
        c = compare("=", v, x)
        if c is True:
            res = True
            break
        if c is None:
            saw_null = True
    else:
        res = None if saw_null else False
    return not3(res) if negated else res


def _operator_op(expr: Expr) -> _Op:
    """Op for a non-leaf node (children are supplied at evaluation time)."""
    t = type(expr)
    if t is Unary:
        if expr.op == "NOT":
            return (1, _not, False)
        if expr.op == "-":
            return (1, negate, False)
        raise SQLError(f"unknown unary operator {expr.op}")
    if t is Binary:
        op = expr.op
        if op == "AND":
            return (2, _and, False)
        if op == "OR":
            return (2, _or, False)
        if op in _CMP:
            return (2, partial(compare, op), False)
        if op == "||":
            return (2, concat, False)
        if op in _ARITH:
            return (2, partial(arith, op), False)
        raise SQLError(f"unknown operator {op}")
    if t is IsNull:
        return (1, _is_not_null if expr.negated else _is_null, False)
    if t is InList:
        return (1 + len(expr.items), _in_neg if expr.negated else _in_pos, True)
    if t is Like:
        return (2, _not_like if expr.negated else like, False)
    if t is Between:
        return (3, _not_between if expr.negated else _between, False)
    raise SQLError("unsupported expression")


def _in_pos(vals: list) -> object:
    return _in(vals, False)


def _in_neg(vals: list) -> object:
    return _in(vals, True)


def _emit(expr: Expr, scope: Scope, group: GroupContext | None) -> list[_Op]:
    """Iteratively translate ``expr`` into a post-order op list."""
    keys = _node_keys(expr, scope) if group is not None else {}
    prog: list[_Op] = []
    stack: list[tuple[Expr, bool]] = [(expr, False)]
    while stack:
        node, expanded = stack.pop()
        t = type(node)
        if expanded:
            prog.append(_operator_op(node))
            continue
        if group is None:
            if t is Aggregate:
                raise SQLError("aggregate functions are not allowed here")
        else:
            if t is Aggregate:
                slot = group.agg_slots.get(keys[id(node)])
                if slot is None:
                    raise SQLError("aggregate functions are not allowed here")
                prog.append((0, itemgetter(slot), False))
                continue
            if group.key_slots:
                slot = group.key_slots.get(keys[id(node)])
                if slot is not None:
                    prog.append((0, itemgetter(slot), False))
                    continue
            if t is ColumnRef:
                raise SQLError(
                    f"column {node.name} must appear in GROUP BY or inside an aggregate")
        if t is Literal:
            prog.append((0, partial(_const, node.value), False))
        elif t is ColumnRef:
            prog.append((0, itemgetter(scope.resolve(node.table, node.name)), False))
        else:
            _operator_op(node)  # validate operator now, before any row runs
            stack.append((node, True))
            stack.extend((c, False) for c in reversed(_children(node)))
    return prog


def _const(value: object, _row: Sequence[object]) -> object:
    return value


def _closure(op: _Op, kids: list[Evaluator]) -> Evaluator:
    n, f, variadic = op
    if variadic:
        return lambda r: f([k(r) for k in kids])
    if n == 1:
        a, = kids
        return lambda r: f(a(r))
    if n == 2:
        a, b = kids
        return lambda r: f(a(r), b(r))
    a, b, c = kids
    return lambda r: f(a(r), b(r), c(r))


def _prog_depth(prog: list[_Op]) -> int:
    depths: list[int] = []
    for n, _f, _v in prog:
        if n == 0:
            depths.append(1)
        else:
            d = max(depths[-n:]) + 1
            del depths[-n:]
            depths.append(d)
    return depths[0]


def _stack_evaluator(prog: list[_Op]) -> Evaluator:
    """Evaluate a post-order program with an explicit value stack (no recursion)."""
    def run(r: Sequence[object]) -> object:
        st: list[object] = []
        for n, f, variadic in prog:
            if n == 0:
                st.append(f(r))
            elif variadic:
                vals = st[-n:]
                del st[-n:]
                st.append(f(vals))
            elif n == 1:
                st[-1] = f(st[-1])
            elif n == 2:
                b = st.pop()
                st[-1] = f(st[-1], b)
            else:
                c = st.pop()
                b = st.pop()
                st[-1] = f(st[-1], b, c)
        return st[0]
    return run


def compile_expr(expr: Expr, scope: Scope, group: GroupContext | None = None) -> Evaluator:
    """Compile ``expr`` to ``f(row) -> value``.

    Without ``group`` aggregates are errors.  With ``group`` the row is a
    pseudo-row: aggregates and GROUP BY expressions read their slots and any
    other column reference is an error.  Compilation and evaluation use no
    Python recursion proportional to expression depth: shallow trees become
    nested closures, deep ones run on an explicit stack.
    """
    prog = _emit(expr, scope, group)
    if _prog_depth(prog) > _CLOSURE_DEPTH:
        return _stack_evaluator(prog)
    built: list[Evaluator] = []
    for op in prog:
        n = op[0]
        if n == 0:
            built.append(op[1])
        else:
            kids = built[-n:]
            del built[-n:]
            built.append(_closure(op, kids))
    return built[0]
