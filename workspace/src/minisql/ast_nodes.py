"""AST node definitions for minisql.

Pure data: every node is a frozen, slotted dataclass; sequences are tuples.
Names are stored exactly as written in the SQL (consumers lowercase them).
``Expr``, ``SelectItem`` and ``Statement`` are type aliases, not base classes.
Note ``Literal(True) == Literal(1)`` in Python; use a type-aware key for
structural comparison.

``==``, ``hash`` and ``repr`` are implemented iteratively (see ``_Node``) so
that deep but valid expression trees never raise ``RecursionError``.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Union


class _Markup:
    """Literal text token used by the iterative ``__repr__``."""
    __slots__ = ("text",)

    def __init__(self, text: str) -> None:
        self.text = text


class _Node:
    """Base of all nodes: iterative ``==``, ``hash`` and ``repr``.

    The dataclass-generated versions recurse once per tree level and fail with
    ``RecursionError`` on the ~1000-deep (but valid) trees the parser accepts.
    Semantics match the generated ones: same class and equal fields.
    """
    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        stack: list[tuple[object, object]] = [(self, other)]
        while stack:
            a, b = stack.pop()
            if isinstance(a, _Node):
                if a.__class__ is not b.__class__:
                    return False
                for f in fields(a):  # type: ignore[arg-type]
                    stack.append((getattr(a, f.name), getattr(b, f.name)))
            elif isinstance(a, tuple):
                if not isinstance(b, tuple) or len(a) != len(b):
                    return False
                stack.extend(zip(a, b))
            elif not a == b:
                return False
        return True

    def __hash__(self) -> int:
        flat: list[object] = []
        stack: list[object] = [self]
        while stack:
            x = stack.pop()
            if isinstance(x, _Node):
                flat.append(x.__class__.__name__)
                stack.extend(getattr(x, f.name) for f in fields(x))  # type: ignore[arg-type]
            elif isinstance(x, tuple):
                flat.append(len(x))
                stack.extend(x)
            else:
                flat.append(x)
        return hash(tuple(flat))

    def __repr__(self) -> str:
        out: list[str] = []
        stack: list[object] = [self]
        while stack:
            x = stack.pop()
            if isinstance(x, _Markup):
                out.append(x.text)
            elif isinstance(x, _Node):
                flds = fields(x)  # type: ignore[arg-type]
                stack.append(_Markup(")"))
                for k in range(len(flds) - 1, -1, -1):
                    stack.append(getattr(x, flds[k].name))
                    stack.append(_Markup(("" if k == 0 else ", ") + flds[k].name + "="))
                stack.append(_Markup(x.__class__.__name__ + "("))
            elif isinstance(x, tuple):
                stack.append(_Markup("," + ")" if len(x) == 1 else ")"))
                for k in range(len(x) - 1, -1, -1):
                    stack.append(x[k])
                    if k:
                        stack.append(_Markup(", "))
                stack.append(_Markup("("))
            else:
                out.append(repr(x))
        return "".join(out)


# ---------------------------------------------------------------- expressions
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Literal(_Node):
    """A literal value: int, float, str, bool or None (NULL)."""
    value: int | float | str | bool | None


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ColumnRef(_Node):
    """Column reference ``c`` (table is None) or ``t.c``."""
    table: str | None
    name: str


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Unary(_Node):
    """Unary operator; ``op`` is ``"-"`` or ``"NOT"``."""
    op: str
    operand: Expr


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Binary(_Node):
    """Binary operator (never ``!=``; it is normalised to ``<>``)."""
    op: str
    left: Expr
    right: Expr


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class IsNull(_Node):
    """``operand IS [NOT] NULL``."""
    operand: Expr
    negated: bool


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class InList(_Node):
    """``operand [NOT] IN (items)``; items is non-empty."""
    operand: Expr
    items: tuple[Expr, ...]
    negated: bool


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Like(_Node):
    """``operand [NOT] LIKE pattern``."""
    operand: Expr
    pattern: Expr
    negated: bool


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Between(_Node):
    """``operand [NOT] BETWEEN low AND high``."""
    operand: Expr
    low: Expr
    high: Expr
    negated: bool


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Aggregate(_Node):
    """COUNT/SUM/AVG/MIN/MAX call; ``arg is None`` iff ``COUNT(*)``."""
    func: str
    arg: Expr | None
    distinct: bool


Expr = Union[Literal, ColumnRef, Unary, Binary, IsNull, InList, Like, Between, Aggregate]


# ---------------------------------------------------------- select list / FROM
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Star(_Node):
    """Bare ``*`` select item."""


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class QualifiedStar(_Node):
    """``t.*`` select item."""
    table: str


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ExprItem(_Node):
    """Select item; ``text`` is the exact trimmed source slice of the expression."""
    expr: Expr
    alias: str | None
    text: str


SelectItem = Union[Star, QualifiedStar, ExprItem]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class TableRef(_Node):
    """Table in FROM/JOIN with optional alias."""
    name: str
    alias: str | None


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Join(_Node):
    """``kind`` is ``"INNER"`` or ``"LEFT"``."""
    kind: str
    table: TableRef
    on: Expr


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class OrderItem(_Node):
    """ORDER BY item; ordinals stay as integer literals."""
    expr: Expr
    descending: bool


# ----------------------------------------------------------------- statements
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ColumnDef(_Node):
    """Column definition; ``type_name`` is uppercase INT/REAL/TEXT/BOOL."""
    name: str
    type_name: str
    primary_key: bool
    not_null: bool


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class CreateTable(_Node):
    name: str
    columns: tuple[ColumnDef, ...]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class DropTable(_Node):
    name: str


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Insert(_Node):
    """``columns`` is None when no column list was written."""
    table: str
    columns: tuple[str, ...] | None
    rows: tuple[tuple[Expr, ...], ...]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Assignment(_Node):
    column: str
    value: Expr


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Update(_Node):
    table: str
    assignments: tuple[Assignment, ...]
    where: Expr | None


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Delete(_Node):
    table: str
    where: Expr | None


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Select(_Node):
    distinct: bool
    items: tuple[SelectItem, ...]
    from_table: TableRef | None
    joins: tuple[Join, ...]
    where: Expr | None
    group_by: tuple[Expr, ...]
    having: Expr | None
    order_by: tuple[OrderItem, ...]
    limit: int | None
    offset: int | None


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Begin(_Node):
    pass


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Commit(_Node):
    pass


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Rollback(_Node):
    pass


Statement = Union[CreateTable, DropTable, Insert, Update, Delete, Select, Begin, Commit, Rollback]
