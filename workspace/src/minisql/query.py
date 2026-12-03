"""SELECT pipeline: join, where, group, having, projection, distinct, order, limit.

All name resolution and aggregate-placement checks happen at compile time,
before any row is processed.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import reduce
from operator import itemgetter

from .aggregates import compute_aggregate
from .ast_nodes import (
    Binary, ColumnRef, Expr, ExprItem, Literal, QualifiedStar, Select, Star, Unary,
)
from .errors import SQLError
from .expr_eval import (
    Evaluator, GroupContext, Scope, collect_aggregates, compile_expr,
    contains_aggregate, is_true, node_key,
)
from .result import Result
from .storage import Storage
from .values import hash_key, sort_key

_TYPE_FAMILY = {"INT": "num", "REAL": "num", "TEXT": "text", "BOOL": "bool"}


@dataclass
class _JoinPlan:
    kind: str
    right_rows: list[tuple]
    right_width: int
    on: Evaluator | None
    left_idx: list[int]
    right_idx: list[int]
    residual: Evaluator | None


def _conjuncts(expr: Expr) -> list[Expr]:
    """Top-level AND conjuncts in source order (iterative)."""
    out: list[Expr] = []
    stack = [expr]
    while stack:
        node = stack.pop()
        if type(node) is Binary and node.op == "AND":
            stack.append(node.right)
            stack.append(node.left)
        else:
            out.append(node)
    return out


def _plan_join(kind: str, right_rows: list[tuple], right_width: int, offset: int,
               on_expr: Expr, scope: Scope) -> _JoinPlan:
    """Compile an ON clause; use hash-join keys for type-compatible equalities."""
    left_idx: list[int] = []
    right_idx: list[int] = []
    residual: list[Expr] = []
    for conj in _conjuncts(on_expr):
        pair = None
        if (type(conj) is Binary and conj.op == "="
                and type(conj.left) is ColumnRef and type(conj.right) is ColumnRef):
            a = scope.resolve(conj.left.table, conj.left.name)
            b = scope.resolve(conj.right.table, conj.right.name)
            if a < offset <= b:
                pair = (a, b)
            elif b < offset <= a:
                pair = (b, a)
            if pair is not None:
                fa = _TYPE_FAMILY[scope.column_at(pair[0]).type_name]
                fb = _TYPE_FAMILY[scope.column_at(pair[1]).type_name]
                if fa != fb:
                    pair = None
        if pair is None:
            residual.append(conj)
        else:
            left_idx.append(pair[0])
            right_idx.append(pair[1] - offset)
    if not left_idx:
        return _JoinPlan(kind, right_rows, right_width, compile_expr(on_expr, scope), [], [], None)
    res_fn = None
    if residual:
        res_fn = compile_expr(reduce(lambda x, y: Binary("AND", x, y), residual), scope)
    # Still validate the full ON clause (e.g. aggregates, unknown names).
    compile_expr(on_expr, scope)
    return _JoinPlan(kind, right_rows, right_width, None, left_idx, right_idx, res_fn)


def _probe_residual(left_rows: list[tuple], right_rows: list[tuple],
                    residual: Evaluator) -> None:
    """Evaluate the residual ON condition on a linear-size sample of pairs.

    The nested-loop path tests every pair, so a type error in the residual
    surfaces even when no keys match.  The hash path would otherwise only see
    key-matching pairs; probing each left row against the first right row and
    each right row against the first left row (a subset of the nested loop's
    pairs, so never a spurious error) keeps the two paths consistent.
    """
    first_l, first_r = left_rows[0], right_rows[0]
    for lr in left_rows:
        is_true(residual(lr + first_r))
    for rr in right_rows:
        is_true(residual(first_l + rr))


def _run_join(left_rows: list[tuple], plan: _JoinPlan) -> list[tuple]:
    out: list[tuple] = []
    null_right = (None,) * plan.right_width
    left_join = plan.kind == "LEFT"
    if plan.on is not None:
        on = plan.on
        for lr in left_rows:
            matched = False
            for rr in plan.right_rows:
                row = lr + rr
                if is_true(on(row)):
                    out.append(row)
                    matched = True
            if left_join and not matched:
                out.append(lr + null_right)
        return out
    ridx, lidx, residual = plan.right_idx, plan.left_idx, plan.residual
    if residual is not None and left_rows and plan.right_rows:
        _probe_residual(left_rows, plan.right_rows, residual)
    index: dict[tuple, list[tuple]] = {}
    for rr in plan.right_rows:
        vals = [rr[i] for i in ridx]
        if None in vals:
            continue
        index.setdefault(tuple(map(hash_key, vals)), []).append(rr)
    for lr in left_rows:
        vals = [lr[i] for i in lidx]
        matched = False
        if None not in vals:
            for rr in index.get(tuple(map(hash_key, vals)), ()):
                row = lr + rr
                if residual is None or is_true(residual(row)):
                    out.append(row)
                    matched = True
        if left_join and not matched:
            out.append(lr + null_right)
    return out


def _expand_items(stmt: Select, scope: Scope) -> list[ExprItem]:
    """Expand ``*`` and ``t.*`` into column items; others pass through."""
    items: list[ExprItem] = []
    for it in stmt.items:
        if type(it) is Star:
            if not scope.sources:
                raise SQLError("* requires a FROM clause")
            for s in scope.sources:
                for c in s.columns:
                    items.append(ExprItem(ColumnRef(s.binding, c.name), None, c.name))
        elif type(it) is QualifiedStar:
            lt = it.table.lower()
            for s in scope.sources:
                if s.binding == lt:
                    for c in s.columns:
                        items.append(ExprItem(ColumnRef(s.binding, c.name), None, c.name))
                    break
            else:
                raise SQLError(f"unknown table qualifier: {it.table}")
        else:
            items.append(it)  # type: ignore[arg-type]
    return items


def _ordinal(expr: Expr) -> int | None:
    """Value of an integer-literal ORDER BY item (``-n`` allowed), else None."""
    if type(expr) is Literal and type(expr.value) is int:
        return expr.value
    if (type(expr) is Unary and expr.op == "-" and type(expr.operand) is Literal
            and type(expr.operand.value) is int):
        return -expr.operand.value
    return None


def run_select(stmt: Select, storage: Storage) -> Result:
    """Execute a SELECT and return a Result with freshly built rows."""
    scope = Scope()
    rows: list[tuple]
    plans: list[_JoinPlan] = []
    if stmt.from_table is None:
        rows = [()]
    else:
        base = storage.get(stmt.from_table.name)
        scope.add(base, stmt.from_table.alias)
        rows = base.rows
        for j in stmt.joins:
            rt = storage.get(j.table.name)
            offset = scope.width
            scope.add(rt, j.table.alias)
            plans.append(_plan_join(j.kind, rt.rows, len(rt.columns), offset, j.on, scope))

    items = _expand_items(stmt, scope)
    names: list[str] = []
    for it in items:
        if it.alias is not None:
            names.append(it.alias)
        elif type(it.expr) is ColumnRef:
            names.append(scope.column_at(scope.resolve(it.expr.table, it.expr.name)).name)
        else:
            names.append(it.text)

    where_fn = compile_expr(stmt.where, scope) if stmt.where is not None else None

    order_exprs = [o.expr for o in stmt.order_by]
    is_agg = bool(stmt.group_by) or any(
        contains_aggregate(e)
        for e in [it.expr for it in items] + ([stmt.having] if stmt.having is not None else [])
        + order_exprs)
    if stmt.having is not None and not is_agg:
        raise SQLError("HAVING requires GROUP BY or an aggregate")

    key_fns: list[Evaluator] = []
    aggs: list = []
    group_ctx: GroupContext | None = None
    if is_agg:
        key_fns = [compile_expr(g, scope) for g in stmt.group_by]
        group_ctx = GroupContext(scope)
        seen: dict[tuple, int] = {}
        sources = [it.expr for it in items]
        if stmt.having is not None:
            sources.append(stmt.having)
        sources.extend(order_exprs)
        for e in sources:
            for a in collect_aggregates(e):
                k = node_key(a, scope)
                if k not in seen:
                    seen[k] = len(aggs)
                    aggs.append(a)
        agg_fns = [(a.func, a.distinct, None if a.arg is None else compile_expr(a.arg, scope))
                   for a in aggs]
        for i, g in enumerate(stmt.group_by):
            group_ctx.key_slots.setdefault(node_key(g, scope), scope.width + len(aggs) + i)
        for k, i in seen.items():
            group_ctx.agg_slots[k] = scope.width + i

    out_fns = [compile_expr(it.expr, scope, group_ctx) for it in items]
    having_fn = (compile_expr(stmt.having, scope, group_ctx)
                 if stmt.having is not None else None)

    # ORDER BY resolution (compile time).
    aliases: dict[str, int] = {}
    for i, it in enumerate(items):
        if it.alias is not None:
            aliases.setdefault(it.alias.lower(), i)
    out_keys: list[tuple] | None = None
    order_plan: list[tuple[str, object, bool]] = []
    for o in stmt.order_by:
        e = o.expr
        n = _ordinal(e)
        if n is not None:
            if not 1 <= n <= len(items):
                raise SQLError(f"ORDER BY position {n} is out of range")
            order_plan.append(("out", n - 1, o.descending))
        elif type(e) is ColumnRef and e.table is None and e.name.lower() in aliases:
            order_plan.append(("out", aliases[e.name.lower()], o.descending))
        else:
            fn = compile_expr(e, scope, group_ctx)
            if stmt.distinct:
                if out_keys is None:
                    out_keys = [node_key(it.expr, scope) for it in items]
                try:
                    idx = out_keys.index(node_key(e, scope))
                except ValueError:
                    raise SQLError(
                        "ORDER BY expression must appear in the select list with DISTINCT"
                    ) from None
                order_plan.append(("out", idx, o.descending))
            else:
                order_plan.append(("expr", fn, o.descending))

    # ---- execution ----
    for plan in plans:
        rows = _run_join(rows, plan)
    if where_fn is not None:
        rows = [r for r in rows if is_true(where_fn(r))]

    pseudo_rows: list[tuple]
    if is_agg:
        groups: dict[tuple, tuple[list, list[tuple]]] = {}
        if key_fns:
            for r in rows:
                raw = [f(r) for f in key_fns]
                k = tuple(map(hash_key, raw))
                g = groups.get(k)
                if g is None:
                    groups[k] = (raw, [r])
                else:
                    g[1].append(r)
        else:
            groups[()] = ([], list(rows))
        pseudo_rows = []
        empty_base = (None,) * scope.width
        for raw, grows in groups.values():
            base_row = grows[0] if grows else empty_base
            agg_vals = tuple(compute_aggregate(fn, d, af, grows) for fn, d, af in agg_fns)
            pseudo_rows.append(tuple(base_row) + agg_vals + tuple(raw))
        if having_fn is not None:
            pseudo_rows = [p for p in pseudo_rows if is_true(having_fn(p))]
    else:
        pseudo_rows = rows

    pairs = [(tuple([f(p) for f in out_fns]), p) for p in pseudo_rows]

    if stmt.distinct:
        seen_rows: set = set()
        uniq = []
        for pr in pairs:
            k = tuple(map(hash_key, pr[0]))
            if k not in seen_rows:
                seen_rows.add(k)
                uniq.append(pr)
        pairs = uniq

    try:
        for kind, spec, desc in reversed(order_plan):
            if kind == "out":
                keyed = [(sort_key(pr[0][spec]), pr) for pr in pairs]  # type: ignore[index]
            else:
                keyed = [(sort_key(spec(pr[1])), pr) for pr in pairs]  # type: ignore[operator]
            keyed.sort(key=itemgetter(0), reverse=desc)
            pairs = [pr for _, pr in keyed]
    except TypeError:
        raise SQLError("cannot order values of different types") from None

    out_rows = [pr[0] for pr in pairs]
    if stmt.limit is not None:
        start = stmt.offset or 0
        out_rows = out_rows[start:start + stmt.limit]
    return Result(names, out_rows, len(out_rows))
