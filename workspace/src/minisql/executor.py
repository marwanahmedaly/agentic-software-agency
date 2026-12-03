"""Statement execution: DDL and DML, validate first, commit last."""

from __future__ import annotations

from .ast_nodes import (
    CreateTable, Delete, DropTable, Insert, Select, Statement, Update,
)
from .errors import SQLError
from .expr_eval import Scope, compile_expr, is_true
from .query import run_select
from .result import Result
from .storage import Column, Storage, Table, coerce_value


def _empty() -> Result:
    return Result([], [], 0)


def _create(stmt: CreateTable, storage: Storage) -> Result:
    seen: set[str] = set()
    pk_count = 0
    cols: list[Column] = []
    for c in stmt.columns:
        low = c.name.lower()
        if low in seen:
            raise SQLError(f"duplicate column name: {c.name}")
        seen.add(low)
        if c.primary_key:
            pk_count += 1
        cols.append(Column(c.name, c.type_name, c.primary_key, c.not_null or c.primary_key))
    if pk_count > 1:
        raise SQLError("more than one PRIMARY KEY column")
    storage.create(stmt.name, tuple(cols))
    return _empty()


def _insert(stmt: Insert, storage: Storage) -> Result:
    table = storage.get(stmt.table)
    ncols = len(table.columns)
    if stmt.columns is None:
        targets = list(range(ncols))
    else:
        targets = []
        for name in stmt.columns:
            idx = table.col_index.get(name.lower())
            if idx is None:
                raise SQLError(f"no such column: {name}")
            if idx in targets:
                raise SQLError(f"column listed twice: {name}")
            targets.append(idx)
    scope = Scope()
    new_rows: list[tuple] = []
    new_keys: set = set()
    pk = table.pk_index
    for exprs in stmt.rows:
        if len(exprs) != len(targets):
            raise SQLError("number of values does not match number of columns")
        fns = [compile_expr(e, scope) for e in exprs]
        row: list[object] = [None] * ncols
        for pos, fn in zip(targets, fns):
            row[pos] = fn(())
        for i, col in enumerate(table.columns):
            row[i] = coerce_value(col, row[i])
        if pk is not None:
            key = row[pk]
            if key in table.pk_keys or key in new_keys:
                raise SQLError("duplicate PRIMARY KEY value")
            new_keys.add(key)
        new_rows.append(tuple(row))
    table.rows.extend(new_rows)
    table.pk_keys.update(new_keys)
    return Result([], [], len(new_rows))


def _table_scope(table: Table) -> Scope:
    scope = Scope()
    scope.add(table, None)
    return scope


def _update(stmt: Update, storage: Storage) -> Result:
    table = storage.get(stmt.table)
    scope = _table_scope(table)
    assigns = []
    used: set[int] = set()
    for a in stmt.assignments:
        idx = table.col_index.get(a.column.lower())
        if idx is None:
            raise SQLError(f"no such column: {a.column}")
        if idx in used:
            raise SQLError(f"column assigned twice: {a.column}")
        used.add(idx)
        assigns.append((idx, table.columns[idx], compile_expr(a.value, scope)))
    where = compile_expr(stmt.where, scope) if stmt.where is not None else None
    new_rows: list[tuple] = []
    matched = 0
    for row in table.rows:
        if where is None or is_true(where(row)):
            matched += 1
            new = list(row)
            for idx, col, fn in assigns:
                new[idx] = coerce_value(col, fn(row))
            new_rows.append(tuple(new))
        else:
            new_rows.append(row)
    pk = table.pk_index
    new_keys: set | None = None
    if pk is not None and pk in used:
        new_keys = set()
        for r in new_rows:
            if r[pk] in new_keys:
                raise SQLError("duplicate PRIMARY KEY value")
            new_keys.add(r[pk])
    table.rows = new_rows
    if new_keys is not None:
        table.pk_keys = new_keys
    return Result([], [], matched)


def _delete(stmt: Delete, storage: Storage) -> Result:
    table = storage.get(stmt.table)
    where = compile_expr(stmt.where, _table_scope(table)) if stmt.where is not None else None
    if where is None:
        survivors: list[tuple] = []
    else:
        survivors = [r for r in table.rows if not is_true(where(r))]
    deleted = len(table.rows) - len(survivors)
    new_keys = None
    if table.pk_index is not None:
        pk = table.pk_index
        new_keys = {r[pk] for r in survivors}
    table.rows = survivors
    if new_keys is not None:
        table.pk_keys = new_keys
    return Result([], [], deleted)


def execute_statement(stmt: Statement, storage: Storage) -> Result:
    """Run one non-transaction statement; a failure leaves storage untouched."""
    if isinstance(stmt, Select):
        return run_select(stmt, storage)
    if isinstance(stmt, Insert):
        return _insert(stmt, storage)
    if isinstance(stmt, Update):
        return _update(stmt, storage)
    if isinstance(stmt, Delete):
        return _delete(stmt, storage)
    if isinstance(stmt, CreateTable):
        return _create(stmt, storage)
    if isinstance(stmt, DropTable):
        storage.drop(stmt.name)
        return _empty()
    raise SQLError("unsupported statement")
